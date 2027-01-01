"""Lock the application forecasts before any changed kernel is measured."""

import argparse
from pathlib import Path

from ..crossseries import study as previous
from ..crossseries.guests import path
from ..unseen import protocol
from ..unseen.design import fingerprint, require
from ..unseen.records import digest, read, tag, write_or_verify
from ..unseen.scoring import rounded
from . import audit, guests, learn, scoring
from .design import ALL, DATA, HERE, JOBS, PARAMETERS, RELEASE


FORECAST = ("setup.json", "learner.json", "forecasts.json")


def source_files():
    files = ("PLAN.md", "METHODS.md", "config.sha256", "linux-6.13.12.config",
             "design.py", "build.py", "runtime.json", "runtime.py", "application.py",
             "guests.py", "learn.py", "audit.py", "scoring.py", "study.py")
    return {**previous.sources(), **{"hyperscale/workloads/"+f: digest(HERE/f) for f in files}}


def keys(dest):
    ids = protocol.seal(dest, RELEASE, True, **PARAMETERS)
    known = set()
    for p in learn.SOURCES:
        require(not dest.resolve().is_relative_to(p.DATA.resolve()) and
                not p.DATA.resolve().is_relative_to(dest.resolve()), "overlapping records")
        known.update(read(f)["binary"]["text"] for f in (p.DATA/"builds").glob("*/*.json"))
    require(len(known) == 134 and all(read(dest/"builds"/RELEASE/(k+".json"))["binary"]["text"]
                                    not in known for k in ALL), "repeated executable code")
    return ids


def lock(dest):
    training = {}
    for module in learn.SOURCES:
        first = module is learn.first
        names = ("results.json", "pairs.json", "model.json" if first else "target-reference.json")
        training[module.HERE.name] = {k: digest(module.DATA/k) for k in names}
    return {"schema": 1, "release": RELEASE, "sources": source_files(),
            "allocation": {s: fingerprint(list(guests.subjects(s))) for s in guests.STAGES},
            "training": training, "files": {k: digest(dest/k) for k in
                                           (*FORECAST, "images-"+RELEASE+".json")}}


def forecast(target):
    original = read(learn.first.DATA/"model.json")
    stocks = {**dict.fromkeys(learn.first.RELEASES, original),
              **{m.RELEASE: read(m.DATA/"target-reference.json") for m in learn.SOURCES[1:]}}
    data = learn.source_rows([read(m.DATA/"pairs.json") for m in learn.SOURCES], stocks)
    selected = learn.select(data)
    estimates = learn.forecast(selected, original, target)
    selected["verification"] = audit.verify(data, selected, estimates, original, target)
    return selected, estimates


def setup(dest):
    ids = keys(dest)
    seen = set()
    target = guests.inputs(dest, ids["reference"], seen)
    return ids, seen, target


def freeze(dest, verify):
    if not verify:
        require(not (dest/"trials").exists() and
                not any(path(dest, r).exists() for r in guests.subjects("quality")),
                "forecast registration is too late")
    previous.score(learn.cross.DATA, True)
    ids, seen, target = setup(dest)
    selected, estimates = forecast(target)
    # Preserve very small normalization constants. Fixed decimal rounding can
    # distort a rate that is expressed per million reference instructions.
    for name, doc in zip(FORECAST, (target, selected, rounded(estimates)), strict=True):
        write_or_verify(dest/name, doc, verify)
    write_or_verify(dest/"lock.json", lock(dest), verify)
    print("Verified" if verify else "Locked", "application forecasts and independent fits",
          digest(dest/"forecasts.json"), flush=True)
    return ids, seen, target["contracts"], read(dest/"forecasts.json")


def score(dest, verify):
    ids, seen, contracts, estimates = freeze(dest, True)
    expected = {path(dest, r) for stage in guests.STAGES for r in guests.subjects(stage)
                if "name" not in r}
    require({f for section in ("trials", "quality") for f in (dest/section).rglob("*")
             if f.is_file()} == expected, "unexpected evaluation or correctness records")
    trials, hashes, checks = [], {}, {}
    for stage in guests.STAGES:
        for r in guests.subjects(stage):
            if "name" in r:
                continue
            trial, token = guests.item(dest, r, ids[r["build"]], contracts)
            identity = tag(trial)
            if stage != "setup":
                require(identity not in seen, "reused trial")
                seen.add(identity)
            if stage == "evaluate":
                hashes[identity] = token
                trials.append({**r, "trial": identity,
                               "counts": {j: trial["cases"][j]["kernel"] for j in JOBS}})
            else:
                summary = ({k: len(trial[k]) for k in ("suites", "passed", "skipped")}
                           if r["mode"] == "kunit" else trial["audit"][1])
                checks[path(dest, r).name] = {"sha256": token, **summary}
    require(len(seen) == 110 and len(checks) == 26 and len(hashes) == 80,
            "incomplete workload extension")
    pairs = scoring.pairs(trials, estimates)
    report = scoring.analyze(trials, pairs, estimates, guests.rejected(dest))
    files = {"pairs.json": rounded(pairs), "quality.json": checks, "trial-hashes.json": hashes}
    for name, doc in files.items():
        write_or_verify(dest/name, doc, verify)
    report["inputs"] = {k: digest(dest/k) for k in ("lock.json", *files)}
    write_or_verify(dest/"results.json", rounded(report), verify)
    for name in ("primary", "suite"):
        print(name, "MAE (pp)", {k: round(v["mae_pp"], 6) for k, v in report[name].items()})
    print("Checks", report["checks"])
    return report


def collect(stage, dest, **kwargs):
    contract = None
    if stage == "setup":
        keys(dest)
    else:
        _, _, target = setup(dest)
        require(read(dest/"lock.json") == lock(dest) and read(dest/"setup.json") == target,
                "workload forecast lock mismatch")
        contract = target["contracts"]
    guests.run(stage, dest, contract=contract, **kwargs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=(*guests.STAGES, "freeze", "check", "score", "verify", "gate"))
    parser.add_argument("--dest", type=Path, default=DATA)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    for name in ("images", "standard", "jobs", "audit", "scratch"):
        parser.add_argument("--"+name, type=Path)
    opts = vars(parser.parse_args())
    stage = opts.pop("stage")
    dest = opts.pop("dest")
    if stage in guests.STAGES:
        if any(not value for value in opts.values()):
            parser.error("provide images, runtimes and scratch")
        collect(stage, dest, **opts)
    elif stage in ("freeze", "check"):
        freeze(dest, stage == "check")
    else:
        result = score(dest, stage != "score")
        if stage == "gate" and not all(result["checks"].values()):
            raise SystemExit(2)
