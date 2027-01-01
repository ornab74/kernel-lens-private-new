"""Cross-fitted historical error bands. See UNCERTAINTY.md for limits."""

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from .design import DATA, HERE, RELEASES, calibration, fingerprint, require
from .model import TRAIN, fit, graph, means, propagate
from .records import digest, read, write_or_verify
from .scoring import avg, group, quantile, ratio, rounded
from .training import training


def holdout(data, cycle):
    """Separate an entire cycle, including every one of its shared controls."""
    rows = calibration()
    require(cycle in range(1, 7), "invalid calibration fold")
    original = data["samples"]["standard"]
    repeats = Counter(r["build"] for r in rows)
    # training() always appends calibration observations after history, in
    # assignment order within each build. Never include them twice.
    prior = {k: len(v)-repeats[k] for k, v in original.items()}
    require(min(prior.values()) > 0, "missing historical training data")
    remaining = {k: v[:prior[k]] for k, v in original.items()}
    test = defaultdict(dict)
    for row in rows:
        k = row["build"]
        sample = original[k][prior[k]]
        prior[k] += 1
        if row["cycle"] == cycle:
            test[row["block"]][k] = sample
        else:
            remaining[k].append(sample)
    require(len(test) == 3 and all(len(v) == 4 and "base" in v for v in test.values()),
            "incomplete fold")
    return {"features": data["features"], "samples": {**data["samples"], "standard": remaining}}, test


def calibrate(data):
    errors = []
    for cycle in range(1, 7):
        subset, test = holdout(data, cycle)
        model = fit(subset)
        solver = graph(model, "standard")
        total = sum(means(model, "standard").values())
        for block, cases in test.items():
            reference = sum(cases["base"].values())
            residuals = {}
            for k, values in cases.items():
                if k == "base":
                    continue
                effects, _ = propagate(solver, "standard", TRAIN[k])
                prediction = float(100 * sum(effects.values()) / total)
                observed = ratio(sum(values.values()), reference)
                residuals[k] = abs(prediction-observed)
            errors.append({"cycle": cycle, "block": block, "absolute_errors_pp": residuals,
                           "maximum_pp": max(residuals.values())})
    maxima = [r["maximum_pp"] for r in errors]
    require(len(maxima) == 18, "incomplete calibration")
    ranks = {str(p): Fraction(p * (len(maxima)+1), 100 * len(maxima)) for p in (80, 90)}
    widths = {k: quantile(maxima, prob) for k, prob in ranks.items()}
    return {"calibration": errors, "half_widths_pp": widths}


def lock(dest, verify=False):
    if not verify:
        require(not (dest / "trials").exists() and not (dest / "quality").exists(),
                "bands must precede evaluation")
    original = read(dest / "lock.json")
    data = training(dest)
    require(fingerprint(data) == original["training_sha256"], "different calibration inputs")
    doc = calibrate(data)
    doc["point_lock"] = digest(dest / "lock.json")
    doc["implementation"] = digest(Path(__file__))
    doc["plan"] = digest(HERE / "UNCERTAINTY.md")
    write_or_verify(dest / "bands.json", rounded(doc), verify)
    return rounded(doc)


def assess(rows, width, target):
    require(target in (80, 90) and width >= 0, "invalid band")
    blocks = group(rows, "release", "cycle", "block")
    require(blocks and all(len(v) == 4 for v in blocks.values()), "incomplete test block")
    errors = [r["error_pp"]["field"] for r in rows]
    decisions = [(r["predictions_pct"]["field"], r["measured_pct"]) for r in rows
                 if abs(r["predictions_pct"]["field"]) > width]
    k = sum(e <= width for e in errors)
    complete = sum(all(r["error_pp"]["field"] <= width for r in v) for v in blocks.values())
    return {"pairs": len(rows), "blocks": len(blocks), "covered_pairs": k,
            "covered_blocks": complete, "pair_coverage": k/len(rows),
            "block_coverage": complete/len(blocks), "full_width_pp": 2*width,
            "mean_interval_score_pp": 2*width + 200*avg(max(0, e-width) for e in errors)/(100-target),
            "directions": len(decisions), "abstained": len(rows)-len(decisions),
            "wrong_direction": sum(y*p <= 0 for p, y in decisions)}


def evaluate(dest, bands, verify):
    require(read(dest / "results.json")["hashes"]["pairs.json"] == digest(dest / "pairs.json")
            and bands["point_lock"] == digest(dest / "lock.json"), "modified point forecast study")
    rows = [r for r in read(dest / "pairs.json") if r["panel"] == "standard"]
    require(len(rows) == 240, "missing standard pairs")
    report = {"bands": digest(dest / "bands.json"), "pairs": digest(dest / "pairs.json")}
    for target, w in bands["half_widths_pp"].items():
        report[target] = {"both": assess(rows, w, int(target))}
        for r in RELEASES:
            report[target][r] = assess([row for row in rows if row["release"] == r], w, int(target))
    write_or_verify(dest / "coverage.json", rounded(report), verify)
    return rounded(report)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("freeze", "check", "score", "verify"))
    cli.add_argument("--dest", type=Path, default=DATA)
    args = cli.parse_args()
    out = lock(args.dest, args.stage != "freeze")
    print("Proposed half-widths (pp)", out["half_widths_pp"])
    if args.stage in ("score", "verify"):
        result = evaluate(args.dest, out, args.stage == "verify")
        for target in ("80", "90"):
            print(target, result[target]["both"])
