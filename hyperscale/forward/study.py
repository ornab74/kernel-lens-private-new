"""Lock, execute, score and replay the forward Linux experiment."""

import argparse
from pathlib import Path

from ..transport import design as second
from ..transport import reference, study as previous
from ..unseen import collect, protocol, quality
from ..unseen.design import DATA as FIRST, fingerprint, require
from ..unseen.records import (PANELS, counts, digest, inspect_pack, path_for, put, read,
                              tag, write_or_verify)
from ..unseen.scoring import rounded
from . import design, learn, scoring
from .design import ALL, DATA, HERE, RELEASE, schedule


def sources():
    names = ("PLAN.md", "METHODS.md", "design.py", "learn.py", "scoring.py",
             "study.py", "build.py", "reference.py")
    return {**previous.sources(), **{"hyperscale/forward/"+name: digest(HERE/name) for name in names}}


def seal(dest, first, earlier):
    keys = protocol.seal(dest, RELEASE, True, **design.PARAMETERS)
    prior = {read(p)["binary"]["text"] for folder in (first, earlier)
             for p in (folder/"builds").glob("*/*.json")}
    for name in ALL:
        text = read(dest/"builds"/RELEASE/(name+".json"))["binary"]["text"]
        require(text not in prior, "repeated executable code in forward sample")
        prior.add(text)
    return keys


def upstream(first, earlier):
    docs = ("pairs.json", "results.json", "lock.json", "trial-hashes.json")
    return {label: {k: digest(folder/k) for k in files}
            for label, folder, files in (("first", first, (*docs, "model.json")),
                                         ("second", earlier, (*docs, "target-reference.json",
                                                               "update.json")))}


def history_keys(first, earlier):
    seen = set(read(first/"lock.json")["training_observations"].values())
    for folder in (first, earlier):
        seen.update(read(folder/"trial-hashes.json"))
    seen.update(v["trial"] for v in read(earlier/"lock.json")["stock_inputs"].values())
    require(len(seen) == 144+444+192+16, "source trial reused")
    return seen


def fit(dest, first, earlier, verify):
    if not verify:
        require(not (dest/"trials").exists() and not (dest/"quality").exists(),
                "late forecast lock")
    require(all(not dest.resolve().is_relative_to(p.resolve()) and
                not p.resolve().is_relative_to(dest.resolve()) for p in (first, earlier)),
            "overlapping study paths")
    previous.score(earlier, first, True)
    keys = seal(dest, first, earlier)
    seen = history_keys(first, earlier)
    source = read(first/"model.json")
    target, setup = reference.inputs(dest, source, keys["reference"], seen, design)
    inventory = reference.inventory(dest, keys["reference"], design)
    learned = learn.fit(read(first/"pairs.json"), read(earlier/"pairs.json"), source,
                        read(earlier/"target-reference.json"))
    estimates = learn.forecast(source, target, read(earlier/"update.json"), learned)
    docs = {"corrections.json": learned, "target-reference.json": target,
            "forecasts.json": estimates}
    for name, data in docs.items():
        write_or_verify(dest/name, data, verify)
    lock = {"schema": 1, "release": RELEASE, "code": sources(), "stock_inputs": setup,
            "source_inputs": upstream(first, earlier), "kunit": fingerprint(inventory),
            "files": {k: digest(dest/k) for k in [*docs, f"images-{RELEASE}.json",
                                                  "setup/kunit.json.gz"]},
            "allocation": {p: fingerprint(schedule(p)) for p in PANELS}}
    write_or_verify(dest/"lock.json", lock, verify)
    print("Verified" if verify else "Frozen", RELEASE, lock["files"]["forecasts.json"], flush=True)
    return keys, estimates, seen, inventory


def locked(dest, first, earlier):
    doc = read(dest/"lock.json")
    require(doc["release"] == RELEASE and doc["schema"] == 1 and doc["code"] == sources()
            and doc["source_inputs"] == upstream(first, earlier)
            and all(digest(dest/name) == h for name, h in doc["files"].items())
            and doc["allocation"] == {p: fingerprint(schedule(p)) for p in PANELS},
            "forward inputs changed")
    return seal(dest, first, earlier)


def collect_quality(dest, keys, images, runtime, scratch, workers):
    inventory = reference.inventory(dest, keys["reference"], design)
    case = {"release": RELEASE, "build": "reference", "mode": "kunit"}
    output = quality.location(dest, case)
    if not output.exists():
        put(output, (dest/"setup/kunit.json.gz").read_bytes())
    require(digest(output) == digest(dest/"setup/kunit.json.gz"), "changed reference KUnit data")
    quality.run_checks(dest, runtime, RELEASE, images, scratch, workers, keys,
                       names=ALL, kunit_expected=inventory)


def score(dest, first, earlier, verify):
    keys, estimates, seen, inventory = fit(dest, first, earlier, True)
    checks = quality.verify(dest, RELEASE, keys, names=ALL, kunit_expected=inventory)
    require(checks["reference-kunit.json.gz"]["sha256"] == digest(dest/"setup/kunit.json.gz"),
            "inconsistent reference KUnit data")
    trials, files = [], {}
    require({p for p in (dest/"trials").rglob("*.json.gz")} ==
            {path_for(dest, r) for p in PANELS for r in schedule(p)}, "incomplete forward schedule")
    for panel in PANELS:
        for row in schedule(panel):
            file = path_for(dest, row)
            sample = inspect_pack(file.read_bytes(), row, keys[row["build"]])
            token = tag(sample)
            require(token not in seen, "repeated observation")
            seen.add(token)
            files[token] = digest(file)
            trials.append({**row, "trial": token, "counts": counts(sample, panel)})
    rows = scoring.pairs(trials, estimates)
    failures = {str(p.relative_to(dest)): digest(p) for p in sorted((dest/"failures").rglob("*"))
                if p.is_file()}
    report = scoring.analyze(rows, quality=not failures)
    docs = {"pairs.json": rounded(rows), "quality.json": checks, "trial-hashes.json": files}
    for name, data in docs.items():
        write_or_verify(dest/name, data, verify)
    report["failed_attempts"] = failures
    report["hashes"] = {k: digest(dest/k) for k in ("lock.json", *docs)}
    write_or_verify(dest/"results.json", rounded(report), verify)
    print("Forward MAE (pp)", {m: round(v, 6) for m, v in report["macro_mae_pp"].items()})
    print("Forward checks", report["checks"])
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("freeze", "check", "quality", "collect",
                                       "score", "verify", "gate"))
    cli.add_argument("--dest", type=Path, default=DATA)
    cli.add_argument("--first-study", type=Path, default=FIRST)
    cli.add_argument("--second-study", type=Path, default=second.DATA)
    cli.add_argument("--images", type=Path)
    cli.add_argument("--runtime", type=Path)
    cli.add_argument("--scratch", type=Path)
    cli.add_argument("--panel", choices=PANELS, default="standard")
    cli.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    cli.add_argument("--first", type=int, default=1)
    cli.add_argument("--last", type=int)
    args = cli.parse_args()
    roots = args.dest, args.first_study, args.second_study
    if args.stage in ("freeze", "check"):
        fit(*roots, args.stage == "check")
    elif args.stage in ("score", "verify", "gate"):
        result = score(*roots, args.stage != "score")
        if args.stage == "gate" and not result["lab_shadow_eligible"]:
            raise SystemExit(2)
    else:
        if not args.images or not args.runtime:
            cli.error("specify --images and --runtime")
        ids = locked(*roots)
        if args.stage == "quality":
            collect_quality(args.dest, ids, args.images, args.runtime, args.scratch, args.workers)
        else:
            collect.run_schedule(schedule(args.panel), args.runtime, args.panel, RELEASE,
                                 args.images, args.dest, args.scratch, args.workers,
                                 first=args.first, last=args.last)
