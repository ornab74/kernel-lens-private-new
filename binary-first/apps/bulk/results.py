"""Reconstruct all paired time and Linux instruction changes from the signed-off schedule."""
from argparse import ArgumentParser
import json
from pathlib import Path
from statistics import median

import numpy as np

from boot.guest import archive
from evidence import load
from guest_images import VERSIONS
from language import require
from support import h, hashes, store
from .bench import HOME, INPUT, ORDERS, OUT, PLAN, SEED, check, fixtures, identity

RESULTS = HOME/"results.json"
STAGES = ("generate", "verify", "total")
METRICS = ("kernel", "user", "combined")
SIZES = (1, 16, 256)


def changes(values, size, stage, metric):
    return [100*(r[size][stage][metric]/r[1][stage][metric]-1) for r in values]


def absolute(values, metrics):
    return {str(size): {step: {key: median(r[size][step][key] for r in values) for key in metrics}
                        for step in STAGES} for size in SIZES}


def guest_stats(values):
    return {str(size): {step: {key: median(changes(values, size, step, key)) for key in METRICS}
                        for step in STAGES} for size in SIZES[1:]}


def host_stats(rows, settings):
    count, block = len(rows), settings["block"]
    require(count % block == 0, "unbalanced blocks")
    rng = np.random.default_rng(settings["seed"])
    starts = rng.integers(0, count, (settings["draws"], count//block, 1))
    idx = ((starts+np.arange(block)) % count).reshape(-1, count)

    def result(size, step):
        data = np.array(changes(rows, size, step, "ns"))
        low, high = np.percentile(np.median(data[idx], axis=1), [2.5, 97.5])
        return dict(median=float(np.median(data)), low=float(low), high=float(high),
                    faster=int((data < 0).sum()))

    return {str(size): {step: result(size, step) for step in STAGES} for size in SIZES[1:]}


def compute(folder=OUT):
    plan = json.loads(PLAN.read_bytes())
    require(plan["input"] == hashes(*INPUT) and plan["seed"] == SEED and
            plan["orders"] == [list(x) for x in ORDERS] and
            plan["shift"] == {v: i for i, v in enumerate(VERSIONS)} and
            (plan["rounds"], plan["warm"], plan["host"]) == (6, 6, 36), "protocol")
    files, workload, _ = fixtures()
    _, inventory = archive(files)
    require(identity(plan)["inventory"] == inventory and workload == plan["positions"], "workload")
    paths = {v: folder/(v+".json.gz") for v in (*VERSIONS, "host")}
    require(set(paths.values()) == set(folder.glob("*.json.gz")), "incomplete raw records")
    env, guest, counts = None, {}, {}
    for version in VERSIONS:
        record = load(paths[version])
        values = check(record, plan, version)
        if folder == OUT:
            require(record["inventory"] == plan["inventory"], "different archived supervisor")
        if env is None:
            env = record["environment"]
        require(env == record["environment"], "different guest tools")
        guest[version] = guest_stats(values)
        counts[version] = absolute(values, METRICS)
    host = load(paths["host"])
    native = check(host, plan, "host")[plan["warm"]:]
    wall = host_stats(native, plan["bootstrap"])
    combined = {str(s): {stage: {key: median(k[str(s)][stage][key] for k in guest.values())
                                 for key in METRICS} for stage in STAGES} for s in SIZES[1:]}
    passed = (max(k["256"]["total"]["kernel"] for k in guest.values()) < 0 and
              wall["256"]["total"]["high"] < 0)
    return dict(protocol=h(PLAN.read_bytes()), raw={v: h(path.read_bytes()) for v, path in paths.items()},
                environments=dict(guests=env, native=host["environment"]),
                checks=dict(boots=len(VERSIONS), intervals=38*len(VERSIONS), controls=2*len(VERSIONS),
                            guest_exports=6*3*256*len(VERSIONS), host_exports=42*3*256,
                            retained_host_exports=36*3*256, distinct=256),
                host_median=absolute(native, ("ns",)), host_percent=wall,
                guest_median=counts, guest_percent=guest, across_releases_percent=combined,
                primary_passed=passed)


def main(folder=OUT, output=RESULTS, create=False):
    doc = compute(folder)
    store(output, doc, create)
    print("Batch checked export", doc["checks"], "passed", doc["primary_passed"])
    for size in ("16", "256"):
        print(size, "total", doc["across_releases_percent"][size]["total"], doc["host_percent"][size]["total"])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=OUT)
    cli.add_argument("--output", type=Path, default=RESULTS)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
