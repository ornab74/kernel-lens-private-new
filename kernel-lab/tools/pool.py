# SPDX-License-Identifier: GPL-2.0-only
"""Synthesize ordinary sorting workloads, deduplicated by complete rank pattern."""

from hashlib import sha256
import numpy as np
from fields import features, FEATURES, evaluate

KINDS = (
    "ordered",
    "reverse groups",
    "single move",
    "single reverse move",
    "one pair",
    "two pairs",
    "shifted block",
    "independent keys",
    "few buckets",
    "peak",
    "two moves",
    "shuffled chunks",
    "few repeats",
    "duplicate move",
    "two runs",
    "random tail",
)
POOL = 1715
TOTAL = 10000
START = 6012312
ADDITIONAL = (
    "minor_steps",
    "major_steps",
    "minor_fraction",
    "first_minor",
    "last_minor",
    "minor_span",
    "distinct_fraction",
    "median_abs_rank_step",
    "max_abs_rank_step",
    "old_ascending",
    "old_monotone",
    "old_guarded",
)


def make(seed):
    rng = np.random.default_rng(seed)
    kind = int(rng.integers(len(KINDS)))
    # The labels are absent from all feature vectors.
    n = int(rng.integers(32, 4097))
    x = np.arange(n, dtype=np.uint32)
    if kind == 1:
        x = x[::-1] // int(rng.integers(1, 18))
    if kind == 3:
        x = x[::-1].copy()
    if kind == 13:
        x //= int(rng.integers(2, 17))
    if kind in (2, 3, 10, 13):
        for _ in range(1 + (kind == 10)):
            a, b = map(int, rng.choice(n, 2, replace=False))
            v = x[a]
            if a < b:
                x[a:b] = x[a + 1 : b + 1]
            else:
                x[b + 1 : a + 1] = x[b:a]
            x[b] = v
    elif kind in (4, 5):
        for i in rng.choice(n - 1, 1 + (kind == 5), replace=False):
            x[i], x[i + 1] = x[i + 1], x[i]
    elif kind == 6:
        a, b = sorted(map(int, rng.choice(n, 2, replace=False)))
        x[a : b + 1] = np.roll(x[a : b + 1], int(rng.integers(1, b - a + 1)))
    elif kind in (7, 8):
        bound = 2**32 if kind == 7 else int(rng.integers(2, 33))
        x = rng.integers(bound, size=n, dtype=np.uint32)
    elif kind == 9:
        pivot = int(rng.integers(1, n))
        x[pivot:] = x[pivot:][::-1].copy()
    elif kind == 11:
        step = int(rng.integers(3, 35))
        for i in range(0, n, step):
            rng.shuffle(x[i : i + step])
    elif kind == 12:
        total = int(rng.integers(1, 8))
        picks = rng.choice(n, total, replace=False)
        x[picks] = x[picks] // 2
    elif kind == 14:
        loc = int(rng.integers(1, n))
        x[loc:] -= int(rng.integers(1, loc + 1))
    elif kind == 15:
        rng.shuffle(x[-int(rng.integers(3, n)) :])
    return KINDS[kind], np.ascontiguousarray(x)


def pool():
    seen = set()
    seed = START
    while len(seen) < TOTAL:
        kind, x = make(seed)
        rank = np.unique(x, return_inverse=True)[1].astype("<u2")
        signature = sha256(rank.tobytes()).hexdigest()
        if signature not in seen:
            seen.add(signature)
            yield seed, kind, x, rank, signature
        seed += 1


def describe(x, rank, baseline, trees):
    f = features(x.tolist(), False, baseline)
    n = len(x)
    step = np.diff(rank.astype(np.int32))
    minority = np.flatnonzero(step < 0 if f[2] >= f[3] else step > 0) + 1
    first, last = (int(minority[0]), int(minority[-1])) if len(minority) else (n, n)
    extra = [
        min(f[2:4]),
        max(f[2:4]),
        len(minority) / n,
        first / n,
        last / n,
        (last - first) / n,
        (int(rank.max()) + 1) / n,
        float(np.median(abs(step))) / n,
        int(abs(step).max()) / n,
    ]
    old = [evaluate(trees[name], f) for name in ("ascending", "monotone", "guarded")]
    return [*f, *extra, *old]


NAMES = FEATURES + ADDITIONAL
