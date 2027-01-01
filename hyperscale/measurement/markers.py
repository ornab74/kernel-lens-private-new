"""Compare a second cumulative counter against the frozen interval counter."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from ..unseen import collect, protocol
from ..unseen.design import DATA, LAB, fingerprint, require
from ..unseen.records import (PANELS, digest, pack, parse, put, read, reference, unpack,
                              validate, write_or_verify)


HERE = Path(__file__).resolve().parent
ROOT = HERE/"evidence"
RELEASE = "6.12.122"
FILES = ("serial.txt", "counters.csv", "events.csv", "driver.json")
SEED = "kernel-lens/markers/6.12.122/v1"
TIMEOUT = 900


def schedule():
    return [dict(release=RELEASE, panel=p, cycle=i, build="reference")
            for i in range(1, 5) for p in sorted(PANELS, key=lambda p: fingerprint([SEED, i, p]))]


def path(root, row):
    return root/"trials"/(str(row["cycle"])+"-"+row["panel"]+".json.gz")


def registration(plugin):
    image = protocol.check_lock(DATA, RELEASE)["reference"]
    code = [HERE/"MARKERS.md", HERE/"markers.c", Path(__file__), LAB/"vendor/qemu-plugin.h",
            LAB/"tools/counter.c", LAB/"tools/run.py", LAB/"guest/run.c"]
    ref = reference("standard")
    return {"schedule": schedule(), "timeout": TIMEOUT, "plugin": plugin, "image": image,
            "emulator": {k: ref[k] for k in ("qemu", "qemu_sha256", "firmware")},
            "runtimes": {p: reference(p)["runtime"] for p in PANELS},
            "source": {str(f.relative_to(LAB.parent)): digest(f) for f in code}}


def preflight(image, plugin, runtimes):
    record = registration(digest(plugin))
    require(digest(image) == record["image"], "wrong measurement reference")
    for p in PANELS:
        folder = runtimes[p]
        collect.preflight(folder, p)
        with TemporaryDirectory() as tmp:
            section = Path(tmp)/"instructions"
            subprocess.run(["objcopy", "-j", ".work_marker", "-O", "binary", folder/"run", section],
                           check=True)
            names = subprocess.check_output(["nm", folder/"run"])
            require(section.read_bytes() == b"\x90\xc3" and b"0000000026000000 T boundary\n" in names,
                    "different marker bytes or location")
    return record


def decode(raw):
    rows = list(csv.reader(raw.decode("ascii").splitlines()))
    require(rows and rows[-1] == ["end", str(len(rows)-1)], "missing terminal record")
    require(all(len(row) == 4 for row in rows[:-1]), "invalid event length")
    return [tuple(map(int, row)) for row in rows[:-1]]


def compare(events, counts, number):
    require(len(events) == 2*number and len(counts) == number, "incorrect number of markers")
    prev_k = prev_u = 0
    for i, (idx, matched, kernel, user) in enumerate(events, 1):
        require(idx == i and matched == 1, "marker identity mismatch")
        require(prev_k < kernel < 2**64 and prev_u < user < 2**64, "nonincreasing counts")
        if i % 2 == 0:
            require(counts[i//2-1] == (i//2, kernel-prev_k, user-prev_u),
                    "reset and cumulative counters disagree")
        prev_k, prev_u = kernel, user


def challenge(events, counts):
    """Apply every single-event disturbance to an in-memory copy only."""
    total = 0

    def rejected(test_events, test_counts):
        nonlocal total
        try:
            compare(test_events, test_counts, len(counts))
        except ValueError:
            total += 1
            return
        raise ValueError("altered stream accepted")

    for i, (index, _, kernel, user) in enumerate(events):
        rejected(events[:i]+events[i+1:], counts)
        rejected(events[:i+1]+events[i:], counts)
        rejected(events[:i]+[(index, 0, kernel, user)]+events[i+1:], counts)
    for i, (number, kernel, user) in enumerate(counts):
        for dk, du in [(1, 0), (0, 1)]:
            rejected(events, counts[:i]+[(number, kernel+dk, user+du)]+counts[i+1:])
    return total


def inspect(raw, row, lock):
    files = unpack(raw, row, FILES)
    panel = row["panel"]
    status = parse(files["driver.json"])
    require(status["registration"] == fingerprint(lock) and
            type(status["timeout"]) is bool and
            (status["code"] is None if status["timeout"] else type(status["code"]) is int),
            "invalid execution receipt")
    log = files["serial.txt"].decode(errors="replace")
    error, mismatch = None, None
    expected = 1+len(PANELS[panel])
    try:
        require(status["code"] == 0 and not status["timeout"], "guest execution failed")
        require([line for line in log.splitlines() if line.startswith("LENS BOOT ")] ==
                ["LENS BOOT "+RELEASE+" 0"], "unexpected boot")
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"counters.csv").write_bytes(files["counters.csv"])
            trial = validate(log, ["noop", *PANELS[panel]], "measure", folder)
        require(trial["checks"] == reference(panel)["checks"], "changed application result")
    except (ValueError, IndexError, csv.Error) as exc:
        error = str(exc)
    try:
        events = decode(files["events.csv"])
        counts = [tuple(map(int, r)) for r in csv.reader(files["counters.csv"].decode().splitlines())]
        compare(events, counts, expected)
    except (ValueError, csv.Error) as exc:
        mismatch = str(exc)
    tests = challenge(events, counts) if mismatch is None else 0
    return {"original_valid": error is None, "streams_match": mismatch is None,
            "complete_agreement": error is None and mismatch is None,
            "perturbations_detected": tests, "intervals": expected,
            "original_problem": error, "marker_problem": mismatch,
            "timeout": status["timeout"], "evidence": fingerprint(
                {k: sha256(v).hexdigest() for k, v in files.items() if k != "driver.json"})}


def execute(row, folder, lock, image, plugin, runtime):
    qemu = shutil.which("qemu-system-x86_64")
    fw = Path(os.environ.get("QEMU_DATA", "/usr/share/qemu"))
    args = [qemu, "-nodefaults", "-no-user-config", "-display", "none", "-monitor", "none",
            "-serial", "stdio", "-nic", "none", "-no-reboot", "-machine", "pc,accel=tcg",
            "-cpu", "max", "-smp", "1", "-m", "1536M", "-L", fw,
            "-bios", fw/"qboot.rom", "-kernel", image, "-rtc", "base=2026-12-24T00:00:00,clock=vm",
            "-initrd", runtime/"guest.cpio", "-drive",
            "if=virtio,format=raw,snapshot=on,file="+str(runtime/"ext4.raw"),
            "-append", "console=ttyS0,115200 panic=1 loglevel=5 kunit.enable=0 lens_mode=measure lens_cases=all",
            "-icount", "shift=1,align=off,sleep=off",
            "-plugin", str(runtime/"counter.so")+",log="+str(folder/"counters.csv"),
            "-plugin", str(plugin)+",log="+str(folder/"events.csv")]
    with (folder/"serial.txt").open("xb") as log:
        try:
            process = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT, timeout=TIMEOUT,
                                     env=dict(os.environ, TMPDIR=str(folder)))
            code = process.returncode
        except subprocess.TimeoutExpired:
            code = None
    for name in ("counters.csv", "events.csv"):
        if not (folder/name).exists():
            put(folder/name, b"")
    write_or_verify(folder/"driver.json", {"code": code, "timeout": code is None,
                                           "registration": fingerprint(lock)})
    return pack(row, folder, FILES)


def run(root, image, plugin, runtimes, scratch, workers):
    lock = preflight(image, plugin, runtimes)
    require(read(root/"lock.json") == lock, "changed parallel counter inputs")

    def observe(row):
        location = path(root, row)
        if not location.exists():
            with TemporaryDirectory(dir=scratch) as tmp:
                put(location, execute(row, Path(tmp), lock, image, plugin, runtimes[row["panel"]]))
        result = inspect(location.read_bytes(), row, lock)
        print(location.name, result["complete_agreement"], flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(observe, schedule()))


def summarize(results):
    agreed = [r for r in results if r["complete_agreement"]]
    return {"attempts": len(results), "complete_agreements": len(agreed),
            "valid_original": sum(r["original_valid"] for r in results),
            "stream_mismatches": sum(not r["streams_match"] for r in results),
            "intervals_in_complete_runs": sum(r["intervals"] for r in agreed),
            "synthetic_checks": sum(r["perturbations_detected"] for r in results),
            "production_authorized": False}


def score(root, verify=True):
    lock = read(root/"lock.json")
    require(lock == registration(lock["plugin"]), "changed counter registration")
    require({path(root, r) for r in schedule()} ==
            {f for f in (root/"trials").rglob("*") if f.is_file()}, "incorrect attempt set")
    files = {}
    for row in schedule():
        f = path(root, row)
        files[f.name] = {**inspect(f.read_bytes(), row, lock), "sha256": digest(f)}
    accepted = [r["evidence"] for r in files.values() if r["complete_agreement"]]
    require(len(accepted) == len(set(accepted)), "duplicate measurement")
    summary = summarize(list(files.values()))
    write_or_verify(root/"results.json", {"summary": summary, "records": files,
                                         "lock": digest(root/"lock.json")}, verify)
    print("Parallel counting", summary, flush=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "collect", "score", "verify"))
    parser.add_argument("--dest", type=Path, default=ROOT)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    for key in (*PANELS, "plugin", "image", "scratch"):
        parser.add_argument("--"+key, type=Path)
    opts = parser.parse_args()
    if opts.stage in ("freeze", "collect"):
        runtimes = {key: getattr(opts, key) for key in PANELS}
        require(opts.plugin and opts.image and all(runtimes.values()), "missing inputs")
        if opts.stage == "freeze":
            require(not (opts.dest/"trials").exists(), "late marker lock")
            write_or_verify(opts.dest/"lock.json", preflight(opts.image, opts.plugin, runtimes))
            print("Registered", len(schedule()), "dual-counter guests")
        else:
            require(opts.scratch, "missing scratch directory")
            run(opts.dest, opts.image, opts.plugin, runtimes, opts.scratch, opts.workers)
    else:
        score(opts.dest, opts.stage == "verify")
