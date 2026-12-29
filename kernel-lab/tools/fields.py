# SPDX-License-Identifier: GPL-2.0-only
"""Shared schema. Only outcomes from successful KUnit boots are eligible."""

import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = ("ascending", "monotone", "guarded")
BASE = ("original",) + CANDIDATES
SHAPES = (
    "ordered",
    "reversed",
    "constant",
    "ordered ties",
    "random",
    "eight keys",
    "first displaced",
    "last displaced",
    "middle displaced",
    "zigzag",
    "rotated",
    "organ pipe",
    "reversed ties",
    "periodic",
    "quarter displaced",
    "partial random",
)
HOLDOUT = (3, 8, 12, 14, 15)
SIZES = (
    0,
    1,
    2,
    3,
    7,
    15,
    16,
    17,
    31,
    32,
    33,
    47,
    63,
    64,
    65,
    95,
    127,
    128,
    129,
    191,
    255,
    256,
    257,
    383,
    511,
    512,
    513,
    767,
    1023,
    1024,
    1025,
    1536,
    2047,
    2048,
    2049,
    3072,
    4096,
)
FEATURES = (
    "log2_n",
    "baseline_calls_per_key",
    "rises",
    "falls",
    "ties_fraction",
    "endpoint",
    "head",
    "tail",
    "first_rise_fraction",
    "first_fall_fraction",
)
DIRECTIONS = ("ascending", "descending", "custom")


def read_log(path):
    raw = Path(path).read_text()
    if re.search(r"not ok |Kernel panic|BUG:|WARNING:|Oops:", raw):
        raise ValueError(f"unsuccessful guest {path}")
    for name in ("lib_sort", "sort_evidence"):
        if not re.search(r"^ok \d+ " + name + r"$", raw, re.M):
            raise ValueError(f"missing successful {name} in {path}")
    result = {}
    for line in raw.splitlines():
        if line.startswith("SORTLAB "):
            h, n, a, d, c, s = map(int, line.split()[1:])
            if (h, n) in result or min(a, d, c, s) < 0:
                raise ValueError("duplicate or invalid observation")
            result[h, n] = (a, d, c, s)
    if set(result) != {(h, n) for h in range(len(SHAPES)) for n in SIZES}:
        raise ValueError("incomplete matrix")
    return result


def all_logs(names=BASE, root=ROOT):
    return {name: read_log(root / "logs" / (name + ".txt")) for name in names}


def check_controls(logs):
    for name, log in logs.items():
        for (h, n), ref in logs["original"].items():
            observed = log[h, n]
            if ref[2:] != observed[2:] or (n < 32 and ref != observed):
                raise ValueError(f"changed control at {name} {h} {n}")
            if ref[0] != ref[2]:
                raise ValueError("unexpected baseline comparator count")
            if n >= 32 and min(observed[:3]) < n - 1:
                raise ValueError("too few comparisons for this implementation")


def keys(h, n):
    out = []
    for i in range(n):
        x = (i + 0x85EBCA6B + n * 119) & 0xFFFFFFFF
        x = ((x ^ (x >> 16)) * 0x7FEB352D) & 0xFFFFFFFF
        x = ((x ^ (x >> 15)) * 0x846CA68B) & 0xFFFFFFFF
        x = x ^ (x >> 16)
        out.append(
            (
                i,
                n - i,
                17,
                i // 7,
                x,
                x & 7,
                n if i == 0 else i,
                0 if i == n - 1 else i + 1,
                0 if i == n // 2 else i + 1,
                n - i // 2 if i & 1 else i // 2,
                (i + n // 3) % n,
                min(i, n - i),
                (n - i) // 7,
                i - 3 if i % 19 == 18 else i,
                0 if i == n // 4 else i + 1,
                i if i % 3 else x,
            )[h]
        )
    return out


def features(values, descending, baseline):
    n = len(values)
    if n < 32:
        raise ValueError("model domain starts at 32 keys")
    sign = -1 if descending else 1

    def cmp(a, b):
        return sign * ((a > b) - (a < b))

    steps = [cmp(a, b) for a, b in zip(values[1:], values)]

    def first(step):
        return (steps.index(step) + 1) / n if step in steps else 1.0

    return [
        math.log2(n),
        baseline / n,
        steps.count(1),
        steps.count(-1),
        steps.count(0) / (n - 1),
        cmp(values[-1], values[0]),
        steps[0],
        steps[-1],
        first(1),
        first(-1),
    ]


def evaluate(tree, x):
    # scikit-learn compares float32 inputs against double thresholds.
    import struct

    while isinstance(tree, list):
        f, t, left, right = tree
        x32 = struct.unpack("f", struct.pack("f", x[f]))[0]
        tree = left if x32 <= t else right
    return tree
