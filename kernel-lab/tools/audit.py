# SPDX-License-Identifier: GPL-2.0-only
"""Audit after reviewing no audit labels. This script does not update either model."""

from hashlib import sha256
import argparse
import json
from pathlib import Path
import numpy as np
from fields import ROOT, all_logs, BASE, check_controls, SHAPES, DIRECTIONS
from pool import make, POOL, TOTAL
from learn import read, columns, model, BUDGET, SEED
from train import write_csv
from measure import measurement

ALL = BASE + ("control_o2", "confirm_o2", "adaptive", "adaptive_o2")


def check_guests(folder):
    logs = all_logs(ALL)
    check_controls(logs)
    for a, b in (
        ("original", "control_o2"),
        ("monotone", "confirm_o2"),
        ("adaptive", "adaptive_o2"),
    ):
        if logs[a] != logs[b]:
            raise ValueError(f"compiler check failed for {a}")
    rows = []
    for h, n in sorted(logs["original"]):
        for m, mode in enumerate(DIRECTIONS):
            rows.append(
                dict(
                    shape=h,
                    pattern=SHAPES[h],
                    n=n,
                    mode=mode,
                    **{name: logs[name][h, n][m] for name in ALL},
                    custom_swaps=logs["original"][h, n][3] if m == 2 else "",
                )
            )
    write_csv(folder / "guests.csv", rows)
    return {
        "builds": len(logs),
        "rows_per_build": len(rows) // 3,
        "arrays_per_build": len(rows),
        "control_cases_per_build": sum(r["n"] < 32 or r["mode"] == "custom" for r in rows),
    }


def audit(dest):
    folder = dest / "results"
    lock = json.loads((folder / "freeze.json").read_text())
    for file, digest in lock.items():
        if sha256((dest / file).read_bytes()).hexdigest() != digest:
            raise ValueError("changed " + file)
    guests = check_guests(folder)
    rows = read(folder / "fields.csv")
    frozen = read(folder / "frozen.csv")
    query = read(folder / "queries.csv")
    known = {int(q["id"]): int(q["adaptive"]) for q in query}
    if len(known) != BUDGET or max(known) >= POOL:
        raise ValueError("leaked query")
    measured = np.zeros(TOTAL, dtype=int)
    baseline = np.array([int(r["original"]) for r in rows])
    with measurement() as execute:
        for i, r in enumerate(rows):
            if i in known:
                measured[i] = known[i]
            else:
                kind, arr = make(int(r["seed"]))
                if kind != r["family"] or len(arr) != int(r["n"]):
                    raise ValueError("field mismatch")
                measured[i] = execute(1, arr)
    x = columns(rows)
    y = measured / baseline
    pred = np.array([float(r["ratio"]) for r in frozen])
    spread = np.array([float(r["spread"]) for r in frozen])
    err = abs(pred - y)
    report = []
    for i, r in enumerate(rows):
        f = frozen[i]
        report.append(
            dict(
                id=i,
                seed=r["seed"],
                family=r["family"],
                n=r["n"],
                status=f["status"],
                original=int(baseline[i]),
                adaptive=int(measured[i]),
                ratio=float(y[i]),
                forecast=float(pred[i]),
                error_pp=float(100 * err[i]),
                spread=float(spread[i]),
                largest_donor=f["largest_donor"],
                weight=f["weight"],
            )
        )
    write_csv(folder / "audit.csv", report)
    audit_ids = np.arange(POOL, TOTAL)
    design = np.arange(POOL)

    def score(idx):
        w = idx[np.argmax(y[idx])]
        e = idx[np.argmax(err[idx])]
        under = idx[spread[idx] <= 0.025]
        return dict(
            total=len(idx),
            better=int((y[idx] < 1).sum()),
            worse=int((y[idx] > 1).sum()),
            mean_ratio=float(y[idx].mean()),
            total_ratio=float(measured[idx].sum() / baseline[idx].sum()),
            mae_pp=float(err[idx].mean() * 100),
            median_error_pp=float(np.median(err[idx]) * 100),
            p95_error_pp=float(np.percentile(err[idx], 95) * 100),
            low_spread=len(under),
            low_spread_bad=int((err[under] > 0.1).sum()),
            max_ratio=float(y[w]),
            worst_id=int(w),
            largest_error_pp=float(err[e] * 100),
            miss_id=int(e),
        )

    summary = score(audit_ids)
    summary["families"] = {
        name: score(np.array([i for i in audit_ids if rows[i]["family"] == name]))
        for name in sorted({r["family"] for r in rows})
    }
    summary.update(
        guests=guests,
        queries=len(known),
        design=POOL,
        no_change_mae_pp=float(abs(y[audit_ids] - 1).mean() * 100),
        previous_mae_pp=float(abs(y[audit_ids] - x[audit_ids, -2]).mean() * 100),
    )
    trials = []
    for j in range(20):
        sample = np.random.default_rng(SEED + 100 + j).choice(design, BUDGET, replace=False)
        random_pred = model(x[sample], y[sample]).predict(x[audit_ids])
        trials.append(float(abs(y[audit_ids] - random_pred).mean() * 100))
    summary.update(
        random_trials_pp=trials,
        random_median_pp=float(np.median(trials)),
        random_better=sum(v < summary["mae_pp"] for v in trials),
    )
    for key in ("worst_id", "miss_id"):
        summary[key[:-3] + "_row"] = report[summary[key]]
    very_sure = audit_ids[spread[audit_ids] <= 0.025]
    if len(very_sure):
        summary["quiet_miss"] = report[very_sure[np.argmax(err[very_sure])]]
    (folder / "audit.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k not in ("families", "random_trials_pp")},
            indent=2,
        )
    )
    print("Per-family mean comparison ratios")
    for name, r in summary["families"].items():
        print(name, round(r["mean_ratio"], 4))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT)
    audit(parser.parse_args().out)
