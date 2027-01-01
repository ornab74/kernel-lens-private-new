"""Independent replay of all policy comparisons and the Nginx error-routing endpoint."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import median

import numpy as np

from evidence import load
from guest_images import VERSIONS
from kernel_prep import N, RATES
from packed_bench import (BOOTS, FOLDER, HOME, MIXES, PLAN, REPEATS, WARM, fixtures, path,
                          read_plan, tasks, validate)
from support import h, store
from language import require

ENDPOINTS = {"original_vs_none": (0, 1), "compact_vs_original": (1, 2), "compact_vs_none": (0, 2)}


def check(folder, host=True):
    plan = read_plan()
    files = fixtures()
    require(plan["inputs"] == {k: [h(v), len(v)] for k, v in files.items()}, "input replay")
    require(plan["accepted"] == [sum(files[f"expected-{i}"]) for i in range(len(MIXES))], "verdicts")
    expected = tasks()+([("host", 0)] if host else [])
    names = {path(folder, v, r).name for v, r in expected}
    require({x.name for x in folder.glob("*.json.gz") if host or not x.name.startswith("host-")} == names,
            "incomplete evidence")
    toolsets, runs, identity = {}, {}, {}
    for v, r in expected:
        item = path(folder, v, r)
        obs = load(item)
        env = obs["environment"]
        typ = "host" if v == "host" else "guest"
        require(env == toolsets.setdefault(typ, env), "environment changed")
        require(typ != "host" or len(env["cpu"]) == 1, "affinity")
        values = validate(obs, plan, v, r)
        runs.setdefault(v, {}).update(values)
        identity[item.name] = h(item.read_bytes())
    return runs, toolsets, identity, plan["accepted"]


def summarize(rows, baseline, candidate, windows, draws):
    result = {}
    for metric, index in (("kernel", 0), ("user", 1), ("total", 2), ("host_ns", 0)):
        host = metric == "host_ns"
        if host and "host" not in rows:
            continue
        groups = {}
        for group in (("host",) if host else VERSIONS):
            block = rows[group]
            trials = range(WARM, WARM+REPEATS) if host else range(BOOTS)

            def sums(arm):
                return [sum(block[i, slot, arm][index] for slot in windows) for i in trials]

            a, b = sums(baseline), sums(candidate)
            changes = [100*(y/x-1) for x, y in zip(a, b, strict=True)]
            stats = dict(change=median(changes), baseline=median(a), candidate=median(b),
                         faster=sum(x < 0 for x in changes), n=len(changes))
            if host:
                bootstrap = np.median(np.array(changes)[draws], axis=1)
                low, high = np.percentile(bootstrap, [2.5, 97.5])
                stats.update(low=float(low), high=float(high))
                result[metric] = stats
            else:
                groups[group] = stats
        if not host:
            values = [item["change"] for item in groups.values()]
            result[metric] = dict(versions=groups, change=median(values), low=min(values), high=max(values))
    if "host_ns" in result:
        result["less_work_and_time"] = bool(result["kernel"]["high"] < 0 and result["host_ns"]["high"] < 0)
    return result


def compute(folder, host=True):
    rows, env, ids, accepted = check(folder, host)
    seed = 216238
    rng = np.random.default_rng(seed)
    blocks = rng.integers(0, REPEATS, (20_000, REPEATS//6, 1))
    draws = ((blocks+np.arange(6)) % REPEATS).reshape(-1, REPEATS)
    groups = {str(v): [i] for i, v in enumerate(RATES)}
    groups["nginx"] = list(range(len(RATES), len(MIXES)))
    results = {}
    for label, slots in groups.items():
        report = dict(packets=len(slots)*N, retained=sum(accepted[i] for i in slots))
        for batch, first in (("single", 0), ("batch", 3)):
            report[batch] = {name: summarize(rows, a+first, b+first, slots, draws)
                             for name, (a, b) in ENDPOINTS.items()}
        results[label] = report
    boots = BOOTS*len(VERSIONS)
    intervals = len(MIXES)*6
    checks = dict(boots=boots, controls=2*boots, guest_intervals=boots*(intervals+2),
                  guest_packets=N*intervals*boots, host_packets_including_warmup=N*intervals*(WARM+REPEATS),
                  host_observations=REPEATS*intervals, retained_per_log=sum(accepted[len(RATES):]),
                  log_records=4*N, assumed_severity_threshold=5)
    return dict(schedule=h(PLAN.read_bytes()), observations=ids, conditions=env, results=results,
                checks=checks, bootstrap_seed=seed)


def main(create=False, folder=FOLDER, output=HOME/"results.json", guest_only=False):
    doc = compute(folder, not guest_only)
    if not guest_only:
        store(output, doc, create)
    print(doc["checks"])
    for batch in ("single", "batch"):
        print(batch, "guest kernel and native host change, percent")
        for label, report in doc["results"].items():
            fields = []
            for name in ("compact_vs_original", "compact_vs_none"):
                entry = report[batch][name]
                fields.extend(f'{entry[m]["change"]:+.3f}' for m in ("kernel", "host_ns") if m in entry)
            print(label, *fields)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--guest-only", action="store_true")
    cli.add_argument("--folder", type=Path, default=FOLDER)
    cli.add_argument("--output", type=Path, default=HOME/"results.json")
    main(**vars(cli.parse_args()))
