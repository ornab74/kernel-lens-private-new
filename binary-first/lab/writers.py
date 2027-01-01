"""Compare standalone Linux program writers including every rejection and retry."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import zlib

import numpy as np

import bench
import brain
import factory
import join
import learn
from pixels import DOMAIN, require
import raster
import validate


METHODS = ("factory", "learned", "join", "gcc2", "gcc0")
PAIRS = (("learned", "gcc2"), ("learned", "gcc0"), ("learned", "join"), ("learned", "factory"),
         ("join", "gcc0"), ("join", "gcc2"), ("factory", "gcc0"), ("factory", "gcc2"))
ROWS = learn.DATA/"writer-times.json"
REPORT = learn.DATA/"writers.json"


def schedule(n=32, rounds=bench.ROUNDS):
    for turn in range(rounds):
        for i in bench.order("writers", turn, -1, range(n)):
            for k in bench.order("writers", turn, i, METHODS):
                yield turn, i, k


def provenance():
    return {f: learn.digest((learn.HERE/f).read_bytes()) for f in (
        "WRITERS.md", "writers.py", "brain.py", "join.py", "bench.py", "raster.py", "pixels.py",
        "proof-brain", "proof-join", "proof-factory", "baseline/entry.S", "results/channel.zlib")}


def invoke(writer, y, file):
    r = subprocess.run([writer], input=y, stdout=file, stderr=subprocess.PIPE, timeout=30)
    require(not r.stderr, "unexpected diagnostics")
    return r.returncode


def sample(name, path, pair, test):
    requested, source = pair
    fallback, decision = False, None
    start = perf_counter_ns()
    if name.startswith("gcc"):
        proc = bench.step(["gcc", "-O"+name[-1], *bench.FLAGS, path.parent/"entry.o", "-x", "c",
                           "-", "-o", path], data=source, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        require(not proc.stdout and not proc.stderr, "unexpected compiler diagnostics")
    else:
        with path.open("xb") as file:
            if name == "learned":
                status = invoke(brain.PROGRAM, requested, file)
                decision = perf_counter_ns()-start
                if status == 2:
                    require(file.tell() == 0, "refused after writing data")
                    fallback = True
                    status = invoke(join.PROGRAM, requested, file)
            else:
                program = join.PROGRAM if name == "join" else validate.FACTORY
                status = invoke(program, requested, file)
            require(status == 0, "native generation failed")
            os.fchmod(file.fileno(), 0o755)
    written = perf_counter_ns()
    image = path.read_bytes()
    if not name.startswith("gcc"):
        kind, _, actual = raster.lift(image)
        require(actual == requested and kind == ("lookup" if name == "factory" else "scalar"),
                "unexpected generated image")
    process = bench.step([path], test, capture_output=True)
    require(not process.stderr and process.stdout == test.translate(requested), "validation failed")
    elapsed = perf_counter_ns()
    return {"create": written-start, "validate": elapsed-written, "decision": decision,
            "fallback": fallback, "bytes": len(image), "file": learn.digest(image)}


def run(tmp, smoke):
    require(not ROWS.exists() or smoke, "measurements already exist")
    require(brain.build() == brain.PROGRAM.read_bytes() and join.build() == join.PROGRAM.read_bytes()
            and factory.IMAGE == validate.FACTORY.read_bytes(), "unrecognized writer")
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    pairs = [(y, raster.c_source(raster.scalar(seq)).encode()) for y, seq in bench.selected()]
    if smoke:
        pairs = pairs[:3]
    if not smoke:
        for path in Path("/proc").glob("[0-9]*/comm"):
            try:
                require(not path.read_text().startswith("qemu-system"), "kernel guests still running")
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue
    bench.step(["gcc", "-c", learn.HERE/"baseline/entry.S", "-o", tmp/"entry.o"])
    sample_input = DOMAIN*17+zlib.decompress(validate.FRAME.read_bytes())
    for name in METHODS:
        sample(name, tmp/("warm-"+name), pairs[0], sample_input)
    rows = []
    for turn, i, name in schedule(len(pairs), 1 if smoke else bench.ROUNDS):
        record = sample(name, tmp/f"{turn}-{i}-{name}", pairs[i], sample_input)
        rows.append({"round": turn, "task": i, "method": name, **record})
        if len(rows) % (len(pairs)*len(METHODS)) == 0:
            print(len(rows), "programs verified", flush=True)
    return {"environment": {"cpu": cpu, "platform": platform.machine(), "python": platform.python_version(),
                            "cpu_model": next(s.split(":", 1)[1].strip() for s in
                                Path("/proc/cpuinfo").read_text().splitlines() if s.startswith("model name")),
                            "gcc": subprocess.check_output(["gcc", "--version"], text=True).splitlines()[0],
                            "gcc_sha256": learn.digest(Path(shutil.which("gcc")).read_bytes()),
                            "flags": bench.FLAGS},
            "code": provenance(), "tasks": [learn.digest(y) for y, _ in pairs],
            "validation_bytes": len(sample_input), "rows": rows}


def summarize(raw):
    tasks = bench.selected()
    require(raw["code"] == provenance() and raw["tasks"] == [learn.digest(y) for y, _ in tasks]
            and raw["validation_bytes"] == 437552, "changed benchmark")
    rows = raw["rows"]
    require([(r["round"], r["task"], r["method"]) for r in rows] == list(schedule()),
            "wrong order or incomplete timings")
    by_key = {(r["round"], r["task"], r["method"]): r for r in rows}
    for task in range(len(tasks)):
        for k in METHODS:
            runs = [by_key[turn, task, k] for turn in range(bench.ROUNDS)]
            require(len({(r["file"], r["bytes"], r["fallback"]) for r in runs}) == 1,
                    "nonrepeatable program")
            for r in runs:
                require(min(r["create"], r["validate"], r["bytes"]) > 0, "nonpositive time or size")
                if k == "learned":
                    require(0 < r["decision"] <= r["create"], "missing decision time")
                    if r["fallback"]:
                        require(r["file"] == by_key[r["round"], task, "join"]["file"], "wrong retry")
                else:
                    require(r["decision"] is None and not r["fallback"], "unexpected retry")
    def elapsed(r, stage):
        return r["create"]+r["validate"] if stage == "total" else r[stage]
    methods, pairs = {}, {}
    for method in METHODS:
        subset = [r for r in rows if r["method"] == method]
        methods[method] = {stage+"_ms": bench.stats(elapsed(r, stage)/1e6 for r in subset)
                           for stage in ("create", "validate", "total")}
    rng = np.random.Generator(np.random.PCG64(568503))
    resample = rng.integers(0, len(tasks), (10000, len(tasks)))
    for name, other in PAIRS:
        report = {}
        for stage in ("create", "total"):
            values = np.array([median(elapsed(by_key[t, i, other], stage)/elapsed(by_key[t, i, name], stage)
                                      for t in range(bench.ROUNDS)) for i in range(len(tasks))])
            medians = np.median(values[resample], axis=1)
            report[stage] = {"ratio": round(float(np.median(values)), 5),
                             "interval": np.quantile(medians, [.025, .975]).round(5).tolist()}
        pairs[name+"_vs_"+other] = report
    accepted = sum(not r["fallback"] for r in rows if r["round"] == 0 and r["method"] == "learned")
    return {"measured_programs": len(rows), "tasks": len(tasks), "neural_tasks_accepted": accepted,
            "fallback_tasks": len(tasks)-accepted, "times": methods, "paired": pairs}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["record", "verify", "smoke"])
    action = cli.parse_args().action
    if action != "verify":
        with TemporaryDirectory() as d:
            observed = run(Path(d), action == "smoke")
        if action == "smoke":
            raise SystemExit
        learn.publish(ROWS, observed)
    result = summarize(json.loads(ROWS.read_bytes()))
    learn.publish(REPORT, result, action == "verify")
    print(result["neural_tasks_accepted"], "accepted by model", result["paired"]["learned_vs_gcc2"])
