# SPDX-License-Identifier: GPL-2.0-only
"""Choose measurements, fit the new response surface and freeze predictions."""

from pathlib import Path
from hashlib import sha256
import csv
import json
import argparse
from collections import defaultdict
import numpy as np
from scipy.sparse import csr_matrix, save_npz
from sklearn.ensemble import ExtraTreesRegressor
from fields import ROOT
from pool import NAMES, POOL, TOTAL, make
from measure import measurement
from train import export, write_csv

BUDGET = 128
BATCH = 16
SEED = 60318


def model(x, y):
    return ExtraTreesRegressor(
        n_estimators=64,
        max_depth=11,
        min_samples_leaf=1,
        max_features=0.82,
        bootstrap=False,
        n_jobs=1,
        random_state=SEED,
    ).fit(x, y)


def columns(rows):
    return np.array([[float(r[k]) for k in NAMES] for r in rows], dtype=np.float32)


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def propose(x, chosen, y):
    """Combine tree disagreement with distance from earlier and same-batch queries."""
    committee = model(x[chosen], np.asarray(y))
    spread = np.std([tree.predict(x) for tree in committee.estimators_], axis=0)
    # Scale by observed ranges. The three earlier learned predictions are prior descriptors.
    z = (x - np.min(x, axis=0)) / np.maximum(np.ptp(x, axis=0), 1e-9)
    novelty = np.full(len(z), np.inf)

    def update(i):
        np.minimum(novelty, np.sqrt(np.mean((z - z[i]) ** 2, axis=1)), out=novelty)

    for i in chosen:
        update(i)
    batch = []
    for _ in range(BATCH):
        score = (0.03 + spread) * (0.01 + novelty)
        score[chosen + [i for i, s in batch]] = -1
        i = int(np.argmax(score))
        batch.append((i, float(score[i])))
        update(i)
    return batch


def transfer(ensemble, x, chosen):
    """A[i,j] is the average within-leaf weight of measured item j for item i."""
    leaves = ensemble.apply(x)
    weights = np.zeros((len(x), len(chosen)))
    for leaf in leaves.T:
        train_leaves = leaf[chosen]
        subsets = defaultdict(list)
        for j, b in enumerate(train_leaves):
            subsets[b].append(j)
        for b, js in subsets.items():
            rows = np.flatnonzero(leaf == b)
            weights[np.ix_(rows, js)] += 1 / (len(js) * len(ensemble.estimators_))
    if not np.allclose(weights.sum(axis=1), 1):
        raise ValueError("non-stochastic transfer")
    return weights


def freeze(dest):
    folder = dest / "results"
    (dest / "models").mkdir(exist_ok=True)
    rows = read(folder / "fields.csv")
    if len(rows) != TOTAL or len({r["rank_signature"] for r in rows}) != TOTAL:
        raise ValueError("invalid pool")
    if any(
        int(r["id"]) != i or r["design_or_audit"] != ("design" if i < POOL else "audit")
        for i, r in enumerate(rows)
    ):
        raise ValueError("changed split")
    x = columns(rows)
    chosen, labels, record = [], [], []
    rng = np.random.default_rng(SEED)
    with measurement() as execute:
        while len(chosen) < BUDGET:
            batch = (
                propose(x[:POOL], chosen, labels)
                if chosen
                else [(int(i), None) for i in rng.choice(POOL, BATCH, replace=False)]
            )
            for i, score in batch:
                if i in chosen or i >= POOL:
                    raise ValueError("invalid query")
                r = rows[i]
                _, values = make(int(r["seed"]))
                calls = execute(1, values)
                chosen.append(i)
                labels.append(calls / int(r["original"]))
                record.append(
                    dict(
                        id=i,
                        batch=(len(chosen) - 1) // BATCH + 1,
                        seed=r["seed"],
                        family=r["family"],
                        n=r["n"],
                        acquisition=score,
                        adaptive=calls,
                        ratio=labels[-1],
                    )
                )
    write_csv(folder / "queries.csv", record)
    final = model(x[chosen], labels)
    pred = final.predict(x)
    spread = np.std([t.predict(x) for t in final.estimators_], axis=0)
    a = transfer(final, x, chosen)
    if not np.allclose(a @ labels, pred, atol=1e-12, rtol=0):
        raise ValueError("weight mismatch")
    save_npz(dest / "models/A.npz", csr_matrix(a))
    fitted = dict(
        features=NAMES,
        target="adaptive_calls / original_calls",
        columns=chosen,
        labels=labels,
        trees=[export(t.tree_) for t in final.estimators_],
        importance=dict(zip(NAMES, final.feature_importances_.tolist())),
    )
    (dest / "models/forest.json").write_text(json.dumps(fitted, separators=(",", ":")) + "\n")
    forecast = []
    for i, r in enumerate(rows):
        order = np.argsort(-a[i], kind="stable")
        forecast.append(
            dict(
                id=i,
                status="queried" if i in chosen else r["design_or_audit"],
                ratio=float(pred[i]),
                spread=float(spread[i]),
                expected_calls=round(pred[i] * int(r["original"])),
                largest_donor=chosen[order[0]],
                weight=float(a[i, order[0]]),
                effective_donors=float(1 / (a[i] @ a[i])),
            )
        )
    write_csv(folder / "frozen.csv", forecast)
    lock = {
        key: sha256((dest / key).read_bytes()).hexdigest()
        for key in (
            "models/forest.json",
            "results/queries.csv",
            "results/frozen.csv",
            "results/fields.csv",
        )
    }
    (folder / "freeze.json").write_text(json.dumps(lock, indent=2) + "\n")
    print(
        "Froze",
        len(pred),
        "predictions after",
        len(chosen),
        "new measurements",
        "with",
        int((a > 0).sum()),
        "nonzero evidence weights",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=ROOT)
    freeze(p.parse_args().out)
