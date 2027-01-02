"""Development-only supervision from isolated instructions. No user input or whole programs."""
from argparse import ArgumentParser
import json
from pathlib import Path
from random import Random
from subprocess import check_output
from tempfile import TemporaryDirectory

import numpy as np

from predict import FAMILIES, INDEX, Predictor, features
from shared import ROOT, check, encode, filehash, record, sha

SEED = 763129
STATIC = {
    "base": "mov r15, rax", "copy": "mov rax, rdi",
    "add": "add rax, rsi", "sub": "sub rax, rsi", "mul": "imul rax, rsi",
    "and": "and rax, rsi", "or": "or rax, rsi", "xor": "xor rax, rsi",
    "compare": "cmp rdi, rsi", "min": "cmovg rax, rsi", "max": "cmovl rax, rsi",
    "tick": "sub r14d, 1",
}
TESTS = {"je": "je", "jne": "jne", "jlt": "jl", "jle": "jle", "jgt": "jg", "jge": "jge",
         "exhausted": "jb", "jump": "jmp"}


def instruction(op, n):
    if op in STATIC:
        return STATIC[op]
    if op in TESTS:
        return f"{{disp32}} {TESTS[op]} . + ({n}) + {5 if op == 'jump' else 6}"
    if op == "call":
        return f"call . + ({n}) + 5"
    if op == "save":
        return f"mov QWORD PTR [r15 + {n}], rax"
    if op == "pool":
        return f"lea rdi, [rip + ({n})]"
    if op == "budget":
        return f"mov r14d, {n}"
    i = int(op[-1])
    abi = ("rdi", "rsi", "rdx")[i]
    if op.startswith("const"):
        return f"movabs {abi}, {n}"
    if op.startswith("id"):
        return f"mov {('edi', 'esi', 'edx')[i]}, {n}"
    check(op.startswith("read"), "unknown word")
    return f"mov {abi}, QWORD PTR [r15 + {n}]"


def examples(test):
    rng = Random(SEED+int(test))
    for k, (variants, _, bits) in FAMILIES.items():
        for v, op in enumerate(variants):
            if not bits:
                if not test:
                    yield op, 0
                continue
            if k == "slot":
                for slot in range(256):
                    if ((slot*3+v)%5 == 0) == test:
                        yield op, (slot+16)*8
                continue
            signed = k in ("conditional", "number", "relative", "location")
            offset = (1 << (bits-1)) if signed else 0
            for _ in range(768 if test else 137):
                yield op, rng.randrange(1 << bits)-offset
            if test:
                for x in (-offset, -offset+1, 0, 1, 127, 128, 255, 256, (1 << bits)-1-offset):
                    yield op, x
                if signed:
                    for x in (-1, -2, -127, -128, -129):
                        yield op, x


def oracle(items):
    # Make records of 15 zero-padded instruction bytes followed by the
    # actual size. The task vocabulary itself is never sent to GNU as.
    lines = [".intel_syntax noprefix", ".text"]
    for i, (op, x) in enumerate(items):
        lines.extend([f".Lb{i}:", instruction(op, x), f".Le{i}:",
                      f".zero 15-(.Le{i}-.Lb{i})", f".byte .Le{i}-.Lb{i}"])
    with TemporaryDirectory() as d:
        o, b = Path(d)/"labels.o", Path(d)/"labels.bin"
        check_output(["as", "--64", "-o", o], input=("\n".join(lines)+"\n").encode())
        check_output(["objcopy", "-O", "binary", "-j", ".text", o, b])
        raw = b.read_bytes()
    check(len(raw) == 16*len(items), "label count")
    return [raw[i:i+raw[i+15]] for i in range(0, len(raw), 16)]


def learn(items, labels):
    w, ranks = {}, {}
    for group in FAMILIES:
        pairs = [(features(op, n), [len(r), *r, *([0]*(15-len(r)))])
                 for (op, n), r in zip(items, labels, strict=True) if INDEX[op][0] == group]
        x, y = (np.asarray(z, dtype=np.int64) for z in zip(*pairs))
        beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
        rounded = np.rint(beta).astype(np.int64)
        check(rank == x.shape[1] and np.array_equal(x@rounded, y), "inexact fit "+group)
        ranks[group] = [int(rank), len(x)]
        w[group] = rounded.tolist()
    return w, ranks


def main(create=False):
    training, held = list(examples(False)), list(examples(True))
    held = sorted(set(held)-set(training))
    data = oracle(training)
    weights, ranks = learn(training, data)
    model = Predictor(weights)
    weights_raw = (json.dumps(weights, sort_keys=True, separators=(",", ":"))+"\n").encode()
    meta = dict(seed=SEED, parameters=sum(len(w)*16 for w in weights.values()), ranks=ranks,
                weights=sha(weights_raw), sources={f: filehash(ROOT/f) for f in ("train.py", "predict.py")},
                as_version=check_output(["as", "--version"], text=True).splitlines()[0])
    for subset, items, target in (("fitted", training, data), ("held", held, oracle(held))):
        matches = sum(model.word(op, n) == y for (op, n), y in zip(items, target, strict=True))
        check(matches == len(items), "prediction failure "+subset)
        print(subset, matches, "/", len(items))
        meta[subset] = dict(exact=matches, count=len(items), inputs=sha(encode(items)),
                            labels=sha(b"".join(bytes([len(r)])+r for r in target)))
    record("weights.json", weights_raw, create)
    record("fit.json", encode(meta), create)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
