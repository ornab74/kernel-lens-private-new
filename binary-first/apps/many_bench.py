"""Paired timing for creation in memory and checked export of individual files."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import platform
from random import Random
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns as clock

import numpy as np

from batch_apps import output
from chain import label, prompt
from chain_cases import panel
from chain_eval import RAW
from chain_writer import MODEL
from evidence import keep, load
from language import FILE, require
from many_writer import HOME, DENSE, SPARSE
from support import h, hashes, store

PLAN = HOME/"schedule.json"
RAW_TABLE = HOME/"times.json.gz"
RESULT = HOME/"results.json"
SEED, WARMUP, ROUNDS = 158773, 4, 32
METHODS = ("single", "dense", "specialized", "encoder", "cache")
SIZES = (1, 16, 64, 256)
SOURCES = ("many_bench.py", "many/TIMING.md", "many/validation.json", "many/proof-dense",
           "many/proof-many", "proof-pipe", "chains.json.gz", "chain.py", "chain_cases.py",
           "pipe_source.py", "batch_apps.py", "proof.py", "support.py")


def order():
    rng = Random(SEED)
    for r in range(WARMUP+ROUNDS):
        for n in rng.sample(SIZES, len(SIZES)):
            offset = 256*(r % 16)+(r*11 % (257-n))
            for method in rng.sample(METHODS, len(METHODS)):
                yield r, n, offset, method


def lock(create=False):
    doc = dict(sources=hashes(*SOURCES), schedule=list(order()), seed=SEED, warmup=WARMUP, rounds=ROUNDS)
    store(PLAN, doc, create)
    return h(PLAN.read_bytes())


def invoke(writer, data):
    r = subprocess.run([writer], input=data, capture_output=True, env={}, timeout=10)
    require(not r.returncode and not r.stderr, "failed writer")
    return r.stdout


def trial(method, requests, specs, expected, dest):
    begin = clock()
    if method == "single":
        raw = b"".join(invoke(MODEL, line) for line in requests.splitlines(keepends=True))
    elif method == "encoder":
        raw = b"".join(label(*spec) for spec in specs)
    elif method == "cache":
        raw = memoryview(expected).tobytes()
    else:
        raw = invoke(SPARSE if method == "specialized" else DENSE, requests)
    made = clock()
    count = output(requests, raw, dest)
    end = clock()
    require(count == len(specs) and raw == expected, "unexpected stream")
    saved = json.loads((dest/"manifest.json").read_bytes())
    require(len(saved) == count, "manifest length")
    for i, row in enumerate(saved):
        part = raw[FILE*i:FILE*(i+1)]
        require(row["file"] == f"app-{i+1:03d}" and row["sha256"] == h(part)
                and row["prompt"] == prompt(*specs[i]).decode()
                and (dest/row["file"]).read_bytes() == part and
                (dest/row["file"]).stat().st_mode & 0o777 == 0o700, "saved output")
    shutil.rmtree(dest)
    return made-begin, end-begin


def collect(target, cpu):
    key = lock()
    require(not target.exists(), "choose a new destination")
    os.sched_setaffinity(0, {cpu if cpu is not None else max(os.sched_getaffinity(0))})
    cases = [spec for _, _, spec, _ in panel()]
    labels = [label(*spec) for spec in cases]
    require([h(x) for x in labels] == [row["elf"] for row in load(RAW)], "unregistered program")
    obs = []
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        require(subprocess.check_output(["stat", "-f", "-c", "%T", root]).strip() == b"tmpfs", "tmpfs")
        prev = None
        for r, n, offset, method in order():
            if (r, n) != prev:
                specs = cases[offset:offset+n]
                expected = b"".join(labels[offset:offset+n])
                requests = b"".join(prompt(*s)+b"\n" for s in specs)
                prev = (r, n)
            measured = trial(method, requests, specs, expected, root/"checked")
            obs.append([r, n, offset, method, *measured])
    info = dict(plan=key, cpu=list(os.sched_getaffinity(0)), kernel=platform.release(),
                python=platform.python_version(), machine=platform.machine(), rows=obs)
    keep(target, info, True)
    print(len(obs), "trials")


def analyze(path=RAW_TABLE, output_path=RESULT, create=False):
    data = load(path)
    require(data["plan"] == lock() and len(data["cpu"]) == 1, "wrong plan or affinity")
    measured = {}
    for assignment, row in zip(order(), data["rows"], strict=True):
        require(assignment == tuple(row[:4]) and 0 < row[4] < row[5], "order or time")
        r, n, offset, method = assignment
        if r >= WARMUP:
            measured[r-WARMUP, n, method] = row[4:]
    require(len(measured) == ROUNDS*len(SIZES)*len(METHODS), "incomplete trial")
    rng = np.random.default_rng(1467)
    blocks = rng.integers(0, ROUNDS, (20000, ROUNDS//4, 1))
    sample = ((blocks+np.arange(4)) % ROUNDS).reshape(-1, ROUNDS)
    results = {}
    for n in SIZES:
        report = {}
        for j, step in enumerate(("create", "checked")):
            times = {m: np.asarray([measured[i, n, m][j] for i in range(ROUNDS)]) for m in METHODS}
            impacts = {}
            for a, b in [*((m, "specialized") for m in METHODS if m != "specialized"),
                         ("single", "dense")]:
                ratio = times[a]/times[b]
                draws = np.median(ratio[sample], axis=1)
                lo, hi = np.percentile(draws, [2.5, 97.5])
                impacts[a+"_over_"+b] = dict(ratio=float(np.median(ratio)), low=float(lo), high=float(hi))
            report[step] = dict(median_ns={m: float(np.median(values)) for m, values in times.items()},
                                speedup=impacts, per_second=float(n*1e9 / np.median(times["specialized"])))
        results[str(n)] = report
    doc = dict(results=results, source=h(path.read_bytes()), measured=len(measured),
               images_checked=sum(row[1] for row in data["rows"]), schedule=data["plan"])
    store(output_path, doc, create)
    for n, values in results.items():
        for label, item in values.items():
            print(n, label, round(item["per_second"]), "files/s",
                  *[f'{k}: {v["ratio"]:.3f}' for k, v in item["speedup"].items()])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("register", "collect", "report", "verify"))
    cli.add_argument("--path", type=Path, default=RAW_TABLE)
    cli.add_argument("--output", type=Path, default=RESULT)
    cli.add_argument("--cpu", type=int)
    args = cli.parse_args()
    if args.action == "register":
        print(lock(True))
    elif args.action == "collect":
        collect(args.path, args.cpu)
    else:
        analyze(args.path, args.output, args.action == "report")
