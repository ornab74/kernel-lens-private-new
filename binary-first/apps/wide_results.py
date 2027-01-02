"""Replay the second worker measurements. No VM or compiler on the replay path."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import median

import numpy as np

from evidence import load
from guest_images import VERSIONS
from language import require
from support import h, store
from wide_bench import (DEST, HOME, METHODS, NAMES, PLAN, ROUNDS, RUNS, WARM,
                        check, order, path, schedule, tasks)

BASES = ("original", "gcc", "tcc")
PRIMARY = (*NAMES[:4], "pipe")


def host_stats(data, plan):
    require(data["plan"] == h(PLAN.read_bytes()) and len(data["environment"]["cpu"]) == 1, "host identity")
    times = {}
    for event, row in zip(order(plan["cases"]), data["times"], strict=True):
        r, k, method, ns = row
        require((r, k, method) == event and type(ns) is int and ns > 0, "order or clock")
        if r >= WARM:
            times[(r-WARM, k, method)] = ns
    require(len(times) == ROUNDS*len(plan["cases"])*len(METHODS), "workload panel")

    def total_ratio(keys, method, r):
        return (sum(times[r, k, method] for k in keys) /
                sum(times[r, k, "revised"] for k in keys))

    cases = {}
    for k, item in plan["cases"].items():
        stats = {m: median(times[r, k, m] for r in range(ROUNDS)) for m in METHODS}
        ratios = {m: median(total_ratio([k], m, r) for r in range(ROUNDS)) for m in BASES}
        cases[k] = dict(group=item["group"], median_ns=stats, speedup=ratios)
    groups = {}
    for group in (*PRIMARY, "primary", "large", "reports", "fresh"):
        selected = [c for c in cases.values() if c["group"] in (PRIMARY if group == "primary" else [group])]
        ratios = {}
        for m in BASES:
            nums = [c["speedup"][m] for c in selected]
            ratios[m] = dict(speedup=median(nums), faster=sum(n > 1 for n in nums))
        groups[group] = dict(workloads=len(selected), ratios=ratios)
    fresh = [k for k, info in cases.items() if info["group"] == "fresh"]
    require(len(fresh) == 6 and groups["primary"]["workloads"] == 80, "cohorts")
    bundle = {}
    rng = np.random.default_rng(76229)
    indices = ((rng.integers(0, ROUNDS, (20000, ROUNDS//3, 1))+np.arange(3)) % ROUNDS).reshape(-1, ROUNDS)
    for m in BASES:
        ratios = [total_ratio(fresh, m, r) for r in range(ROUNDS)]
        draws = np.median(np.array(ratios)[indices], axis=1)
        low, high = np.percentile(draws, [2.5, 97.5])
        bundle[m] = dict(speedup=median(ratios), low=float(low), high=float(high))
    return dict(groups=groups, fresh_bundle=bundle, cases=cases, timed=len(times),
                total=len(data["times"]), environment=data["environment"])


def guest_stats(folder, plan, files):
    runs, identity = {}, None
    for v, r in tasks():
        item = path(folder, v, r)
        doc = load(item)
        runs[v, r] = check(doc, plan, v, r)
        if identity is None:
            identity = doc["environment"]
        require(doc["environment"] == identity, "guest setup drift")
        files[item.name] = h(item.read_bytes())
    results = {}
    for key in (*NAMES, "bundle"):
        report = {}
        selected = NAMES if key == "bundle" else [key]
        for j, metric in enumerate(("kernel", "user", "total")):
            by = {}
            for v in VERSIONS:
                original, revised = [[sum(runs[v, r][k, arm][j] for k in selected) for r in range(RUNS)]
                                     for arm in (0, 1)]
                delta = [100*(b/a-1) for a, b in zip(original, revised, strict=True)]
                by[v] = dict(change=median(delta), original=median(original), revised=median(revised),
                             low=min(delta), high=max(delta))
            vals = [d["change"] for d in by.values()]
            report[metric] = dict(versions=by, change=median(vals), low=min(vals), high=max(vals))
        results[key] = report
    return dict(boots=len(tasks()), intervals=len(tasks())*14, applications=len(tasks())*12,
                controls=len(tasks())*2, environment=identity, changes=results)


def main(create=False, folder=DEST, output=HOME/"results.json", guest_only=False):
    plan = schedule()
    files = {}
    guests = guest_stats(folder, plan, files)
    print("Guest median changes in kernel, user and total instructions")
    for k, results in guests["changes"].items():
        print(k, *(f'{stat["change"]:+.3f}%' for stat in results.values()))
    if guest_only:
        return
    source = folder/"host.json.gz"
    files[source.name] = h(source.read_bytes())
    require({p.name for p in folder.glob("*.json.gz")} == set(files), "unknown records")
    host = host_stats(load(source), plan)
    passed = host["fresh_bundle"]["original"]["low"] > 1 and guests["changes"]["bundle"]["total"]["high"] < 0
    doc = dict(plan=h(PLAN.read_bytes()), measurements=files, guest=guests, host=host,
               fresh_target_passed=passed)
    store(output, doc, create)
    print("Host median ratios vs original, gcc, tcc")
    for k, block in host["groups"].items():
        print(k, block["workloads"], *(f'{x["speedup"]:.3f}x ({x["faster"]})' for x in block["ratios"].values()))
    print("Fresh bundle", host["fresh_bundle"], passed)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--guest-only", action="store_true")
    cli.add_argument("--folder", type=Path, default=DEST)
    cli.add_argument("--output", type=Path, default=HOME/"results.json")
    main(**vars(cli.parse_args()))
