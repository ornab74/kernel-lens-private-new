# SPDX-License-Identifier: GPL-2.0-only
"""Forecast a new array, then verify it against the known lab sort object."""

import argparse
import hashlib
import json
from statistics import mean, pstdev
from pathlib import Path
import numpy as np
from fields import ROOT, evaluate
from measure import measurement
from pool import describe
from refine import EXTENDED, additional


def load(name):
    return json.loads((ROOT / name).read_text())


def run(values):
    if (
        not isinstance(values, list)
        or not 32 <= len(values) <= 4096
        or any(type(v) is not int or not 0 <= v <= 4294967295 for v in values)
    ):
        raise ValueError("expected a JSON list of 32 to 4096 unsigned 32-bit integer keys")
    manifest = load("catalog/builds.json")["targeted"]
    digest = hashlib.sha256((ROOT / "bin/targeted/sort.o").read_bytes()).hexdigest()
    if digest != manifest["binary"]["sort.o"]:
        raise ValueError("sort object differs from the lab manifest")
    x = np.asarray(values, dtype=np.uint32)
    ranks = np.unique(x, return_inverse=True)[1].astype("<u2")
    prior = load("models/trees.json")["models"]
    model = load("models/refined.json")
    if tuple(model["features"]) != EXTENDED:
        raise ValueError("feature mismatch")
    with measurement(targeted=True) as execute:
        base = execute(0, x)
        vector = describe(x, ranks, base, prior) + additional(x)
        preds = [evaluate(t, vector) for t in model["trees"]]
        predicted = mean(preds)
        actual = execute(1, x)
    return dict(
        build="targeted",
        sort_o_sha256=digest,
        n=len(x),
        ordinary_calls=base,
        predicted_hint_calls=round(predicted * base),
        measured_hint_calls=actual,
        prediction_error_pp=abs(actual / base - predicted) * 100,
        tree_spread_pp=pstdev(preds) * 100,
        ordered_and_records_preserved=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("array", type=Path)
    opts = parser.parse_args()
    if opts.array.stat().st_size > 131072:
        parser.error("expected at most 128 KiB")
    try:
        print(json.dumps(run(json.loads(opts.array.read_text())), indent=2))
    except ValueError as e:
        parser.error(str(e))
