# SPDX-License-Identifier: GPL-2.0-only
"""Generate the design pool and locked audit cases using ONLY baseline labels."""

import argparse
from pathlib import Path
import json
from fields import ROOT
from pool import POOL, NAMES, describe, pool
from measure import measurement
from train import write_csv


def collect(dest):
    trees = json.loads((ROOT / "models/trees.json").read_text())["models"]
    rows = []
    with measurement() as execute:
        for i, (seed, kind, x, rank, digest) in enumerate(pool()):
            count = execute(0, x)
            vec = describe(x, rank, count, trees)
            row = dict(
                id=i,
                seed=seed,
                design_or_audit="design" if i < POOL else "audit",
                family=kind,
                n=len(x),
                rank_signature=digest,
                original=count,
                **dict(zip(NAMES, vec)),
            )
            rows.append(row)
    dest.mkdir(parents=True, exist_ok=True)
    write_csv(dest / "fields.csv", rows)
    print(
        "Verified baseline and generated fields for", len(rows), "unique patterns", flush=True
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=ROOT / "results")
    collect(p.parse_args().out)
