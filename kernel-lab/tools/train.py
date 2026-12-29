# SPDX-License-Identifier: GPL-2.0-only
"""Fit a response surface and choose one configuration without test labels."""

import argparse
import csv
import json
from pathlib import Path
import numpy as np
from sklearn.tree import DecisionTreeRegressor, export_text
from fields import (
    ROOT,
    BASE,
    HOLDOUT,
    SHAPES,
    DIRECTIONS,
    FEATURES,
    CANDIDATES,
    keys,
    features,
    evaluate,
    all_logs,
    check_controls,
)


def export(tree, i=0):
    if tree.children_left[i] < 0:
        return float(tree.value[i, 0, 0])
    return [
        int(tree.feature[i]),
        float(tree.threshold[i]),
        export(tree, tree.children_left[i]),
        export(tree, tree.children_right[i]),
    ]


def learner():
    return DecisionTreeRegressor(max_depth=8, min_samples_leaf=3, random_state=134)


def write_csv(path, rows):
    with path.open("w", newline="") as dest:
        out = csv.DictWriter(dest, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def fit(root=ROOT):
    logs = all_logs()
    check_controls(logs)
    for folder in ("models", "results"):
        (root / folder).mkdir(exist_ok=True, parents=True)
    observations = []
    for (h, n), ref in sorted(logs["original"].items()):
        vals = keys(h, n)
        for mode in range(3):
            split = "control" if mode == 2 or n < 32 else "test" if h in HOLDOUT else "train"
            r = dict(
                shape=h,
                pattern=SHAPES[h],
                n=n,
                mode=DIRECTIONS[mode],
                split=split,
                **{name: logs[name][h, n][mode] for name in BASE},
                custom_swaps=ref[3] if mode == 2 else "",
            )
            if split != "control":
                r.update(zip(FEATURES, features(vals, mode, ref[mode])))
            else:
                r.update({f: "" for f in FEATURES})
            observations.append(r)
    write_csv(root / "results/comparisons.csv", observations)
    labeled = [r for r in observations if r["split"] != "control"]
    x = np.array([[r[f] for f in FEATURES] for r in labeled])
    group = np.array([r["shape"] for r in labeled])
    test = np.isin(group, HOLDOUT)
    train = ~test
    summary = {
        "shapes": SHAPES,
        "held_out": HOLDOUT,
        "train": int(train.sum()),
        "test": int(test.sum()),
        "controls": len(observations) - len(labeled),
        "variants": {},
    }
    models = {"features": FEATURES, "target": "new_calls / original_calls", "models": {}}
    # Synthetic workload prior. A future deployment would need its own trace frequencies.
    # Penalize maximum extra training work. The unmodified path scores exactly 1.
    scores = {"original": 1.0}
    for name in CANDIDATES:
        y = np.array([r[name] / r["original"] for r in labeled])
        pred = np.full(len(x), np.nan)
        for g in np.unique(group[train]):
            subset = train & (group != g)
            val = group == g
            pred[val] = learner().fit(x[subset], y[subset]).predict(x[val])
        model = learner().fit(x[train], y[train])
        scores[name] = float(pred[train].mean() + 0.15 * max(0.0, float(y[train].max()) - 1.0))
        models["models"][name] = export(model.tree_)
        (root / "models" / (name + ".txt")).write_text(
            export_text(model, feature_names=list(FEATURES), decimals=6)
        )
        summary["variants"][name] = dict(
            cv_mae=float(abs(pred[train] - y[train]).mean()),
            cv_ratio=float(pred[train].mean()),
            max_train_ratio=float(y[train].max()),
            score=scores[name],
            leaves=int(model.get_n_leaves()),
            importance=dict(zip(FEATURES, model.feature_importances_.tolist())),
        )
        for i in np.where(train)[0]:
            labeled[i][name + "_forecast"] = float(pred[i])
    winner = min(scores, key=scores.get)
    summary["selected"] = winner
    (root / "models/selection.json").write_text(
        json.dumps({"scores": scores, "selected": winner}, indent=2) + "\n"
    )
    (root / "models/trees.json").write_text(json.dumps(models, separators=(",", ":")) + "\n")
    # Only after the choice is frozen, score held-out templates. Predictions on
    # training rows are out-of-fold. Held-out predictions use all training rows.
    for name in CANDIDATES:
        tree = models["models"][name]
        y = np.array([r[name] / r["original"] for r in labeled])
        idx = np.where(test)[0]
        p = np.array([evaluate(tree, x[i]) for i in idx])
        for i, v in zip(idx, p):
            labeled[i][name + "_forecast"] = v
        err = abs(p - y[test])
        worst = labeled[idx[np.argmax(y[test])]]
        error_row = labeled[idx[np.argmax(err)]]

        def describe(r):
            return {f: r[f] for f in ("pattern", "mode", "n", "original", name)}

        summary["variants"][name].update(
            test_mae=float(err.mean()),
            test_median_error=float(np.median(err)),
            test_naive_mae=float(abs(y[test] - y[train].mean()).mean()),
            test_nochange_mae=float(abs(y[test] - 1).mean()),
            test_rmse=float(np.sqrt((err**2).mean())),
            test_max_error=float(err.max()),
            largest_miss=describe(error_row),
            max_test_ratio=float(y[test].max()),
            worst=describe(worst),
            mean_test_ratio=float(y[test].mean()),
            total_test_ratio=sum(labeled[i][name] for i in idx)
            / sum(labeled[i]["original"] for i in idx),
            test_better=int((y[test] < 1).sum()),
            test_worse=int((y[test] > 1).sum()),
        )
    write_csv(root / "results/predictions.csv", labeled)
    (root / "results/summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("Selected", winner, "by template-blocked CV plus 0.15 × worst training overhead")
    for name, z in summary["variants"].items():
        print(
            name,
            "score %.5f   test MAE %.3f pp   test ratio %.4f   worst %.4f"
            % (z["score"], z["test_mae"] * 100, z["mean_test_ratio"], z["max_test_ratio"]),
        )
    return winner


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT)
    fit(parser.parse_args().out)
