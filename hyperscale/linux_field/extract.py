"""Recover aggregate workload fields from recorded x86-64 kernel builds."""

from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import csv
import json
import struct
import sys
import tarfile
import zlib

from .collect import SYSTEM

sys.path.insert(0, str(SYSTEM / "tools"))
try:
    from fields import resolve
    from provenance import canon, digest, load_gz
    from run import cases, validate
finally:
    sys.path.pop(0)


BUILDS = ("base", "stack", "locality", "tuned")
JOBS = tuple(c["id"] for c in cases() if c["id"] != "noop")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_text())


def fingerprint(value):
    return sha256(canon(value)).hexdigest()


def _slice(raw, offset, size):
    require(0 <= offset <= len(raw) and 0 <= size <= len(raw) - offset,
            "section extends beyond recorded bytes")
    return raw[offset:offset + size]


def _build_id(notes):
    ids = []
    pos = 0
    while pos < len(notes):
        n, m, kind = struct.unpack("<III", _slice(notes, pos, 12))
        pos += 12
        name = _slice(notes, pos, n)
        pos += (n + 3) & ~3
        data = _slice(notes, pos, m)
        pos += (m + 3) & ~3
        if name == b"GNU\0" and kind == 3:
            ids.append(data.hex())
    require(len(ids) == 1 and pos == len(notes), "expected a single GNU build ID")
    return ids[0]


def image_record(image, meta):
    """Read the Linux boot header and decompressed ELF directly in memory."""
    raw = image.read_bytes()
    require(len(raw) == meta["image_bytes"] and sha256(raw).hexdigest() == meta["image"],
            "boot image identity mismatch")
    require(raw[0x202:0x206] == b"HdrS" and len(raw) >= 0x250, "unsupported boot header")
    offset, size = struct.unpack_from("<II", raw, 0x248)
    start = ((raw[0x1f1] or 4) + 1) * 512 + offset
    payload = _slice(raw, start, size)
    require(payload[:2] == b"\x1f\x8b", "expected a gzip kernel payload")
    decoder = zlib.decompressobj(31)
    elf = decoder.decompress(payload, 128 * 1024**2)
    require(decoder.eof and not decoder.unused_data and len(elf) >= 64
            and elf[:6] == b"\x7fELF\x02\x01" and elf[18:20] == b"\x3e\0",
            "expected a complete x86-64 ELF payload")
    table = struct.unpack_from("<Q", elf, 40)[0]
    stride, count, strings = struct.unpack_from("<HHH", elf, 58)
    require(stride == 64 and 0 < strings < count and table + stride*count <= len(elf),
            "invalid section headers")
    sections = [struct.unpack_from("<IIQQQQIIQQ", elf, table + stride*i) for i in range(count)]
    names = _slice(elf, *sections[strings][4:6])
    fields = {}
    for entry in sections:
        pos = entry[0]
        end = names.find(b"\0", pos)
        require(end >= pos, "invalid section name")
        name = names[pos:end]
        if name in (b".text", b".notes"):
            require(name not in fields, "duplicate section")
            if name == b".text":
                require(entry[2] & 4, "expected executable .text")
            fields[name] = _slice(elf, *entry[4:6])
    require(len(fields) == 2, "missing text or note section")
    text = fields[b".text"]
    record = dict(image=sha256(raw).hexdigest(), build_id=_build_id(fields[b".notes"]),
                  text=sha256(text).hexdigest(), text_bytes=len(text))
    require(all(meta[k] == v for k, v in record.items()), "ELF identity mismatch")
    return {**record, "payload_sha256": sha256(elf).hexdigest(), "payload_bytes": len(elf)}


def checked_trial(directory, meta, mode, reference):
    """Validate raw logs and interval counters, including the control, before use."""
    trial = read(directory / "trial.json")
    required = {"serial.txt", "profiles.tar.gz" if mode == "profile" else "counters.csv"}
    require(trial["image"] == meta["image"] and trial["mode"] == mode
            and trial["cpus"] == 1 and trial.get("suite", "standard") == "standard"
            and trial.get("arch", "x86_64") == "x86_64", "trial/build mismatch")
    require(all(trial[k] == reference[k] for k in ("runtime", "firmware", "qemu_sha256", "checks")),
            "different runtime or workload output")
    require(set(trial["artifacts"]) == required and all(
        digest(directory / f) == trial["artifacts"][f] for f in required), "trial digest mismatch")
    observed = validate((directory / "serial.txt").read_text(), ["noop", *JOBS], mode, directory)
    require(all(trial[k] == v for k, v in observed.items()), "raw trial disagrees with metadata")
    return trial


def bin_calls(symbols, counts, unresolved):
    """Group hits by translation unit's top directory and compiled function size."""
    lookup = defaultdict(list)
    for name, path, _, size, _, module in symbols:
        if not module:
            lookup[name].append((path, size))
    bins = {}
    for job, hits in counts.items():
        row = Counter({"unknown": sum(unresolved[job].values())})
        for name, n in hits.items():
            matches = lookup.get(name, ())
            if len(matches) != 1 or not matches[0][0] or matches[0][1] <= 0:
                row["unknown"] += n
                continue
            path, size = matches[0]
            band = next((f"le{b}" for b in (64, 256, 1024) if size <= b), "gt1024")
            row[path.split("/")[0] + "/" + band] += n
        require(sum(row.values()) == sum(hits.values()) + sum(unresolved[job].values()),
                "lost profile hits")
        bins[job] = dict(sorted(row.items()))
    return bins


def extract(build, reference):
    root = SYSTEM / "builds" / build
    meta = read(root / "build.json")
    require(meta["release"] == "linux-6.12.123" and meta["config"] == digest(
        SYSTEM / "config/linux.config"), "unexpected release or configuration")
    with (SYSTEM / "results/builds.csv").open(newline="") as stream:
        recorded = [r["sha256"] for r in csv.DictReader(stream) if r["build"] == build]
    require(recorded == [meta["image"]], "build registry mismatch")
    binary = image_record(root / "bzImage", meta)
    index = load_gz(root / "index.json.gz")
    require(fingerprint(index) == meta["index_hash"] and len(index["symbols"]) == meta["functions"],
            "compiled index mismatch")
    directory = SYSTEM / "logs" / build / "profile"
    trial = checked_trial(directory, meta, "profile", reference)
    with tarfile.open(directory / "profiles.tar.gz", "r:gz") as archive:
        files = archive.getmembers()
        expected = {"functions", "noop.trace", *(job + ".trace" for job in JOBS)}
        require({m.name for m in files} == expected and len(files) == len(expected)
                and all(m.isfile() and m.size <= 32 * 1024**2 for m in files),
                "unexpected profile members")
        names = [line.split()[0] for line in archive.extractfile("functions").read().decode()
                 .splitlines() if line.strip()]
        raw = {job: archive.extractfile(job + ".trace").read().decode() for job in JOBS}
    counts, unresolved, _ = resolve(raw, names, index["symbols"])
    bins = bin_calls(index["symbols"], counts, unresolved)
    calls = sum(sum(x.values()) for x in bins.values())
    unknown = sum(x["unknown"] for x in bins.values())
    require(0 <= unknown < calls, "no attributable profile hits")
    return dict(binary=binary, release=meta["release"], config=meta["config"],
                index=meta["index_hash"], profile=trial["artifacts"]["profiles.tar.gz"],
                functions=meta["functions"], calls=calls, unknown=unknown, hits=bins)


def extract_all():
    reference = read(SYSTEM / "logs/tuned/p01-base/trial.json")
    require(reference["runtime"] == read(SYSTEM / "config/runtime.json"), "runtime mismatch")
    return {build: extract(build, reference) for build in BUILDS}


if __name__ == "__main__":
    for key, result in extract_all().items():
        print(key, result["binary"]["build_id"], result["calls"], "hits,",
              result["unknown"], "unresolved")
