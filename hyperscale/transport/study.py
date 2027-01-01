"""Fit, freeze, run and verify the separate 6.12.100 evaluation."""

import argparse
from pathlib import Path

from ..unseen import collect, quality, protocol
from ..unseen.design import DATA as ORIGINAL, RELEASES, fingerprint, require
from ..unseen.records import (PANELS, counts, digest, inspect_pack, path_for, put, read, tag,
                              write_or_verify)
from ..unseen.scoring import rounded
from ..unseen.study import run as replay_original
from . import reference, scoring, update
from .design import ALL, DATA, HERE, PARAMETERS, RELEASE, schedule


def sources():
    selected = ("PLAN.md", "design.py", "linux-6.12.100.config", "build.py", "reference.py",
                "scoring.py", "update.py", "study.py")
    return {**protocol.sources(), **{"hyperscale/transport/"+k: digest(HERE/k) for k in selected}}


def ensure_unique(dest, original):
    seen = set()
    for release in RELEASES:
        for path in (original / "builds" / release).glob("*.json"):
            seen.add(read(path)["binary"]["text"])
    for name in ALL:
        doc = read(dest / "builds" / RELEASE / (name+".json"))
        require(doc["binary"]["text"] not in seen, "repeated executable text from original study")
        seen.add(doc["binary"]["text"])


def fit(dest, original, verify):
    if not verify:
        require(not (dest/"trials").exists() and not (dest/"quality").exists(),
                "cannot lock after candidate collection")
    require(not dest.resolve().is_relative_to(original.resolve()), "overlapping experiments")
    replay_original(original, True)
    keys = protocol.seal(dest, RELEASE, True, **PARAMETERS)
    ensure_unique(dest, original)
    source = read(original/"model.json")
    records = read(original/"pairs.json")
    seen = set(read(original/"trial-hashes.json"))
    seen.update(read(original/"lock.json")["training_observations"].values())
    target, setup = reference.inputs(dest, source, keys["reference"], seen)
    inventory = reference.inventory(dest, keys["reference"])
    learned = update.learn(source, records)
    forecast = update.forecast(source, target, learned)
    files = {"update.json": learned, "target-reference.json": target, "forecasts.json": forecast}
    for name, doc in files.items():
        write_or_verify(dest/name, doc, verify)
    lock = {"schema": 1, "code": sources(), "release": RELEASE, "stock_inputs": setup,
            "kunit": fingerprint(inventory), "model_inputs": {
                k: digest(original/k) for k in ("lock.json", "model.json", "pairs.json",
                                                "trial-hashes.json", "results.json")},
            "files": {name: digest(dest/name) for name in [*files, f"images-{RELEASE}.json",
                                                          "setup/kunit.json.gz"]},
            "allocation": {p: fingerprint(schedule(p)) for p in PANELS}}
    write_or_verify(dest/"lock.json", lock, verify)
    print("Update", learned["validation"][learned["selected_index"]], flush=True)
    print("Verified" if verify else "Frozen", "challenge forecast", lock["files"]["forecasts.json"])
    return keys, forecast, seen


def locked(dest, original):
    manifest = read(dest / "lock.json")
    require(manifest["code"] == sources() and manifest["release"] == RELEASE
            and all(digest(dest/k) == v for k, v in manifest["files"].items())
            and all(digest(original/k) == v for k, v in manifest["model_inputs"].items())
            and manifest["allocation"] == {p: fingerprint(schedule(p)) for p in PANELS},
            "different challenge lock")
    return protocol.seal(dest, RELEASE, True, **PARAMETERS)


def collect_quality(dest, original, images, runtime, scratch, workers):
    keys = locked(dest, original)
    expected = reference.inventory(dest, keys["reference"])
    # The setup KUnit guest is the clean reference KUnit entry. Count it once.
    case = {"release": RELEASE, "build": "reference", "mode": "kunit"}
    out = quality.location(dest, case)
    if not out.exists():
        put(out, (dest / "setup/kunit.json.gz").read_bytes())
    quality.run_checks(dest, runtime, RELEASE, images, scratch, workers, keys,
                       names=ALL, kunit_expected=expected)


def score(dest, original, verify):
    keys, forecast, seen = fit(dest, original, True)
    inventory = reference.inventory(dest, keys["reference"])
    checks = quality.verify(dest, RELEASE, keys, names=ALL, kunit_expected=inventory)
    require(checks["reference-kunit.json.gz"]["sha256"] == digest(dest/"setup/kunit.json.gz"),
            "reference KUnit observation changed")
    trials, receipts = [], {}
    for p in PANELS:
        expected = {path_for(dest, row) for row in schedule(p)}
        require(expected == set((dest/"trials"/RELEASE/p).glob("*.json.gz")),
                "missing or extra challenge trial")
        for row in schedule(p):
            path = path_for(dest, row)
            trial = inspect_pack(path.read_bytes(), row, keys[row["build"]])
            identity = tag(trial)
            require(identity not in seen, "trial reused")
            seen.add(identity)
            trials.append({**row, "counts": counts(trial, p), "trial": identity})
            receipts[identity] = digest(path)
    comparisons = scoring.comparisons(trials, forecast)
    failed = {str(p.relative_to(dest)): digest(p) for p in sorted((dest/"failures").rglob("*"))
              if p.is_file()}
    result = scoring.analyze(comparisons, quality=not failed)
    files = {"trial-hashes.json": receipts, "quality.json": checks, "pairs.json": rounded(comparisons)}
    for name, doc in files.items():
        write_or_verify(dest/name, doc, verify)
    result["hashes"] = {k: digest(dest/k) for k in ["lock.json", *files]}
    result["failed_attempts"] = failed
    write_or_verify(dest/"results.json", rounded(result), verify)
    for cohort, doc in result["cohorts"].items():
        print(cohort, doc["pairs"], "pairs, error (pp)",
              {m: round(v["mae_pp"], 6) for m, v in doc["methods"].items()})
    print("Transfer targets", result["checks"])
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("freeze", "check", "quality", "collect",
                                       "score", "verify", "gate"))
    cli.add_argument("--dest", type=Path, default=DATA)
    cli.add_argument("--original", type=Path, default=ORIGINAL)
    cli.add_argument("--images", type=Path)
    cli.add_argument("--runtime", type=Path)
    cli.add_argument("--scratch", type=Path)
    cli.add_argument("--panel", choices=PANELS, default="standard")
    cli.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    cli.add_argument("--first", type=int, default=1)
    cli.add_argument("--last", type=int)
    args = cli.parse_args()
    if args.stage in ("freeze", "check"):
        fit(args.dest, args.original, args.stage == "check")
    elif args.stage in ("score", "verify", "gate"):
        report = score(args.dest, args.original, args.stage != "score")
        if args.stage == "gate" and not report["passes_transfer_targets"]:
            raise SystemExit(2)
    else:
        if not args.images or not args.runtime:
            cli.error("specify --images and --runtime")
        if args.stage == "quality":
            collect_quality(args.dest, args.original, args.images, args.runtime, args.scratch,
                            args.workers)
        else:
            locked(args.dest, args.original)
            collect.run_schedule(schedule(args.panel), args.runtime, args.panel, RELEASE,
                                 args.images, args.dest, args.scratch, args.workers,
                                 first=args.first, last=args.last)
