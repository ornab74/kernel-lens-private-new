"""Offline secondary analyses of complete performance evaluations."""

import argparse
from collections import defaultdict
import csv
from fractions import Fraction
from math import comb
from pathlib import Path

from ..forward import design as forward
from ..transport.design import DATA as SECOND, NEW, RELEASE, schedule as challenge
from ..unseen.design import DATA, LAB, RECIPES, RELEASES, require, schedule
from ..unseen.records import PANELS, digest, inspect_pack, path_for, read, tag, write_or_verify
from ..unseen.scoring import avg, group, ratio, rounded


HERE = Path(__file__).resolve().parent
BUDGETS = (1, 3, 6, 24)


def probabilities(forecast, previous, budget):
    """Exact winner distribution with uniform shortlist cutoff ties."""
    require(forecast.keys() == previous.keys() and 0 < budget <= len(previous), "invalid budget")
    order = lambda k: (previous[k], k)
    cut = sorted(forecast.values())[budget-1]
    inside = [k for k, point in forecast.items() if point < cut]
    boundary = sorted((k for k, point in forecast.items() if point == cut), key=order)
    n, left = len(boundary), budget-len(inside)
    best = min(inside, key=order) if inside else None
    denom = comb(n, left)
    outcome = defaultdict(Fraction)
    for j, k in enumerate(boundary):
        if best is not None and order(best) < order(k):
            break
        count = comb(n-j-1, left-1)
        if count:
            outcome[k] = Fraction(count, denom)
    if best is not None:
        outcome[best] = 1-sum(outcome.values())
    require(sum(outcome.values()) == 1 and min(outcome.values()) >= 0, "incomplete tie calculation")
    return outcome


def budgets(rows):
    by_cell = group(rows, "build")
    by_cycle = group(rows, "cycle")
    n = len(by_cell)
    require((n, len(by_cycle)) in ((24, 3), (24, 5), (38, 4)), "wrong rank study population")
    expected = {k[0] for k in by_cell}
    require(all(len(v) == n and {r["build"] for r in v} == expected for v in by_cycle.values()),
            "unbalanced cycles")
    methods = sorted(rows[0]["predictions_pct"])
    fixed = {m: {k[0]: cell[0]["predictions_pct"][m] for k, cell in by_cell.items()}
             for m in methods}
    require(all(r["predictions_pct"][m] == fixed[m][r["build"]] for r in rows for m in methods),
            "forecast depends on hidden cycle")
    fixed["random"] = dict.fromkeys(fixed[methods[0]], 0)
    scores = {b: defaultdict(list) for b in (*BUDGETS, n)}
    for (cycle,), test in sorted(by_cycle.items()):
        other = {k[0]: avg(r["measured_pct"] for r in v if r["cycle"] != cycle)
                 for k, v in by_cell.items()}
        label = {r["build"]: r["measured_pct"] for r in test}
        for budget in scores:
            for method, points in fixed.items():
                choice = probabilities(points, other, budget)
                scores[budget][method].append(sum(float(p)*label[k] for k, p in choice.items()))
    all_candidates = avg(scores[n]["random"])
    report = {}
    for b, results in scores.items():
        uniform = avg(results["random"])
        report[str(b)] = {k: {"held_out_pct": values, "mean_change_pct": avg(values),
                              "advantage_over_random_pp": uniform-avg(values),
                              "gap_to_all_pp": avg(values)-all_candidates}
                          for k, values in results.items()}
    require(all(abs(v["gap_to_all_pp"]) < 1e-10 for v in report[str(n)].values()),
            "shortlist of all builds must give the same outcome")
    return report


def raw_standard(dest, release, recipes):
    if release == forward.RELEASE:
        assignments = forward.schedule("standard")
    else:
        assignments = challenge("standard") if release == RELEASE else schedule(release, "standard")
    seals = read(dest/f"images-{release}.json")["images"]
    receipts = read(dest/"trial-hashes.json")
    data = {}
    for r in assignments:
        if r["build"] not in recipes and r["build"] != "reference":
            continue
        path = path_for(dest, r)
        value = inspect_pack(path.read_bytes(), r, seals[r["build"]])
        token = tag(value)
        require(token not in data and digest(path) == receipts[token], "incorrect workload record")
        data[token] = value["cases"]
    return data


def stress(rows, raw, forecast, method):
    with (LAB/"guest/cases.tsv").open() as f:
        groups = {r["id"]: r["group"] for r in csv.DictReader(f, delimiter="\t") if r["id"] != "noop"}
    require(set(groups) == set(PANELS["standard"]), "wrong workloads")
    core = [k for k, label in groups.items() if label not in ("monitor", "utilities")]
    require(len(core) == 21, "wrong stress mix")
    sets = {"all": list(groups), "without_monitors_and_utilities": core}
    for name in sorted(set(groups.values())):
        sets["group/"+name] = [k for k in groups if groups[k] == name]
    by_recipe = {}
    increases = []
    for (name,), cell in group(rows, "build").items():
        observed = defaultdict(list)
        jobs = defaultdict(list)
        for pair in cell:
            ref, new = raw[pair["reference"]], raw[pair["candidate"]]
            for j in groups:
                jobs[j].append(ratio(new[j]["kernel"], ref[j]["kernel"]))
            for key, indices in sets.items():
                for domain, fields in (("kernel", ["kernel"]), ("combined", ["kernel", "user"])):
                    v = sum(new[j][k] for j in indices for k in fields)
                    b = sum(ref[j][k] for j in indices for k in fields)
                    observed[domain+"/"+key].append(ratio(v, b))
            require(abs(observed["kernel/all"][-1]-pair["measured_pct"]) < 1e-9,
                    "different kernel measurement")
        pred = forecast[name]["job_pct"][method]
        for j, values in jobs.items():
            effect = avg(values)
            if effect > .5:
                increases.append({"build": name, "job": j, "kernel_pct": effect, "forecast_pct": pred[j],
                                  "positive_repetitions": sum(v > 0 for v in values)})
        by_recipe[name] = {"views_pct": {k: avg(v) for k, v in observed.items()},
                           "job_means_pct": {k: avg(v) for k, v in jobs.items()}}
    views = [v["views_pct"] for v in by_recipe.values()]
    return {"recipes": by_recipe, "method": method, "job_cells": len(by_recipe)*len(groups),
            "above_half_point": len(increases),
            "nonpositive_predictions_among_increases": sum(v["forecast_pct"] <= 0 for v in increases),
            "mean_over_recipes_pct": {k: avg(r[k] for r in views) for k in views[0]},
            "sign_reversals_from_kernel_all": {k: sum(r["kernel/all"]*r[k] < 0 for r in views)
                                               for k in views[0]},
            "increases": sorted(increases, key=lambda v: -v["kernel_pct"])}


def process(dest, release):
    population = {RELEASE: NEW, forward.RELEASE: forward.CANDIDATES}.get(release, RECIPES)
    doc = read(dest/"results.json")
    require(all(digest(dest/k) == v for k, v in doc["hashes"].items()), "changed result inputs")
    points = read(dest/"forecasts.json")["standard"]
    require(digest(dest/"forecasts.json") == (read(dest/"lock.json")["files"]["forecasts.json"]
            if release not in RELEASES else read(dest/"lock.json")["forecasts_sha256"]), "forecasts differ")
    rows = [r for r in read(dest/"pairs.json") if r["panel"] == "standard"
            and r.get("release", release) == release and r["build"] in population]
    require(all(r["predictions_pct"] == points[r["build"]]["suite_pct"] for r in rows),
            "prediction not from lock")
    raw = raw_standard(dest, release, population)
    method = {RELEASE: "updated", forward.RELEASE: "ensemble"}.get(release, "field")
    return {"source": digest(dest/"results.json"), "pairs": len(rows),
            "shortlists": budgets(rows), "workloads": stress(rows, raw, points, method)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("score", "verify"))
    cli.add_argument("--release", choices=(*RELEASES, RELEASE, forward.RELEASE))
    cli.add_argument("--first", type=Path, default=DATA)
    cli.add_argument("--second", type=Path, default=SECOND)
    cli.add_argument("--third", type=Path, default=forward.DATA)
    cli.add_argument("--out", type=Path, default=HERE/"results")
    args = cli.parse_args()
    for version in ([args.release] if args.release else [*RELEASES, RELEASE, forward.RELEASE]):
        root = {RELEASE: args.second, forward.RELEASE: args.third}.get(version, args.first)
        summary = process(root, version)
        write_or_verify(args.out/(version+".json"), rounded(summary), args.mode == "verify")
        method = summary["workloads"]["method"]
        print(version, "one-candidate choice", rounded(summary["shortlists"]["1"][method]),
              "job increases above 0.5 pp", summary["workloads"]["above_half_point"])
