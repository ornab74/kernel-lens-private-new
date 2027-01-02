"""Fit each terminal response and instruction sequence from one-step table programs."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from random import Random

from certify import new_or_same
from chain import BODY, COLUMN, RENDER, OPERATIONS, POSITIVE
from chain_fit import ROW, fit
from chain_writer import build
from language import ROOT, require
from support import h, hashes, store
from .labels import MODES, HELPERS, label

HOME = ROOT/"table"
MODEL = HOME/"proof-table"
SEED = 162237
SOURCES = ("table/PLAN.md", "table/labels.py", "table/train.py", "wide/scanner.py",
           "chain_training.json", "chain.py", "chain_writer.py", "chain_fit.py", "wire.py",
           "language.py", "runtime.py", "policy.py", "support.py")


def samples():
    rng = Random(SEED)
    for word in OPERATIONS:
        for i in range(24):
            key = rng.randrange(5, 1025)
            value = rng.randrange(2**20, 2**32-1)
            yield key, ((word, value),), MODES[i % len(MODES)]


def train():
    groups = defaultdict(list)
    ids = []
    base = end = None
    for spec in samples():
        raw = label(*spec)
        col, ((op, x),), output = spec
        body = raw[BODY:HELPERS].rstrip(b"\0")
        require(len(body) > 2, "missing operation")
        groups[op].append((x, body[:-2]))
        groups["column"].append((col, raw[COLUMN:COLUMN+7]))
        groups[output].append((0, raw[RENDER:RENDER+7]))
        clean = bytearray(raw)
        for offset, n in ((COLUMN, 7), (RENDER, 7), (BODY, len(body))):
            clean[offset:offset+n] = bytes(n)
        if base is None:
            base, end = bytes(clean), body[-2:]
        require(clean == base and body[-2:] == end, "structural change")
        ids.append(h(raw))
    require(len(ids) == len(set(ids)) == 384, "training cohort")
    records = {}
    data = bytearray(base+end.ljust(16, b"\0"))
    previous = json.loads((ROOT/"chain_training.json").read_bytes())["matrix"]
    for word in ("column", *OPERATIONS, *MODES):
        constant = word in MODES
        matrix, length, rank = fit(groups[word], 2 if word == "column" else 0 if constant else 4)
        kind = 3 if word == "column" else 2 if constant else int(word in POSITIVE)
        token = word.encode("ascii")+(b"" if constant else b" ")
        require(1 <= len(token) < 30 and len(matrix)+32 == ROW, "word format")
        data += (bytes([len(token)])+token).ljust(31, b"\0")+bytes([kind])+matrix
        records[word] = dict(samples=len(groups[word]), length=length, rank=rank, matrix=h(matrix))
        if word in previous:
            require(h(matrix) == previous[word]["matrix"], "original operation differs")
    data += bytes(ROW)
    raw, size = build(bytes(data))
    return raw, dict(training_seed=SEED, sources=hashes(*SOURCES), files=ids, matrix=records,
                     runtime=h(base), predictor_bytes=size, size=len(raw), writer=h(raw))


def main(create=False):
    raw, info = train()
    new_or_same(MODEL, raw, create, executable=True)
    store(HOME/"training.json", info, create)
    print(len(info["files"]), "labels,", len(info["matrix"]), "matrices,", len(raw), "writer bytes,",
          info["writer"])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
