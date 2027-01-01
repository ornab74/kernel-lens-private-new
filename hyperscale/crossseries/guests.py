"""Contracts for a new kernel series, plus execution confined to disposable QEMU."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from ..transport import reference as stock
from ..unseen import collect, protocol, quality
from ..unseen.design import LAB, fingerprint, require
from ..unseen.records import (PANELS, RAW, counts, digest, pack, path_for, put, read,
                              reference, tag, unpack, validate)
from .design import ALL, CANDIDATES, PARAMETERS, RELEASE, schedule


PROFILE = ("profiles.tar.gz", "serial.txt", "trial.json")


def inspect(folder, panel, key, mode, contract, *, release=RELEASE):
    """Only the clean kernel may establish the new /proc and audit schemas."""
    trial = read(folder/"trial.json")
    ref = reference(panel)
    cpus = 2 if mode == "audit" else 1
    require(trial["mode"] == mode and trial["schema"] == 1 and trial["image"] == key
            and trial.get("suite", "standard") == panel and trial["cpus"] == cpus
            and trial.get("arch", "x86_64") == "x86_64"
            and type(trial["host_elapsed_s"]) in (int, float) and trial["host_elapsed_s"] > 0
            and all(trial[k] == ref[k] for k in ("qemu", "qemu_sha256", "firmware")),
            "changed guest identity")
    expected = {"serial.txt"}
    if mode in ("measure", "profile"):
        expected.add("counters.csv" if mode == "measure" else "profiles.tar.gz")
    require(trial["artifacts"] == {f: digest(folder/f) for f in expected}, "changed raw evidence")
    log = (folder/"serial.txt").read_text()
    actual = validate(log, ["noop", *PANELS[panel]], mode, folder)
    require(all(trial[k] == v for k, v in actual.items()), "parsed raw evidence differs")
    if mode == "kunit":
        require(f"Linux version {release} " in log and actual["passed"]
                and (contract is None or actual == contract["kunit"]), "different KUnit inventory")
        return trial
    boot = f"LENS BOOT {release} "+("0-1" if cpus == 2 else "0")
    require([s for s in log.splitlines() if s.startswith("LENS BOOT ")] == [boot], "wrong OS")
    if mode == "audit":
        ref = read(LAB/"logs/validation/base/trial.json")
        schema = actual["audit"][0]["schema"]
        require(re.fullmatch("[0-9a-f]{64}", schema)
                and (contract is None or contract["audit"] == schema)
                and actual["audit"][1]["bytes"] == ref["audit"][1]["bytes"]
                and trial["runtime"] == read(LAB/"config/audit-runtime.json"), "changed audit")
    invariant = actual["checks"]["invariants"]
    require(re.fullmatch("[0-9a-f]{64}", invariant)
            and (contract is None or contract["invariants"] == invariant)
            and trial["runtime"] == ref["runtime"]
            and actual["checks"] == {**ref["checks"], "invariants": invariant},
            "changed workload output or runtime")
    return trial


def subjects(stage):
    if stage == "setup":
        for p in PANELS:
            for _, name, mode in stock.labels(p):
                yield dict(release=RELEASE, panel=p, build="reference", name=name, mode=mode)
        yield from quality.assignments(RELEASE, ("reference",))
    elif stage == "quality":
        yield from quality.assignments(RELEASE, CANDIDATES)
    else:
        require(stage in ("anchor", "evaluate"), "unknown collection stage")
        for panel in PANELS:
            yield from schedule(panel, stage == "anchor")


def path(dest, row):
    if "name" in row:
        return stock.stock_folder(dest, row["panel"], row["name"])
    return quality.location(dest, row) if "mode" in row else path_for(dest, row)


def item(dest, row, key, contract):
    loc = path(dest, row)
    mode, panel = row.get("mode", "measure"), row.get("panel", "standard")
    require(row["build"] == "reference" or contract is not None, "missing stock contract")
    if "name" in row:
        return inspect(loc, panel, key, mode, contract), digest(loc/"trial.json")
    raw = loc.read_bytes()
    with TemporaryDirectory() as d:
        files = unpack(raw, row, quality.FILES if "mode" in row else RAW)
        for k, buf in files.items():
            (Path(d)/k).write_bytes(buf)
        return inspect(Path(d), panel, key, mode, contract), digest(loc)


def inputs(dest, original, key, seen):
    inventory, proof, features, base, totals = {}, {}, {}, {}, {}
    checks = set()
    for row in subjects("setup"):
        mode, panel = row["mode"], row.get("panel", "standard")
        folder = path(dest, row)
        sample, token = item(dest, row, key, None)
        guest = tag(sample)
        require(guest not in seen, "reused stock input")
        seen.add(guest)
        proof[str(folder.relative_to(dest))] = {"sha256": token, "trial": guest}
        if mode == "kunit":
            inventory["kunit"] = {k: sample[k] for k in ("suites", "passed", "skipped")}
            continue
        checks.add(sample["checks"]["invariants"])
        if mode == "audit":
            inventory["audit"] = sample["audit"][0]["schema"]
        elif mode == "profile":
            features[panel] = stock.profile(folder, panel)
        else:
            base.setdefault(panel, []).append(counts(sample, panel))
    require(len(checks) == 1 and len(proof) == 18, "ambiguous clean reference")
    inventory["invariants"], = checks
    old_kunit = read(LAB/"logs/base/kunit/trial.json")
    inventory["schema_history"] = {
        "original_invariants": reference("standard")["checks"]["invariants"],
        "original_audit": read(LAB/"logs/validation/base/trial.json")["audit"][0]["schema"],
        "test_inventory": {key: {"added": sorted(set(v)-set(old_kunit[key])),
                                 "removed": sorted(set(old_kunit[key])-set(v))}
                           for key, v in inventory["kunit"].items()}}
    sizes = {}
    for panel, jobs in PANELS.items():
        require(len(base[panel]) == 3, "incomplete stock measurements")
        summed = {j: sum(s[j] for s in base[panel]) for j in jobs}
        totals[panel] = [sum(s.values()) for s in base[panel]]
        sizes[panel] = {**original["counts"][panel], "base": {"n": 3, "sums": summed}}
    require(set(features) == set(PANELS), "missing stock profile")
    return {**original, "features": features, "counts": sizes}, totals, inventory, proof


def failures(dest, *, population=subjects, stages=("setup", "anchor", "evaluate", "quality")):
    records = {}
    expected = {fingerprint(r): r for stage in stages for r in population(stage)}
    for folder in sorted((dest/"failures").glob("*")):
        require(folder.is_dir() and any(folder.iterdir()), "empty failure record")
        row = expected[folder.name.split(".", 1)[0]]
        require(set(p.name for p in folder.iterdir()) <= set(RAW) | {"profiles.tar.gz", "row.json"}
                and read(folder/"row.json") == row, "unknown failure record")
        files = {p.name: digest(p) for p in sorted(folder.iterdir()) if p.name != "row.json"}
        require(fingerprint(files) == folder.name.split(".", 1)[1], "changed failed measurement")
        records[folder.name] = files
    return records


def run(stage, dest, images, runtimes, scratch, workers, contract):
    keys = protocol.seal(dest, RELEASE, True, **PARAMETERS)
    require(all(digest(images/k) == v for k, v in keys.items()), "wrong image directory")
    require(stage == "setup" or contract is not None, "missing stock contract")
    roles = {row.get("panel", "audit") for row in subjects(stage)}
    for p in roles:
        runtime = runtimes[p]
        require(runtime is not None, "missing runtime for "+p)
        if p == "audit":
            manifest = read(LAB/"config/audit-runtime.json")
            require(read(runtime/"runtime.json") == manifest
                    and all(digest(runtime/k) == v for k, v in manifest.items()), "wrong audit runtime")
        else:
            collect.preflight(runtime, p)

    def execute(row):
        name, mode = row["build"], row.get("mode", "measure")
        panel, role = row.get("panel", "standard"), row.get("panel", "audit")
        loc = path(dest, row)
        finished = loc/"trial.json" if "name" in row else loc
        if not finished.exists():
            with TemporaryDirectory(dir=scratch) as d:
                folder = Path(d)
                try:
                    collect.run_guest(images/name, runtimes[role], folder, mode, panel,
                                      cpus=2 if mode == "audit" else 1)
                    inspect(folder, panel, keys[name], mode, contract)
                    if "name" in row:
                        if mode == "profile":
                            stock.profile(folder, panel)
                        for file in PROFILE if mode == "profile" else RAW:
                            put(loc/file, (folder/file).read_bytes())
                    else:
                        put(loc, pack(row, folder, quality.FILES if "mode" in row else RAW))
                except Exception:
                    files = {k: digest(folder/k) for k in set(PROFILE) | set(RAW)
                             if (folder/k).is_file()}
                    where = dest/"failures"/(fingerprint(row)+"."+fingerprint(files))
                    if not where.exists():
                        from ..unseen.records import write_or_verify
                        write_or_verify(where/"row.json", row)
                        for k in files:
                            put(where/k, (folder/k).read_bytes())
                    raise
        trial, _ = item(dest, row, keys[name], contract)
        print("Verified", str(loc.relative_to(dest)), flush=True)
        return tag(trial)

    rows = list(subjects(stage))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        tokens = list(pool.map(execute, rows))
    require(len(tokens) == len(set(tokens)) == len(rows), "duplicate guests")
    print(stage, "verified", len(rows), "distinct guests", flush=True)
