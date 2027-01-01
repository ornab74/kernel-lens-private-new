"""Analyze registered, paired trials. A speed ratio over one favors model output."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
from statistics import median

import numpy as np

from benchmark import (DIRECT, FIXED, LOWER, PLAN, ROUNDS, TARGET, WARM, plan, schedule)
from evidence import load
from language import ROOT, require
from support import h, store

PRIMARY = (*FIXED, "pipe")
FIELDS = ("create", "run", "first", "size")
RESULTS = ROOT/"timing/results.json"
SEED = 917460
DRAWS = 20_000


def verify(doc):
    spec = plan()
    require(doc["plan"] == h(PLAN.read_bytes()), "different timing schedule")
    require(len(doc["platform"]["cpu"]) == 1, "missing CPU affinity")
    all_rows = defaultdict(lambda: defaultdict(list))
    trials = 0
    for row, assignment in zip(doc["rows"], schedule(spec["cases"]), strict=True):
        r, key, method, create, run, first, size = row
        require((r, key, method) == assignment, "timing order")
        item = spec["cases"][key]
        cost = method != "utility"
        execute = method not in LOWER and item["group"] != "gate"
        for value, needed in zip((create, run, first, size), (cost, execute, execute, cost)):
            require((type(value) is int and value > 0) if needed else value is None, "missing observation")
        if execute:
            require(first >= (create or 0)+run, "time components")
        if method in (*LOWER, DIRECT):
            require(size == item["raw"][0], "file size")
        if r >= WARM:
            all_rows[key][method].append(dict(zip(FIELDS, row[3:])))
            trials += 1
    records = {}
    for key in sorted(spec["cases"]):
        by = all_rows[key]
        methods, ratios = {}, {}
        for method, runs in by.items():
            require(len(runs) == ROUNDS, "missing pair")
            med = {field: median(o[field] for o in runs) for field in FIELDS if runs[0][field] is not None}
            if "run" in med:
                med["uses100"] = med["first"]+99*med["run"]
            methods[method] = med
            if method != DIRECT:
                ratios[method] = {k: median(a[k]/b[k] for a, b in zip(runs, by[DIRECT], strict=True))
                                  for k in med if k != "uses100"}
        for method, values in ratios.items():
            if "run" in values:
                values["uses100"] = methods[method]["uses100"]/methods[DIRECT]["uses100"]
        records[key] = dict(group=spec["cases"][key]["group"], ratios=ratios, medians=methods)
    return records, trials


def interval(items):
    # Draw within each named workload first. Each prompt has equal weight.
    groups = defaultdict(list)
    for k, v in items:
        groups[k].append(v)
    rng = np.random.default_rng(SEED)
    samples = [rng.choice(values, (DRAWS, len(values))) for values in groups.values()]
    draws = np.median(np.concatenate(samples, axis=1), axis=1)
    a, b = np.quantile(draws, [0.025, 0.975])
    observations = [v for _, v in items]
    return dict(median=median(observations), low=float(a), high=float(b),
                above_one=sum(v > 1 for v in observations), n=len(observations))


def group(items):
    methods, comparisons = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list))
    for obs in items:
        for name, stats in obs["medians"].items():
            for field, v in stats.items():
                methods[name][field].append(v)
        for name, stats in obs["ratios"].items():
            for field, v in stats.items():
                comparisons[name][field].append((obs["group"], v))
    ratios = {name: {field: interval(values) for field, values in fields.items()}
              for name, fields in comparisons.items()}
    times = {name: {field: median(values) for field, values in fields.items()}
             for name, fields in methods.items()}
    return dict(prompts=len(items), ratio=ratios, median=times)


def compute(path):
    doc = load(path)
    records, n = verify(doc)
    sections = {k: group([r for r in records.values() if r["group"] == k])
                for k in (*PRIMARY, "gate", "reports", "large")}
    sections["primary"] = group([r for r in records.values() if r["group"] in PRIMARY])
    require(sections["primary"]["prompts"] == 80 and len(records) == 103, "panel size")
    return dict(cases=records, groups=sections, measured=n, total=len(doc["rows"]),
                input=h(path.read_bytes()), schedule=doc["plan"], platform=doc["platform"],
                bootstrap=dict(seed=SEED, draws=DRAWS))


def main(create=False, path=TARGET, output=RESULTS):
    doc = compute(path)
    store(output, doc, create)
    print(doc["measured"], "trials after warm-ups")
    print("Workload, median creation (us), and paired ratios")
    for key, g in doc["groups"].items():
        print(key, round(g["median"]["model"]["create"]/1e3, 2),
              *[f'{m} '+"/".join(f'{g["ratio"][m][k]["median"]:.3f}'
                                for k in ("create", "first", "run", "uses100")
                                if k in g["ratio"][m]) for m in ("gcc", "tcc", "utility") if m in g["ratio"]])
    for k, fields in doc["groups"]["primary"]["ratio"].items():
        print(k, " ".join(f"{p} {v['above_one']}/{v['n']}" for p, v in fields.items()))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--path", type=Path, default=TARGET)
    cli.add_argument("--output", type=Path, default=RESULTS)
    main(**vars(cli.parse_args()))
