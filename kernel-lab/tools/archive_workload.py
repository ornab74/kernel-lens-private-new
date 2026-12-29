# SPDX-License-Identifier: GPL-2.0-only
"""Independent data check. Use regular file sizes in archive order per parent."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile
from statistics import mean
import numpy as np
from fields import ROOT, evaluate
from index import ARCHIVE_SHA256
from measure import measurement
from pool import describe
from refine import additional, EXTENDED
from train import write_csv


def run(archive, dest):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise ValueError("wrong archive")
    buckets = defaultdict(list)
    with tarfile.open(archive, "r|xz") as tar:
        for entry in tar:
            if entry.isfile():
                buckets[str(PurePosixPath(entry.name).parent)].append(entry.size)
    original = json.loads((ROOT / "models/trees.json").read_text())["models"]
    forest = json.loads((ROOT / "models/refined.json").read_text())
    if forest["features"] != list(EXTENDED):
        raise ValueError("model schema changed")
    rows = []
    with measurement() as execute, measurement(targeted=True) as actual:
        for name, values in sorted(buckets.items()):
            if not 32 <= len(values) <= 4096:
                continue
            v = np.asarray(values, dtype=np.uint32)
            ranks = np.unique(v, return_inverse=True)[1].astype("<u2")
            count = execute(0, v)
            fv = describe(v, ranks, count, original) + additional(v)
            forecast = mean(evaluate(t, fv) for t in forest["trees"])
            adaptive = execute(1, v)
            ordinary, hinted = actual(0, v), actual(1, v)
            if (count, adaptive) != (ordinary, hinted):
                raise ValueError("archive behavior changed")
            rows.append(
                dict(
                    ordinary=ordinary,
                    hinted=hinted,
                    directory=name,
                    keys=len(v),
                    baseline=count,
                    prediction=forecast,
                    adaptive=adaptive,
                    measured=adaptive / count,
                    error_pp=abs(adaptive / count - forecast) * 100,
                )
            )
    dest.mkdir(exist_ok=True, parents=True)
    write_csv(dest / "archive.csv", rows)
    summary = dict(
        eligible=len(rows),
        examined=len(buckets),
        n=sum(r["keys"] for r in rows),
        baseline=sum(r["baseline"] for r in rows),
        adaptive=sum(r["adaptive"] for r in rows),
        better=sum(r["measured"] < 1 for r in rows),
        worse=sum(r["measured"] > 1 for r in rows),
        mean_error_pp=mean(r["error_pp"] for r in rows),
        max_error_pp=max(r["error_pp"] for r in rows),
        mean_ratio=mean(r["measured"] for r in rows),
        worst=max(rows, key=lambda r: r["measured"]),
        best=min(rows, key=lambda r: r["measured"]),
    )
    (dest / "archive.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("archive", type=Path)
    args.add_argument("--out", type=Path, default=ROOT / "results")
    opts = args.parse_args()
    run(opts.archive, opts.out)
