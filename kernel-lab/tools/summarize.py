# SPDX-License-Identifier: GPL-2.0-only
"""Paired estimates of a warm, same-input, userspace object benchmark."""

from collections import defaultdict
import csv
import json
import sys
from statistics import median, quantiles
from pathlib import Path


def summarize(dest):
    runs = defaultdict(dict)
    with (dest / "timings.csv").open() as f:
        for row in csv.DictReader(f):
            key = int(row["n"]), row["pattern"], row["build"]
            trial = int(row["round"])
            if trial in runs[key] or float(row["ns_per_sort"]) <= 0:
                raise ValueError("duplicate or invalid trial")
            runs[key][trial] = float(row["ns_per_sort"])
    results = []
    for (n, name, b), data in sorted(runs.items()):
        if b in ("original", "control_o2"):
            continue
        parent = "control_o2" if b in ("confirm_o2", "adaptive_o2") else "original"
        ref = runs[n, name, parent]
        if len(data) != 21 or data.keys() != ref.keys():
            raise ValueError("unpaired trials")
        gains = [ref[i] / data[i] for i in sorted(data)]
        lo, _, hi = quantiles(gains, n=4, method="inclusive")
        results.append(
            dict(
                n=n,
                pattern=name,
                build=b,
                baseline=parent,
                base_ns=median(ref.values()),
                new_ns=median(data.values()),
                speedup=median(gains),
                q1=lo,
                q3=hi,
                wins=sum(g > 1 for g in gains),
                rounds=len(gains),
            )
        )
    if len(results) not in (3 * 9 * 2, 3 * 9 * 4, 3 * 9 * 6):
        raise ValueError("incomplete benchmark")
    (dest / "timings.json").write_text(json.dumps(results, indent=2) + "\n")
    for z in results:
        if z["n"] == 4096 and z["build"] == (
            "adaptive"
            if len(results) > 108
            else "targeted"
            if len(results) == 54
            else "monotone"
        ):
            print(
                "%-18s %8.0f -> %8.0f ns    %.3fx  [%.3f, %.3f]"
                % tuple(z[k] for k in ("pattern", "base_ns", "new_ns", "speedup", "q1", "q3"))
            )


if __name__ == "__main__":
    summarize(Path(sys.argv[1]))
