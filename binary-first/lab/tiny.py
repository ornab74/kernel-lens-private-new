"""Compare with a single-process C compiler on another 128 matched tasks."""

from argparse import ArgumentParser
from hashlib import sha256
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
from pixels import DOMAIN, require, split
import raster
import validate
import writers


TCC = "82e482e5d92f3393d88be16c61eb658658208875194ba571481ffa9d9d868c3d"
TASKS, ROUNDS, RUNS = 128, 5, 3
METHODS = ("tiny", "tiny_table", "learned", "join", "factory")
PAIRS = (("learned", "tiny"), ("join", "tiny"), ("factory", "tiny_table"), ("learned", "join"))
RAW = learn.DATA/"tiny-times.json"
REPORT = learn.DATA/"tiny.json"


def tasks():
    earlier = {y for y, _ in bench.selected()}
    reserved = split()[1]
    fresh = sorted(reserved.keys()-earlier, key=lambda y: sha256(b"proof-tiny-confirmation/"+y).digest())
    return [(y, raster.c_source(raster.scalar(reserved[y])).encode(),
             raster.c_source(raster.lookup(y)).encode()) for y in fresh[:TASKS]]


def schedule(label, n, rounds):
    for turn in range(rounds):
        for i in bench.order(label, turn, -1, range(n)):
            for name in bench.order(label, turn, i, METHODS):
                yield turn, i, name


def code():
    return {**writers.provenance(), **{k: learn.digest((learn.HERE/k).read_bytes()) for k in
                                     ("TINY.md", "tiny.py", "validate.py", "results/channel.zlib")}}


def build(path, name, task, sample):
    y, source, table = task
    if name not in ("tiny", "tiny_table"):
        return writers.sample(name, path, (y, source), sample)
    start = perf_counter_ns()
    proc = bench.step(["tcc", "-static", "-nostdlib", path.parent/"entry.o", "-o", path, "-x", "c", "-"],
                      source if name == "tiny" else table, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    require(not proc.stdout and not proc.stderr, "compiler diagnostics")
    written = perf_counter_ns()
    data = path.read_bytes()
    run = bench.step([path], sample, capture_output=True)
    require(not run.stderr and run.stdout == sample.translate(y), "incorrect TinyCC pixels")
    end = perf_counter_ns()
    return {"create": written-start, "validate": end-written, "decision": None,
            "fallback": False, "bytes": len(data), "file": learn.digest(data)}


def collect(root, smoke):
    require(smoke or not RAW.exists(), "use retained timings")
    compiler = shutil.which("tcc")
    require(compiler and learn.digest(Path(compiler).read_bytes()) == TCC, "different TinyCC binary")
    require(brain.build() == brain.PROGRAM.read_bytes() and join.build() == join.PROGRAM.read_bytes()
            and factory.IMAGE == validate.FACTORY.read_bytes(), "different writer")
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    if not smoke:
        for path in Path("/proc").glob("[0-9]*/comm"):
            try:
                require(not path.read_text().startswith("qemu-system"), "kernel guest active")
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                pass
    cohort = tasks()[:2 if smoke else TASKS]
    bench.step(["gcc", "-c", learn.HERE/"baseline/entry.S", "-o", root/"entry.o"])
    frame = zlib.decompress(validate.FRAME.read_bytes())
    sample, big = DOMAIN*17+frame, frame*8
    for name in METHODS:
        build(root/("warm-"+name), name, cohort[0], sample)
    created, times, final = [], [], {}
    for turn, i, name in schedule("tiny-create", len(cohort), 1 if smoke else ROUNDS):
        app = root/f"candidate-{name}-{i}-{turn}"
        record = build(app, name, cohort[i], sample)
        created.append({"turn": turn, "task": i, "method": name, **record})
        final[i, name] = app
        if len(created) % (len(cohort)*len(METHODS)) == 0:
            print("Verified", len(created), "builds", flush=True)
    (root/"frame").write_bytes(big)
    for turn, i, name in schedule("tiny-run", len(cohort), 1 if smoke else RUNS):
        with (root/"frame").open("rb") as stream, (root/"output").open("wb") as dest:
            start = perf_counter_ns()
            bench.step([final[i, name]], stdin=stream, stdout=dest, stderr=subprocess.PIPE)
            t = perf_counter_ns()-start
        require((root/"output").read_bytes() == big.translate(cohort[i][0]), "incorrect full output")
        times.append({"turn": turn, "task": i, "method": name, "elapsed": t})
        if len(times) % (len(cohort)*len(METHODS)) == 0:
            print("Verified", len(times), "stream runs", flush=True)
    return {"environment": {"cpu": cpu, "tiny_sha256": TCC, "arch": platform.machine(),
                            "cpu_model": next(s.split(":", 1)[1].strip() for s in
                                Path("/proc/cpuinfo").read_text().splitlines() if s.startswith("model name")),
                            "python": platform.python_version(), "entry_sha256": learn.digest(
                                (root/"entry.o").read_bytes()), "compiler_version": subprocess.check_output(
                                ["tcc", "-v"], stderr=subprocess.STDOUT, text=True).strip()},
            "cases": [learn.digest(row[0]) for row in cohort], "code": code(),
            "check_size": len(sample), "run_size": len(big), "created": created, "runs": times}


def summarize(raw):
    require(raw["cases"] == [learn.digest(row[0]) for row in tasks()] and raw["code"] == code() and
            raw["environment"]["tiny_sha256"] == TCC and raw["check_size"] == 437552 and
            raw["run_size"] == 3465600, "invalid cohort or measurements")
    records = raw["created"]
    for label, group, rounds in (("tiny-create", records, ROUNDS), ("tiny-run", raw["runs"], RUNS)):
        require([(r["turn"], r["task"], r["method"]) for r in group] == list(schedule(label, TASKS, rounds)),
                "incomplete or reordered measurements")
    times = {(r["turn"], r["task"], r["method"]): r for r in records}
    for i in range(TASKS):
        for name in METHODS:
            group = [times[t, i, name] for t in range(ROUNDS)]
            require(len({(r["bytes"], r["file"], r["fallback"]) for r in group}) == 1,
                    "inconsistent build across repetitions")
            for item in group:
                require(min(item["create"], item["validate"], item["bytes"]) > 0, "invalid timing")
                if name == "learned":
                    require(0 < item["decision"] <= item["create"], "unrecorded neural decision")
                    if item["fallback"]:
                        require(item["file"] == times[item["turn"], i, "join"]["file"], "incorrect fallback")
                else:
                    require(not item["fallback"] and item["decision"] is None, "wrong method")
    require(min(r["elapsed"] for r in raw["runs"]) > 0, "nonpositive run")
    def ms(row, stage):
        return (row["create"]+(row["validate"] if stage == "total" else 0))/1e6
    summaries, paired = {}, {}
    for name in METHODS:
        group = [r for r in records if r["method"] == name]
        summaries[name] = {"median_bytes": median(r["bytes"] for r in group),
                           "create_ms": bench.stats(ms(r, "create") for r in group),
                           "total_ms": bench.stats(ms(r, "total") for r in group),
                           "run_ms": bench.stats(r["elapsed"]/1e6 for r in raw["runs"] if r["method"] == name)}
    boot = np.random.Generator(np.random.PCG64(14283)).integers(0, TASKS, (10000, TASKS))
    for a, b in PAIRS:
        profile = {}
        for k in ("create", "total"):
            ratio = np.array([median(ms(times[t, i, b], k)/ms(times[t, i, a], k) for t in range(ROUNDS))
                              for i in range(TASKS)])
            distribution = np.median(ratio[boot], axis=1)
            profile[k] = {"median_ratio": round(float(np.median(ratio)), 6),
                          "interval": np.quantile(distribution, [.025, .975]).round(6).tolist(),
                          "faster": int(sum(ratio > 1)), "tied": int(sum(ratio == 1)),
                          "slower": int(sum(ratio < 1))}
        paired[a+"_vs_"+b] = profile
    return {"methods": summaries, "pairs": paired, "tasks": TASKS, "creations": len(records),
            "stream_runs": len(raw["runs"]), "neural_tasks": sum(not times[0, i, "learned"]["fallback"]
                                                               for i in range(TASKS)),
            "primary_pass": paired["learned_vs_tiny"]["total"]["interval"][0] > 1}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["smoke", "record", "verify"])
    action = parser.parse_args().action
    if action != "verify":
        with TemporaryDirectory() as tmp:
            observed = collect(Path(tmp), action == "smoke")
        if action == "smoke":
            raise SystemExit
        learn.publish(RAW, observed)
    report = summarize(json.loads(RAW.read_bytes()))
    learn.publish(REPORT, report, action == "verify")
    print(report["primary_pass"], report["pairs"]["learned_vs_tiny"])
