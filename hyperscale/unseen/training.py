"""Construct the feature and response matrices without opening any test builds."""

from collections import defaultdict
import tarfile

from ..linux_field.extract import fingerprint as index_digest, image_record, load_gz, resolve
from .design import CALIBRATORS, DATA, FILES, LAB, calibration, fingerprint, require
from .records import PANELS, check, counts, inspect_pack, path_for, read, tag


# Each channel is tied to a compiled function in the reference. Only aggregate
# entry counts and matching source identities are used, never guest memory.
ANCHORS = {
    "network": ("netstat_seq_show", "mib"),
    "protocol": ("snmp_seq_show", "mib"),
    "wrapper": ("seq_put_decimal_ull", "digits"),
    "width": ("seq_put_decimal_ull_width", "digits"),
    "smaps": ("smaps_page_accumulate", "smaps"),
    "filemap": ("next_uptodate_folio", "filemap"),
    "batch": ("free_swap_cache", "batch"),
    "vmlookup": ("vm_normal_page", "vmlookup"),
}


def exposures(hits):
    """Avoid double-counting nested width calls and unrelated mapping reports."""
    x = {k: hits.get(fn, 0) for k, (fn, _) in ANCHORS.items()}
    require(all(type(n) is int and n >= 0 for n in x.values()), "invalid reference count")
    require(x["width"] >= x["wrapper"], "inconsistent formatter nesting")
    x["width"] -= x["wrapper"]
    # The edited lookup sites do not cover smaps' own per-page reporting loop.
    x["vmlookup"] = max(0, x["vmlookup"] - x["smaps"])
    return x


def reference_fields(panel, base, symbols):
    folder = LAB / "logs" / ("base" if panel == "standard" else panel) / "profile"
    meta = check(folder, panel, "6.12.123", base, "profile")
    names = ["noop", *PANELS[panel]]
    expected = {"functions", *(job + ".trace" for job in names)}
    with tarfile.open(folder / "profiles.tar.gz", "r:gz") as archive:
        members = archive.getmembers()
        require(len(members) == len(expected) and {m.name for m in members} == expected
                and all(m.isfile() and m.size <= 32 * 1024**2 for m in members),
                "invalid reference profile archive")
        available = [s.split()[0] for s in archive.extractfile("functions").read().decode()
                     .splitlines() if s.strip()]
        raw = {j: archive.extractfile(j+".trace").read().decode() for j in names}
    hits, unmatched, locations = resolve(raw, available, symbols)
    for fn, key in ANCHORS.values():
        if any(row.get(fn) for row in hits.values()):
            require(locations.get(fn, ("",))[0] == FILES[key], "ambiguous anchor mapping")
        require(not any(row.get(fn) for row in unmatched.values()), "unresolved anchor")
    return {j: exposures(hits[j]) for j in PANELS[panel]}, fingerprint(meta)


def history_paths():
    """Explicit allowlist. Do not discover training cases from the test directory."""
    for key in ("base", *CALIBRATORS):
        if key != "stack":
            for i in range(1, 5 if key == "base" else 4):
                yield "standard", key, f"{key}/m{i:02d}"
        if key in ("base", "digits", "pairwrite", "stack", "reportpair"):
            for i in range(1, 8):
                yield "standard", key, f"formatter-transfer/group-{i:02d}-{key}"
    for panel in PANELS:
        if panel != "standard":
            for i in range(1, 4):
                yield panel, "base", f"{panel}/r{i}"


def validate_training(samples, full):
    require(samples.keys() == PANELS.keys(), "training suite mismatch")
    for panel, data in samples.items():
        expected = {"base", *CALIBRATORS} if panel == "standard" else {"base"}
        require(data.keys() == expected, "unauthorized build in training")
        for key, rows in data.items():
            n = sum(p == panel and k == key for p, k, _ in history_paths())
            if full and panel == "standard":
                n += sum(r["build"] == key for r in calibration())
            require(len(rows) == n and all(set(row) == set(PANELS[panel]) and
                    all(type(v) is int and v > 0 for v in row.values()) for row in rows),
                    "incomplete or invalid training rows")


def training(dest=DATA, *, include_calibration=True):
    images, features, tags, profiles = {}, {}, {}, {}
    for key in ("base", *CALIBRATORS):
        root = LAB / "builds" / key
        meta = read(root / "build.json")
        images[key] = image_record(root / "bzImage", meta)["image"]
    require(len(set(images.values())) == len(images), "repeated training build")
    base = LAB / "builds/base"
    index = load_gz(base / "index.json.gz")
    require(index_digest(index) == read(base / "build.json")["index_hash"],
            "reference compiler index mismatch")
    for panel in PANELS:
        features[panel], profiles[panel] = reference_fields(panel, images["base"], index["symbols"])
    samples = {panel: defaultdict(list) for panel in PANELS}
    for panel, key, path in history_paths():
        trial = check(LAB / "logs" / path, panel, "6.12.123", images[key])
        tags[path] = tag(trial)
        samples[panel][key].append(counts(trial, panel))
    if include_calibration:
        expected = {path_for(dest, r, True) for r in calibration()}
        require(set((dest / "calibration").glob("*.json.gz")) == expected,
                "missing or unexpected calibration files")
        for row in calibration():
            path = path_for(dest, row, True)
            key = row["build"]
            trial = inspect_pack(path.read_bytes(), row, images[key])
            tags["calibration/" + path.name] = tag(trial)
            samples["standard"][key].append(counts(trial, "standard"))
    require(len(set(tags.values())) == len(tags), "duplicate training observation")
    validate_training(samples, include_calibration)
    return {"samples": samples, "features": features, "observations": tags,
            "training_images": images, "reference_profiles": profiles}
