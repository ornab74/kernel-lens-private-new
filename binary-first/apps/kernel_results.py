"""Recheck guest intervals and compute the prespecified kernel and host comparisons."""
from argparse import ArgumentParser
from statistics import median
from pathlib import Path

import numpy as np

from evidence import load
from guest_images import VERSIONS
from kernel_prep import APPS, HOST, KERNEL, N, RATES, REAL, RUNS, WARM, drops
from kernel_run import RESULTS, check, coordinates, digest, load_plan, path
from language import require
from support import h, store


METRICS = ("kernel", "user", "total")
CONTRASTS = {"single_filter": (0, 1), "batch_filter": (2, 3),
             "batching": (0, 2), "both": (0, 3)}


def compare(items):
    return [100*(b/a-1) for a, b in items]


def inspect(folder, host=True):
    plan = load_plan()
    expected = coordinates()+([("host", 0)] if host else [])
    names = {path(folder, v, r).name for v, r in expected}
    actual = {f.name for f in folder.glob("*.json.gz") if host or not f.name.startswith("host-")}
    require(names == actual, "incomplete or excess measurements")
    recordings, environments, ids = {}, {}, {}
    for v, run in expected:
        item = path(folder, v, run)
        doc = load(item)
        values = check(doc, plan, v, run)
        kind = "host" if v == "host" else "guest"
        env = doc["environment"]
        require(environments.setdefault(kind, env) == env, "tool identity change")
        if v == "host":
            require(len(env["cpu"]) == 1, "CPU pinning")
        else:
            require({"counter.so", "init", "guest.cpio", "qemu-system-x86_64", "qboot.rom"}
                    == set(env["tools"]), "guest tools")
        recordings.setdefault(v, {}).update(values)
        ids[item.name] = h(item.read_bytes())
    for v in VERSIONS:
        require(len(recordings[v]) == RUNS*40, "missing guest interval")
    if host:
        require(len(recordings["host"]) == (WARM+HOST)*4*len(RATES), "missing host interval")
    return recordings, environments, ids


def guest_pair(data, name, mix, baseline, test):
    report = {}
    for j, metric in enumerate(METRICS):
        by = {}
        for v in VERSIONS:
            pairs = [(data[v][r, name, mix, baseline][j], data[v][r, name, mix, test][j])
                     for r in range(RUNS)]
            deltas = compare(pairs)
            by[v] = dict(change=median(deltas), minimum=min(deltas), maximum=max(deltas),
                         baseline=median(a for a, _ in pairs), candidate=median(b for _, b in pairs))
        changes = [z["change"] for z in by.values()]
        report[metric] = dict(versions=by, change=median(changes),
                              low=min(changes), high=max(changes))
    return report


def host_pair(data, mix, baseline, test, sample):
    pairs = [(data[r, "gate", mix, baseline][0], data[r, "gate", mix, test][0])
             for r in range(WARM, WARM+HOST)]
    deltas = compare(pairs)
    draws = np.median(np.array(deltas)[sample], axis=1)
    lo, hi = np.percentile(draws, (2.5, 97.5))
    return dict(baseline=median(a for a, _ in pairs), candidate=median(b for _, b in pairs),
                change=median(deltas), low=float(lo), high=float(hi),
                faster=sum(d < 0 for d in deltas))


def evaluate(folder, host=True):
    data, environments, ids = inspect(folder, host)
    apps = {k: guest_pair(data, k, -1, 0, 1) for k in APPS}
    reports = {k: {v: {z: median(data[v][r, k, -1, 1][j] for r in range(RUNS))
                        for j, z in enumerate(METRICS)} for v in VERSIONS} for k in REAL}
    seed = 732197
    rnd = np.random.default_rng(seed)
    starts = rnd.integers(0, HOST, size=(20_000, HOST//4, 1))
    sample = ((starts+np.arange(4)) % HOST).reshape(-1, HOST)
    gates = {}
    for i, rate in enumerate(RATES):
        effects = {}
        for name, (a, b) in CONTRASTS.items():
            effect = guest_pair(data, "gate", i, a, b)
            if host:
                effect["host_ns"] = host_pair(data["host"], i, a, b, sample)
            effects[name] = effect
        gates[str(rate)] = dict(dropped=drops(i), comparisons=effects)
    boots = RUNS*len(VERSIONS)
    groups = boots+(WARM+HOST if host else 0)
    checks = dict(boots=boots, versions=len(VERSIONS), controls=2*boots, guest_intervals=40*boots,
                  unprivileged_apps=10*boots, admitted_policy_checks=2*(boots+int(host)),
                  denied_policy_checks=6*(boots+int(host)),
                  host_timed_pairs=HOST*len(RATES) if host else 0,
                  guest_packets=boots*len(RATES)*4*N,
                  host_packets_with_warmup=(groups-boots)*len(RATES)*4*N,
                  prevented_deliveries_in_filtered_arms=groups*2*sum(drops(i) for i in range(len(RATES))))
    return dict(schedule=digest(), checks=checks, conditions=environments, observations=ids,
                workers=apps, telemetry=gates, reports=reports, bootstrap_seed=seed)


def main(create=False, guest_only=False, folder=RESULTS, output=KERNEL/"results.json"):
    result = evaluate(folder, not guest_only)
    if not guest_only:
        store(output, result, create)
    print(result["checks"])
    print("64 KiB vs 4 KiB, paired change in instructions")
    for k, d in result["workers"].items():
        print(k, " ".join(f'{m} {d[m]["change"]:+.3f}%' for m in METRICS))
    for label in CONTRASTS:
        print(label, "rate, kernel, total, host time (negative is faster)")
        for name, item in result["telemetry"].items():
            v = item["comparisons"][label]
            print(name, *(f'{v[z]["change"]:+.2f}%' for z in ["kernel", "total", "host_ns"] if z in v))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--guest-only", action="store_true")
    cli.add_argument("--folder", type=Path, default=RESULTS)
    cli.add_argument("--output", type=Path, default=KERNEL/"results.json")
    main(**vars(cli.parse_args()))
