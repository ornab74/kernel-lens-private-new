"""Reproduce the synthetic study. No network, credentials or incident data."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import platform
from time import perf_counter

import numpy as np
import scipy
import sklearn
from threadpoolctl import threadpool_limits

from fixture import (CAL, CONTEXTS, EMISSIONS, N, ROUNDS, SLOTS, TRAIN, UNKNOWN,
                     fit_models, make_queue, predict, replay)

PRIMARY = ("fifo", "flat", "linear", "independent", "unplanned", "trees", "true_rate")
SECONDARY = ("fifo", "flat", "trees")
REGIMES = ("standard", "shared", "uninformative", "reversal")
SEED = 34_000


def save_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def save_rows(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def reliability(prob, y):
    """All candidate opportunities, including jobs the policy never issued."""
    p = np.clip(prob, 1e-8, 1 - 1e-8)
    actually = np.asarray(y, dtype=float)
    bins = []
    for j in range(10):
        k = (p >= .1*j) & (p < .1*(j+1))
        if k.any():
            bins.append({"lower": j / 10, "count": int(k.sum()),
                         "predicted": float(p[k].mean()), "observed": float(actually[k].mean())})
    return {"brier": float(np.mean((p-actually)**2)),
            "log_loss": float(-np.mean(actually*np.log(p)+(1-actually)*np.log1p(-p))),
            "ece10": sum(v["count"]*abs(v["predicted"]-v["observed"]) for v in bins)/len(p),
            "opportunities": len(p), "observed": float(actually.mean()), "bins": bins}


def endpoints(x, resample):
    mean = np.mean(x, axis=0)
    b = x[resample].mean(axis=1)
    lo, hi = np.quantile(b, [.025, .975], axis=0)
    return {"mean": mean.tolist(), "low": lo.tolist(), "high": hi.tolist()}


def make_summary(rows, runs):
    # Resample whole paired queues, never individual cases on a shared record.
    resample = np.random.default_rng(955).integers(runs, size=(4_000, runs))
    groups = {}
    for r in rows:
        key = (r["scenario"], r["policy"])
        groups.setdefault(key, []).append(r)
    result = {}
    for (s, policy), data in groups.items():
        assert len(data) == runs
        assert all(r["seed"] == SEED + i for i, r in enumerate(data))
        h = np.array([[r[f"t{j+1}"] for j in range(ROUNDS)] for r in data])
        assert (np.diff(h, axis=1) >= 0).all()
        assert (h[:, -1] <= N * (1-UNKNOWN)).all()
        # Every policy has the same capacity. In the smallest graph there
        # may be no eligible work left before the final round.
        assert all(0 <= r["elective_jobs"] <= ROUNDS*SLOTS for r in data)
        if s == "standard":
            assert all(r["elective_jobs"] == ROUNDS*SLOTS for r in data)
        item = {"by_minute": endpoints(h, resample)}
        for k in ("routed", "waiting", "repair_owner", "reconcile_record",
                  "waiting_case_minutes", "elective_jobs"):
            item[k] = endpoints(np.array([r[k] for r in data]), resample)
        for baseline in ("fifo", "flat", "linear", "independent", "unplanned", "no_stream"):
            ref = groups.get((s, baseline))
            if ref and baseline != policy:
                differences = np.array([r["routed"]-b["routed"] for r, b in zip(data, ref)])
                item["vs_"+baseline] = endpoints(differences, resample)
        result.setdefault(s, {})[policy] = item
    return result


def row(scenario, seed, policy, report):
    return {"scenario": scenario, "seed": seed, "policy": policy,
            **{k: v for k, v in report.items() if k != "by_minute"},
            **{f"t{i+1}": v for i, v in enumerate(report["by_minute"])}}


def main(out, runs=64):
    out.mkdir(parents=True, exist_ok=False)
    models = fit_models()
    rows, records, actual, edges = [], [], {s: [] for s in REGIMES}, []
    for index in range(runs):
        seed = SEED + index
        q = make_queue(seed)
        estimates = predict(models, q.x)
        edges.append(q.graph.by_case.nnz)
        records.append(estimates)
        for s in REGIMES:
            labels = q.results(s)
            actual[s].append(labels)
            for method in PRIMARY if s == "standard" else SECONDARY:
                if index == 0 and method == "trees" and s == "standard":
                    rep, trace = replay(q, method, estimates, labels, trace=True)
                    save_json(out/"example.json", {
                        "seed": seed, "result": rep, "rounds": trace,
                        "first_elective_probabilities": [
                            float(estimates["trees"][j]) for j in trace[0]["selected"]]})
                else:
                    rep = replay(q, method, estimates, labels)
                rows.append(row(s, seed, method, rep))
        no_stream = replay(q, "trees", estimates, q.results(), stream=False)
        rows.append(row("standard", seed, "no_stream", no_stream))
        # Keep the case count, worker capacity and percentage unlinked fixed.
        # When the number of contexts changes, the graph and jobs are redrawn.
        for contexts in (125, 2_000, N):
            q2 = make_queue(seed, contexts=contexts, private=contexts == N)
            p2, labels = predict(models, q2.x), q2.results()
            for method in SECONDARY:
                rep = replay(q2, method, p2, labels)
                rows.append(row(f"contexts_{contexts}", seed, method, rep))
        if (index+1) % 8 == 0:
            print(f"{index+1}/{runs} paired queues complete", flush=True)
    save_rows(out/"replays.csv", rows)
    summary = make_summary(rows, runs)
    calibration = {}
    for s, ys in actual.items():
        calibration[s] = {name: reliability(np.concatenate([r[name] for r in records]),
                                            np.concatenate(ys))
                          for name in ("flat", "linear", "trees")}
    save_json(out/"summary.json", summary)
    save_json(out/"calibration.json", calibration)
    env = {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
           "sklearn": sklearn.__version__, "threads": 1, "first_seed": SEED, "queues": runs,
           "n": N, "contexts": CONTEXTS, "elective_requests": 3*CONTEXTS, "unknown": UNKNOWN,
           "rounds": ROUNDS, "slots": SLOTS, "passive_per_round": EMISSIONS,
           "fit_rows": TRAIN, "calibration_rows": CAL, "mean_edges": float(np.mean(edges))}
    save_json(out/"parameters.json", env)
    print("Mean decisions routed by round", ROUNDS)
    for s, policies in summary.items():
        print(s, {k:round(v["routed"]["mean"], 2) for k, v in policies.items()})


def throughput(out):
    """Local processing time only. Repeat timing separately from the study."""
    models = fit_models()
    records = []
    for size, repeats in [(10_000, 51), (100_000, 21), (1_000_000, 9)]:
        a = perf_counter()
        q = make_queue(9_995, n=size, contexts=size//20)
        graph_ms = (perf_counter()-a)*1000
        available = np.arange(q.graph.m) < q.elective
        need = np.ones(size)
        timing = []
        for i in range(repeats+1):
            # All candidate scores refreshed. Plan one 16-request round.
            a = perf_counter()
            # Only the tree model is needed, never the oracle.
            model, calibrator = models["trees"]
            raw = model.decision_function(q.x)
            p = calibrator.predict_proba(raw[:, None])[:, 1]
            b = perf_counter()
            chosen, _ = q.graph.batch(need, p, available, SLOTS, q.due[0])
            end = perf_counter()
            assert len(chosen) == SLOTS
            if i:
                timing.append([1000*(b-a), 1000*(end-b), 1000*(end-a)])
        records.append({"cases":size, "requests":q.graph.m, "edges":q.graph.by_case.nnz,
                        "fixture_ms_one_run":graph_ms, "warm_repeats":repeats,
                        "columns_ms":["score", "plan", "total"], "threads":1,
                        "median_ms":np.median(timing, axis=0).tolist(),
                        "all_ms":timing})
        print(records[-1]["cases"], records[-1]["median_ms"], flush=True)
    save_json(out, records)


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("output", type=Path, help="New results directory")
    arg.add_argument("--runs", type=int, default=64)
    arg.add_argument("--timing", action="store_true", help="Also benchmark local CPU computation")
    args = arg.parse_args()
    if args.runs < 1:
        arg.error("Use a positive repeat count")
    with threadpool_limits(limits=1):
        main(args.output, args.runs)
        if args.timing:
            throughput(args.output/"timing.json")
