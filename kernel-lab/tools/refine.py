# SPDX-License-Identifier: GPL-2.0-only
"""Second learning round. Old labels stay fixed. Validate on distinct new rank patterns."""

import argparse
import json
from pathlib import Path
from hashlib import sha256
import numpy as np
from scipy.sparse import save_npz, csr_matrix
from sklearn.ensemble import RandomForestRegressor
from learn import read, transfer, model, columns, SEED
from pool import make, describe, NAMES
from train import write_csv, export
from fields import ROOT
from measure import measurement

N_FRESH = 8285
NORMAL = 7000
CHALLENGE = (
    "covered ends",
    "reversed plateau",
    "tie block",
    "mixed streaks",
    "two distant keys",
)
EXTENDED = (
    *NAMES,
    "minor_bounded",
    "lag2_bounded",
    "lag3_bounded",
    "lag2_fraction",
    "lag3_fraction",
    "max_relative_step",
    "max_relative_lag2_step",
)


def challenge(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(32, 4097))
    kind = int(rng.integers(len(CHALLENGE)))
    v = np.arange(n, dtype=np.uint32)
    if kind == 0:
        v[0], v[-1] = n + 5, 0
    if kind == 1:
        v = (n - v) // int(rng.integers(4, 50))
        j = int(rng.integers(1, n - 2))
        v[j] = 0
    if kind == 2:
        v //= int(rng.integers(2, 25))
        i, j = sorted(rng.choice(n, 2, replace=False))
        v[i : j + 1] = np.roll(v[i : j + 1], int(rng.integers(1, j - i + 1)))
    if kind == 3:
        v = np.cumsum(rng.choice([-1, 0, 1], size=n, p=[0.08, 0.45, 0.47]))
        v = (v - v.min()).astype(np.uint32)
    if kind == 4:
        i, j = sorted(rng.choice(n, 2, replace=False))
        v[i], v[j] = v[j], v[i]
    return CHALLENGE[kind], np.ascontiguousarray(v)


def fresh(existing):
    seed = 81920000
    seen = set(existing)
    for i in range(N_FRESH):
        while True:
            kind, x = (make if i < NORMAL else challenge)(seed)
            seed += 1
            ranks = np.unique(x, return_inverse=True)[1].astype("<u2")
            digest = sha256(ranks.tobytes()).hexdigest()
            if digest not in seen:
                break
        seen.add(digest)
        yield seed - 1, kind, x, ranks, digest


def additional(x):
    z = x.astype(np.int64)
    d = np.diff(z)
    if (d < 0).sum() > (d > 0).sum():
        z = -z
    cnt = [int((z[:-lag] > z[lag:]).sum()) for lag in (1, 2, 3)]
    n = len(z)
    rng = max(int(z.max() - z.min()), 1)
    return [
        *(min(k, 3) for k in cnt),
        cnt[1] / n,
        cnt[2] / n,
        float(np.max(abs(d))) / rng,
        float(np.max(abs(z[2:] - z[:-2]))) / rng,
    ]


def fit(x, y):
    return RandomForestRegressor(
        n_estimators=64,
        max_depth=12,
        bootstrap=False,
        max_features=0.75,
        min_samples_leaf=2,
        n_jobs=1,
        random_state=SEED,
    ).fit(x, y)


def scores(y, p):
    error = abs(y - p) * 100
    return dict(
        mae_pp=float(error.mean()),
        median_pp=float(np.median(error)),
        p95_pp=float(np.percentile(error, 95)),
        max_pp=float(error.max()),
        better=int((y < 1).sum()),
        worse=int((y > 1).sum()),
        total=len(y),
        mean_ratio=float(y.mean()),
    )


def run(dest):
    folder = dest / "results"
    ref = read(folder / "fields.csv")
    q = read(folder / "queries.csv")
    ids = [int(r["id"]) for r in q]
    x = columns(ref)[ids]
    train = np.column_stack([x, [additional(make(int(r["seed"]))[1]) for r in q]])
    y = np.array([float(r["ratio"]) for r in q])
    current = fit(train, y)
    previous = model(x, y)
    trained = dict(
        features=EXTENDED,
        target="adaptive_calls / original_calls",
        columns=ids,
        labels=y.tolist(),
        trees=[export(t.tree_) for t in current.estimators_],
        importance=dict(zip(EXTENDED, current.feature_importances_.tolist())),
    )
    (dest / "models/refined.json").write_text(json.dumps(trained, separators=(",", ":")) + "\n")
    old = json.loads((ROOT / "models/trees.json").read_text())["models"]
    generated = []
    vectors = []
    with measurement() as execute:
        for i, (seed, kind, v, rank, digest) in enumerate(
            fresh(r["rank_signature"] for r in ref)
        ):
            c = execute(0, v)
            vectors.append([*describe(v, rank, c, old), *additional(v)])
            generated.append(
                dict(
                    id=i,
                    seed=seed,
                    family=kind,
                    cohort="fresh" if i < NORMAL else "challenge",
                    n=len(v),
                    rank_signature=digest,
                    original=c,
                )
            )
    test = np.asarray(vectors, dtype=np.float32)
    p = current.predict(test)
    initial = previous.predict(test[:, : len(NAMES)])
    disp = np.std([t.predict(test) for t in current.estimators_], axis=0)
    a = transfer(current, np.vstack([train, test]), list(range(len(train))))[len(train) :]
    if not np.allclose(a @ y, p, atol=1e-12, rtol=0):
        raise ValueError("transfer mismatch")
    save_npz(dest / "models/A_refined.npz", csr_matrix(a))
    for i, r in enumerate(generated):
        r.update(
            first=float(initial[i]),
            refined=float(p[i]),
            spread=float(disp[i]),
            largest_donor=ids[int(np.argmax(a[i]))],
            weight=float(a[i].max()),
        )
    write_csv(folder / "fresh_frozen.csv", generated)
    lock = {
        key: sha256((dest / key).read_bytes()).hexdigest()
        for key in ("models/refined.json", "results/fresh_frozen.csv", "results/queries.csv")
    }
    (folder / "fresh_lock.json").write_text(json.dumps(lock, indent=2) + "\n")
    print(
        "Second forecast sealed before execution", lock["results/fresh_frozen.csv"], flush=True
    )
    with measurement() as execute:
        for i, r in enumerate(generated):
            _, v = (make if i < NORMAL else challenge)(r["seed"])
            r["adaptive"] = execute(1, v)
            r["ratio"] = r["adaptive"] / r["original"]
            r["error_pp"] = 100 * abs(r["ratio"] - r["refined"])
    write_csv(folder / "fresh.csv", generated)
    actual = np.array([r["ratio"] for r in generated])
    result = {}
    for key, ix in [
        ("overall", slice(None)),
        ("fresh", slice(0, NORMAL)),
        ("challenge", slice(NORMAL, None)),
    ]:
        result[key] = dict(
            first=scores(actual[ix], initial[ix]), refined=scores(actual[ix], p[ix])
        )
    result["largest_miss"] = generated[int(np.argmax(abs(p - actual)))]
    result["worst"] = generated[int(np.argmax(actual))]
    result["low_spread"] = int((disp <= 0.025).sum())
    result["low_spread_bad"] = int(((disp <= 0.025) & (abs(p - actual) > 0.10)).sum())
    result["families"] = {}
    for k in sorted({r["family"] for r in generated}):
        idx = [i for i, r in enumerate(generated) if r["family"] == k]
        result["families"][k] = scores(actual[idx], p[idx])
    (folder / "fresh.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "families"}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT)
    run(parser.parse_args().out)
