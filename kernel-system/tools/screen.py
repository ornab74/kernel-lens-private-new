#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Select and run physical probes before a held-back full-panel test."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from surface import Surface, trial, compare_runtime, read, save, tag, amount, rfloat, ROOT
from run import boot


def screen(action, runtime, workers, repeats, root=ROOT):
    state = Surface(root)
    unit = trial(root, action, action + "/kunit", "kunit")
    base_k = trial(root, "base", "base/kunit", "kunit")
    if unit["skipped"] != base_k["skipped"] or len(unit["passed"]) != len(base_k["passed"]):
        raise ValueError("different KUnit outcomes")
    out = root / "models" / action
    from memory import freeze
    freeze(action, root)
    early = state.probe(action, runtime)

    def measure(i):
        suffix = f"{action}/m{i+1:02d}"
        dest = root / "logs" / suffix
        if not (dest / "trial.json").exists():
            boot(root / "builds" / action / "bzImage", runtime, dest, "measure")
        data = trial(root, action, suffix)
        compare_runtime(state.baseline[0], data)
        return data

    with ThreadPoolExecutor(workers) as pool:
        measurements = list(pool.map(measure, range(repeats)))
    names = [state.ids[i] for i in state.train]
    raw = np.stack([amount(t, names) for t in measurements], axis=0)
    center = np.median(raw, axis=0)
    baseline = state.base[state.train]
    labels = 100 * (1 - center / baseline)
    model = state.fit([action], state.train, labels, repeats)
    model.update(early_hash=tag(early), measurement_hashes=[tag(t) for t in measurements],
                 kernel_hash=tag(unit))
    save(out / "training.json", model)
    primary = state.actions[action]["primary"]
    improvement = np.median([labels[names.index(n)] for n in primary])
    total = 100 * (1 - center.sum() / baseline.sum())
    result = dict(action=action, primary=primary, primary_median_pp=rfloat(improvement),
                  train_total_pp=rfloat(total), gate=bool(improvement >= 1 or total >= .4),
                  review=[names[i] for i, v in enumerate(labels) if v < -2],
                  train={n:rfloat(v) for n,v in zip(names, labels)},
                  model_hash=tag(model))
    save(out / "screen.json", result)
    print(action, "training total", rfloat(total), "primary median", rfloat(improvement),
          "review", result["review"], flush=True)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("runtime", type=Path)
    ap.add_argument("actions", nargs="+")
    ap.add_argument("-j", "--workers", type=int, default=2)
    ap.add_argument("-r", "--repeats", type=int, default=3)
    args = ap.parse_args()
    for action in args.actions:
        screen(action, args.runtime, args.workers, args.repeats)
