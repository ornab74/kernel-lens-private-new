"""Generate and execute novel multi-step programs before recovering any C source."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from certify import new_or_same
from chain import BODY, COLUMN, EXAMPLE, label, prompt
from chain_cases import COUNT, LENGTHS, REAL, SEED, invalid, panel, table
from chain_fit import samples
from chain_truth import oracle
from chain_writer import MODEL
from evidence import keep
from language import ROOT, require
from support import binary, check_process, h, hashes, store

REPORT = ROOT/"chains.json"
RAW = ROOT/"chains.json.gz"
DEMO = ROOT/"examples/pipe"
SOURCES = ("chain_cases.py", "chain_eval.py", "chain_truth.py", "inputs/tables.json",
           "chain_training.json", "proof-pipe", "evidence.py", "oracles.py", "support.py")


def run_model(data, code=0):
    child = subprocess.run([MODEL], input=data, capture_output=True, timeout=4, env={})
    require(child.returncode == code and not child.stderr and bool(child.stdout) == (code == 0),
            ("wrong model status", data[:80], child.returncode))
    return child.stdout


def generate(spec, ending=b"\n"):
    program = run_model(prompt(*spec)+ending)
    require(program == label(*spec), ("byte comparison", prompt(*spec)))
    return program


def training():
    raw = [generate(s) for s in samples()]
    require(len(raw) == len(set(raw)) == 256, "training identities")
    require(all(not any(r[BODY+13:4096]) for r in raw), "training extent")
    return np.asarray([list(r[COLUMN:BODY+13]) for r in raw], dtype=np.uint8)


def distance(raw, train):
    block = np.frombuffer(raw, dtype=np.uint8, count=train.shape[1], offset=COLUMN)
    distances = np.count_nonzero(block != train, axis=1)
    tail = raw[BODY+13:4096]
    return int(distances.min())+len(tail)-tail.count(0)


def run_case(path, spec, data, ending=b"\n"):
    raw = generate(spec, ending)
    expected, visits = oracle(spec, data)
    binary(path, raw)
    check_process([path], data, expected, prompt(*spec)[:120])
    return raw, expected, visits


def record(case, path, prior):
    i, mode, spec, data = case
    raw, (status, reply), visits = run_case(path, spec, data, [b"", b"\n", b"\r\n"][i % 3])
    require(status == 0 and visits[0] == 64, "incorrect panel")
    k = len(spec[1])
    if mode in ("empty", "arithmetic"):
        require(visits[-2] == 64 and visits[-1] == (64 if mode == "arithmetic" else 0), "coverage")
    require(0 < distance(raw, prior), "training collision")
    return dict(id=i, length=k, group=mode, prompt=h(prompt(*spec)), elf=h(raw),
                input=h(data), output=h(reply), bytes=len(reply), nearest=distance(raw, prior),
                instructions_bytes=len(raw[BODY:4096].rstrip(b"\0"))-2, steps=visits)


def examples(path, create):
    observed = {}
    sample = b"start\t1\nwide\t256\nnear\t129\nbuffer\t64\nshort\t42\nend\t8193"
    for key in ("demo", *REAL):
        data = sample if key == "demo" else table(key)
        spec = EXAMPLE if key == "demo" else REAL[key]
        raw, (code, result), visits = run_case(path, spec, data)
        require(not code, "failed table execution")
        observed[key] = dict(elf=h(raw), input=h(data), output=h(result), visits=visits,
                             rows_out=result.count(b"\n"), size=len(result))
        if key == "demo":
            for file, content in [("app", raw), ("prompt.txt", prompt(*spec)+b"\n"),
                                  ("input.tsv", data), ("output.tsv", result)]:
                new_or_same(DEMO/file, content, create, file == "app")
    return observed


def summarize(rows):
    require(len(rows) == COUNT == len(set(r["elf"] for r in rows)), "program repetition")
    stats = {}
    for n in (*LENGTHS, None):
        block = [r for r in rows if not n or r["length"] == n]
        d = [v["nearest"] for v in block]
        stats[str(n or "all")] = dict(programs=len(block), min_distance=min(d),
            median_distance=median(d), max_distance=max(d), steps=sum(v["length"] for v in block),
            steps_reached=sum(sum(x > 0 for x in r["steps"][:-1]) for r in block),
            visits=sum(sum(r["steps"][:-1]) for r in block),
            last_reached=sum(r["steps"][-2] > 0 for r in block),
            survivors=sum(r["steps"][-1] for r in block),
            empty=sum(r["steps"][-1] == 0 for r in block),
            output_bytes=sum(r["bytes"] for r in block))
    return stats


def main(create=False):
    prior = training()
    rejected = 0
    for data in invalid():
        run_model(data, 2)
        rejected += 1
    with TemporaryDirectory() as tmp:
        exe = Path(tmp)/"app"
        real = examples(exe, create)
        rows = [record(case, exe, prior) for case in panel()]
    stats = summarize(rows)
    digest = keep(RAW, rows, create)
    doc = dict(sources=hashes(*SOURCES), seed=SEED, stats=stats, examples=real,
               invalid_prompts=rejected, training=len(prior), records=digest)
    store(REPORT, doc, create)
    print(stats["all"])
    print(stats["128"])
    print("Rejected", rejected, "invalid prompts")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
