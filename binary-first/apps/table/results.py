"""Recalculate all table timings, paired ratios, losses and round-block intervals."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import median

import numpy as np
from evidence import load
from language import require
from support import h, store
from .bench import HOME, PLAN, TIMES, ROUNDS, WARM, methods, order, plan

BASES = ("second", "gcc", "native_gcc", "tcc")
OUTPUT = HOME/"results.json"


def interval(value, samples):
    low, high = np.percentile(samples, [2.5, 97.5])
    return dict(ratio=float(value), low=float(low), high=float(high))


def summarize(a, b, indices):
    # Axes are job, round. Each resample uses one set of paired blocks
    # for all jobs. Chunk the draws to bound temporary memory.
    ratios = a/b
    primary = np.median(ratios, axis=1)
    totals = a.sum(axis=0)/b.sum(axis=0)
    samples = []
    for idx in np.array_split(indices, 80):
        samples.extend(np.median(np.median(ratios[:, idx], axis=2), axis=0))
    return dict(workloads=len(a), wins=int(sum(primary > 1)),
                median=interval(np.median(primary), samples),
                bundle=interval(np.median(totals), np.median(totals[indices], axis=1)))


def compute(path=TIMES):
    schedule = plan()
    study = load(path)
    require(study["schedule"] == h(PLAN.read_bytes()) and
            len(study["environment"]["cpu"]) == 1, "plan or affinity")
    cases = schedule["cases"]
    images = study["images"]
    require(set(images) == set(cases), "image coverage")
    for k, doc in cases.items():
        ids = images[k]
        require(set(ids) == set(methods(doc)) and ids["third"] == doc["image"] and
                ids.get("second") == doc.get("second") and all(len(x) == 64 for x in ids.values()),
                "executable identity "+k)
    ns = {}
    for assignment, record in zip(order(cases), study["observations"], strict=True):
        r, k, m, value = record
        require((r, k, m) == assignment and type(value) is int and value > 0, "order or clock")
        if r >= WARM:
            ns[k, m, r-WARM] = value
    require(len(ns) == 3576, "incomplete timings")

    def times(k, m):
        return [ns[k, m, i] for i in range(ROUNDS)]

    summary = {}
    for k, doc in cases.items():
        medians = {m: median(times(k, m)) for m in methods(doc)}
        impact = {m: median(ns[k, m, i]/ns[k, "third", i] for i in range(ROUNDS))
                  for m in BASES if m in medians}
        summary[k] = dict(group=doc["group"], median_ns=medians, speedup=impact)

    rng = np.random.default_rng(69522)
    blocks = rng.integers(0, ROUNDS, (20_000, ROUNDS//4, 1))
    indices = ((blocks+np.arange(4)) % ROUNDS).reshape(-1, ROUNDS)
    groups = {}
    for label in ("primary", "reports", "broad", "aggregate", "all"):
        groups[label] = {}
        for m in BASES:
            names = [k for k, row in cases.items()
                     if (label == "all" or row["group"] == label) and m in methods(row)]
            if names:
                a, b = (np.asarray([times(k, method) for k in names]) for method in (m, "third"))
                groups[label][m] = summarize(a, b, indices)
    require(groups["primary"]["second"]["workloads"] == 16 and
            groups["all"]["second"]["workloads"] == 25 and groups["all"]["gcc"]["workloads"] == 31,
            "cohorts")
    return dict(host=study["environment"], schedule=study["schedule"], raw=h(path.read_bytes()),
                total=len(study["observations"]), measured=len(ns), cases=summary, groups=groups,
                primary_passed=groups["primary"]["second"]["median"]["low"] > 1)


def main(create=False, path=TIMES, output=OUTPUT):
    doc = compute(path)
    store(output, doc, create)
    print("Table trials", doc["total"], "timed", doc["measured"], "primary passed", doc["primary_passed"])
    for k, group in doc["groups"].items():
        print(k, *[f'{m} {v["median"]["ratio"]:.3f}x ({v["wins"]}/{v["workloads"]})'
                   for m, v in group.items()])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--path", type=Path, default=TIMES)
    cli.add_argument("--output", type=Path, default=OUTPUT)
    main(**vars(cli.parse_args()))
