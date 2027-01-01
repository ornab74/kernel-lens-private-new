"""Two forecast locks isolate training, one-build adaptation and evaluation."""

import argparse
from pathlib import Path

from ..forward import design as third, study as previous
from ..transport import design as second
from ..unseen import design as first, protocol
from ..unseen.design import fingerprint, require
from ..unseen.records import PANELS, counts, digest, read, tag, write_or_verify
from ..unseen.scoring import rounded
from . import guests, learn, scoring
from .design import DATA, HERE, PARAMETERS, RELEASE


STAGES = ("setup", "anchor", "evaluate", "quality")
STUDIES = (first.DATA, second.DATA, third.DATA)


def sources():
    files = ("PLAN.md", "METHODS.md", "config.sha256", "linux-6.14.11.config",
             "design.py", "build.py", "guests.py", "learn.py", "scoring.py", "study.py")
    return {**previous.sources(), **{"hyperscale/crossseries/"+f: digest(HERE/f) for f in files}}


def upstream():
    return {**previous.upstream(first.DATA, second.DATA),
            "third": {name: digest(third.DATA/name) for name in
                      ("pairs.json", "results.json", "lock.json", "corrections.json",
                       "target-reference.json", "trial-hashes.json")}}


def keys(dest):
    require(all(not p.resolve().is_relative_to(dest.resolve()) and
                not dest.resolve().is_relative_to(p.resolve()) for p in STUDIES), "overlapping records")
    keys = protocol.seal(dest, RELEASE, True, **PARAMETERS)
    known = {read(f)["binary"]["text"] for p in STUDIES for f in (p/"builds").glob("*/*.json")}
    for name in keys:
        text = read(dest/"builds"/RELEASE/(name+".json"))["binary"]["text"]
        require(text not in known, "repeated kernel code")
        known.add(text)
    return keys


def assignment():
    return {s: fingerprint(list(guests.subjects(s))) for s in STAGES}


def setup(dest, image):
    seen = previous.history_keys(first.DATA, second.DATA)
    seen.update(read(third.DATA/"trial-hashes.json"))
    seen.update(d["trial"] for d in read(third.DATA/"lock.json")["stock_inputs"].values())
    require(len(seen) == 144+904+32, "prior samples overlap")
    original = read(first.DATA/"model.json")
    observations = guests.inputs(dest, original, image, seen)
    return observations, seen


def no_targets(dest):
    expected = {guests.path(dest, r) for r in guests.subjects("anchor")}
    require({p for p in (dest/"trials").rglob("*") if p.is_file()} == expected
            and not any(guests.path(dest, r).exists() for r in guests.subjects("quality")),
            "evaluation preceded calibration lock")


def freeze(dest, verify):
    if not verify:
        require(not (dest/"trials").exists() and
                not any(guests.path(dest, r).exists() for r in guests.subjects("quality")),
                "late cold forecast lock")
    previous.score(third.DATA, first.DATA, second.DATA, True)
    ids = keys(dest)
    (target, totals, contract, inputs), seen = setup(dest, ids["reference"])
    stocks = {**dict.fromkeys(first.RELEASES, read(first.DATA/"model.json")),
              second.RELEASE: read(second.DATA/"target-reference.json"),
              third.RELEASE: read(third.DATA/"target-reference.json")}
    training, forecasts = learn.train([read(root/"pairs.json") for root in STUDIES], stocks, target,
                                      read(third.DATA/"corrections.json"))
    files = {"cold.json": forecasts, "learner.json": training, "target-reference.json": target,
             "contracts.json": contract, "stock-totals.json": totals}
    for name, doc in files.items():
        write_or_verify(dest/name, doc, verify)
    lock = {"schema": 1, "release": RELEASE, "code": sources(), "training": upstream(),
            "stock": inputs, "allocation": assignment(), "files":
            {name: digest(dest/name) for name in (*files, "images-"+RELEASE+".json")}}
    write_or_verify(dest/"cold-lock.json", lock, verify)
    print("Verified" if verify else "Frozen", "cold forecasts", lock["files"]["cold.json"], flush=True)
    return ids, seen, contract, target, totals, forecasts


def locked(dest):
    """Re-parse the stock guests and sealed builds on every collection request."""
    lock = read(dest/"cold-lock.json")
    ids = keys(dest)
    (target, totals, contract, stock), seen = setup(dest, ids["reference"])
    require(lock["release"] == RELEASE and lock["schema"] == 1 and lock["code"] == sources()
            and lock["training"] == upstream() and lock["stock"] == stock
            and lock["allocation"] == assignment() and set(lock["files"]) ==
            {"cold.json", "learner.json", "target-reference.json", "stock-totals.json",
             "contracts.json", "images-"+RELEASE+".json"}
            and all(digest(dest/k) == h for k, h in lock["files"].items()), "cold lock mismatch")
    require(read(dest/"target-reference.json") == target and read(dest/"stock-totals.json") == totals
            and read(dest/"contracts.json") == contract, "changed reference data")
    return ids, seen, contract, target, totals, read(dest/"cold.json")


def measure(stage, dest, ids, seen, contract, forecasts):
    rows, receipt = [], {}
    for row in guests.subjects(stage):
        result, token = guests.item(dest, row, ids[row["build"]], contract)
        identity = tag(result)
        require(identity not in seen, "reused comparison guest")
        seen.add(identity)
        receipt[identity] = token
        rows.append({**row, "counts": counts(result, row["panel"]), "trial": identity})
    return scoring.pairs(rows, forecasts, stage == "anchor"), receipt


def adapt(dest, state, verify):
    if not verify:
        no_targets(dest)
    ids, seen, contract, target, totals, cold = state
    anchor, files = measure("anchor", dest, ids, seen, contract, cold)
    update, updated = {}, {}
    for p in PANELS:
        observed, = [r for r in anchor if r["panel"] == p]
        update[p], updated[p] = learn.update(target, cold[p], observed, totals[p], p)
    write_or_verify(dest/"updated.json", updated, verify)
    lock = {"cold_lock": digest(dest/"cold-lock.json"), "calibration": files,
            "observation": rounded(anchor), "update": rounded(update),
            "forecasts": digest(dest/"updated.json")}
    write_or_verify(dest/"update-lock.json", lock, verify)
    print("Verified" if verify else "Frozen", "single-build update", lock["forecasts"], flush=True)
    return updated


def score(dest, verify):
    state = freeze(dest, True)
    estimates = adapt(dest, state, True)
    ids, seen, contract, *_ = state
    scheduled = {guests.path(dest, row) for stage in ("anchor", "evaluate")
                 for row in guests.subjects(stage)}
    require({p for p in (dest/"trials").rglob("*") if p.is_file()} == scheduled, "changed trial set")
    rows, files = measure("evaluate", dest, ids, seen, contract, estimates)
    checks = {}
    for stage in ("setup", "quality"):
        for r in guests.subjects(stage):
            if "name" in r:
                continue
            t, token = guests.item(dest, r, ids[r["build"]], contract)
            if stage == "quality":
                require(tag(t) not in seen, "reused quality guest")
                seen.add(tag(t))
            summary = ({k: len(t[k]) for k in ("suites", "passed", "skipped")}
                       if r["mode"] == "kunit" else t["audit"][1])
            checks[guests.path(dest, r).name] = {"sha256": token, **summary}
    require(len(checks) == 28 and {p for p in (dest/"quality").rglob("*") if p.is_file()} ==
            {dest/"quality"/RELEASE/k for k in checks}, "incomplete quality set")
    require(len(seen) == 1080+244, "unexpected evidence total")
    report = scoring.analyze(rows, estimates, guests.failures(dest))
    data = {"trial-hashes.json": files, "pairs.json": rounded(rows), "quality.json": checks}
    for name, doc in data.items():
        write_or_verify(dest/name, doc, verify)
    report["inputs"] = {f: digest(dest/f) for f in ("cold-lock.json", "update-lock.json", *data)}
    write_or_verify(dest/"results.json", rounded(report), verify)
    print("Cross-series MAE (pp)", {k: round(v, 6) for k, v in report["macro_mae_pp"].items()})
    print("Cross-series checks", report["checks"])
    return report


def collect(stage, dest, images, runtimes, scratch, workers):
    keys(dest)
    contract = None
    if stage != "setup":
        state = locked(dest)
        contract = state[2]
        if stage in ("evaluate", "quality"):
            adapt(dest, state, True)
    guests.run(stage, dest, images, runtimes, scratch, workers, contract)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=(*STAGES, "freeze", "check", "update", "check-update",
                                           "score", "verify", "gate"))
    parser.add_argument("--dest", type=Path, default=DATA)
    parser.add_argument("--images", type=Path)
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    for panel in (*PANELS, "audit"):
        parser.add_argument("--"+panel, type=Path)
    args = parser.parse_args()
    dest, mode = args.dest, args.stage
    if mode in STAGES:
        if not args.images:
            parser.error("provide --images and the applicable guest runtimes")
        runtimes = {p: getattr(args, p) for p in (*PANELS, "audit")}
        collect(mode, dest, args.images, runtimes, args.scratch, args.workers)
    elif mode in ("freeze", "check"):
        freeze(dest, mode == "check")
    elif mode in ("update", "check-update"):
        adapt(dest, locked(dest), mode == "check-update")
    else:
        result = score(dest, mode != "score")
        if mode == "gate" and not all(result["checks"].values()):
            raise SystemExit(2)
