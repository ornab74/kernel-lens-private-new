"""Estimate per-phrase byte and instruction-length responses from complete ELF files."""
from collections import defaultdict
from random import Random
from struct import pack

import numpy as np

from chain import BODY, COLUMN, OPERATIONS, OUTPUTS, POSITIVE, RENDER, label
from language import require
from support import h

SALT = 8172591
WIDTH = 16
ROW = 32 + 2*WIDTH*5


def samples():
    rng = Random(SALT)
    for op in OPERATIONS:
        for i in range(16):
            # No arithmetic examples at argument 0, 1, typical small integers or MAX.
            column, arg = rng.randrange(5, 1025), rng.randrange(2**20, 2**32-1)
            yield column, ((op, arg),), OUTPUTS[i % len(OUTPUTS)]


def sample_bytes(program):
    require(1 <= len(program) < WIDTH, "step width")
    return program.ljust(WIDTH-1, b"\0")+bytes([len(program)])


def fit(rows, active):
    # The last response coordinate predicts the length and is consumed by
    # the writer itself. It is never placed in the application on disk.
    x = np.array([[1, *pack("<I", n)] for n, _ in rows], dtype=np.float64)
    y = np.asarray([list(sample_bytes(b)) for _, b in rows], dtype=np.float64)
    w, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    rounded = np.rint(w).astype(np.dtype("<i2"))
    require(rank == active+1 and np.array_equal(x @ rounded, y)
            and np.max(abs(w-rounded)) < 1e-7, "fit is not exact")
    # Over the entire 32-bit domain, interval arithmetic must prove the
    # SSE2 implementation cannot wrap, saturate or emit an unsafe length.
    low = rounded[0]+255*np.minimum(rounded[1:], 0).sum(axis=0)
    high = rounded[0]+255*np.maximum(rounded[1:], 0).sum(axis=0)
    require(np.all(low >= 0) and np.all(high <= 255) and 1 <= low[-1] == high[-1] < WIDTH,
            "prediction outside range")
    require(np.all(rounded[1:] >= 0) and np.all(rounded[1:1+active].sum(axis=1) == 1)
            and not np.any(rounded[1+active:]) and np.all(rounded[1:].sum(axis=0) <= 1),
            "mixed byte channels")
    return rounded.tobytes(), int(low[-1]), int(rank)


def train():
    groups = defaultdict(list)
    identities = []
    runtime = end = None
    for column, steps, output in samples():
        raw = label(column, steps, output)
        op, n = steps[0]
        identities.append(dict(column=column, word=op, argument=n, output=output, elf=h(raw)))
        body = raw[BODY:4096].rstrip(b"\0")
        require(len(body) > 2, "missing operation")
        groups[op].append((n, body[:-2]))
        groups["column"].append((column, raw[COLUMN:COLUMN+7]))
        groups[output].append((0, raw[RENDER:RENDER+7]))
        neutral = bytearray(raw)
        for start, size in ((COLUMN, 7), (RENDER, 7), (BODY, len(body))):
            neutral[start:start+size] = bytes(size)
        if runtime is None:
            runtime, end = bytes(neutral), body[-2:]
        require(runtime == neutral and end == body[-2:], "runtime depends on operation")
    data = bytearray(runtime+end.ljust(16, b"\0"))
    report = {}
    for word in ("column", *OPERATIONS, *OUTPUTS):
        constant = word in OUTPUTS
        weights, length, rank = fit(groups[word], 2 if word == "column" else 0 if constant else 4)
        kind = 3 if word == "column" else (2 if constant else int(word in POSITIVE))
        token = word.encode("ascii")+(b"" if constant else b" ")
        require(1 <= len(token) < 30, "token too long")
        data += (bytes([len(token)])+token).ljust(31, b"\0")+bytes([kind])+weights
        report[word] = dict(samples=len(groups[word]), length=length,
                            matrix=h(weights), rank=rank)
    data += bytes(ROW)
    return bytes(data), dict(matrix=report, runtime_sha256=h(runtime), labels=identities,
                             training_seed=SALT, shape=[5, WIDTH], examples=len(identities))
