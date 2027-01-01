"""Measure recipe builds, behavior synthesis and native execution on matched tasks."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import zlib

import numpy as np

import backward
import factory
import learn
from pixels import DOMAIN, OPS, catalog, require
import proof
import raster
import validate


HERE = Path(__file__).resolve().parent
SEED = "proof/benchmark/v1"
RECIPE = ("scalar", "vector", "cli", "gcc0", "gcc2")
RESPONSE = ("neural", "exact", "library", "lookup", "factory")
KINDS = (*RECIPE, *RESPONSE)
RUN = ("scalar", "vector", "lookup", "gcc2")
RATIOS = [(name, gcc) for gcc in ("gcc0", "gcc2") for name in RECIPE[:3]]+[("neural", "exact")]
FLAGS = ["-fno-pie", "-ffreestanding", "-fno-stack-protector", "-fno-asynchronous-unwind-tables",
         "-static", "-nostdlib", "-Wl,--build-id=none"]
ROUNDS = 5
RUNS = 3


def order(stage, turn, task, names):
    def key(name):
        return sha256(f"{SEED}/{stage}/{turn}/{task}/{name}".encode()).digest()
    return sorted(names, key=key)


def selected():
    test = learn.split()[1]
    return [(y, test[y]) for y in validate.sample(test)]


def code():
    files = ["TIMING.md", "bench.py", "baseline/entry.S", "proof.py", "backward.py", "learn.py",
             "raster.py", "pixels.py", "factory.py", "proof-factory", "validate.py",
             "results/model.f32", "results/channel.zlib"]
    return {name: learn.digest((HERE/name).read_bytes()) for name in files}


def step(cmd, data=None, **kwargs):
    return subprocess.run(cmd, input=data, check=True, timeout=30, **kwargs)


def materialize(name, folder, spec, y, source, path, db, params, library):
    if name in ("scalar", "vector"):
        proof.write_new(path, getattr(raster, name)(spec), executable=True)
    elif name in ("gcc0", "gcc2"):
        step(["gcc", "-O"+name[-1], *FLAGS, folder/"entry.o", "-x", "c", "-", "-o", path], source)
    elif name == "cli":
        step([sys.executable, "-B", HERE/"proof.py", "--ops", *(OPS[i].name for i in spec),
              "--backend", "scalar", "--output", path], stdout=subprocess.DEVNULL)
    elif name == "factory":
        with path.open("xb") as stream:
            step([validate.FACTORY], y, stdout=stream)
            os.fchmod(stream.fileno(), 0o755)
    elif name == "lookup":
        proof.write_new(path, raster.lookup(y), executable=True)
    else:
        if name == "library":
            found = library[y]
        else:
            rank = learn.predict(params, [y])[0] if name == "neural" else None
            found, _, _ = db.solve(y, rank)
            require(found is not None, "synthesis missed target")
        proof.write_new(path, raster.vector(found), executable=True)


def sample(folder, name, pair, path, test, prepared):
    spec, y, source = pair
    start = perf_counter_ns()
    materialize(name, folder, spec, y, source, path, *prepared)
    generated = perf_counter_ns()
    image = path.read_bytes()
    if name not in ("gcc0", "gcc2"):
        require(raster.lift(image)[2] == y, "incorrect compiled behavior")
    run = step([path], test, capture_output=True)
    require(run.stdout == test.translate(y) and not run.stderr, "validation failed")
    elapsed = perf_counter_ns()
    return {"build_ns": generated-start, "verify_ns": elapsed-generated, "bytes": len(image),
            "sha256": learn.digest(image)}


def collect(folder, smoke=False):
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    require(all(os.environ.get(name) == "1" for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")),
            "set OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1")
    if not smoke:
        for proc in Path("/proc").glob("[0-9]*/comm"):
            try:
                require(not proc.read_text().startswith("qemu-system"), "kernel guests still running")
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
    require(validate.FACTORY.read_bytes() == factory.IMAGE, "incorrect native table writer")
    work = {"cpu": cpu, "python": platform.python_version(), "numpy": np.__version__,
            "arch": platform.machine(), "gcc_version": subprocess.check_output(
                ["gcc", "--version"], text=True).splitlines()[0],
            "gcc_sha256": learn.digest(Path(shutil.which("gcc")).read_bytes()), "flags": FLAGS,
            "cpu_name": next(s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text()
                             .splitlines() if s.startswith("model name"))}
    start = perf_counter_ns()
    step(["gcc", "-c", HERE/"baseline/entry.S", "-o", folder/"entry.o"])
    entry = perf_counter_ns()
    params, _ = learn.load()
    loaded = perf_counter_ns()
    db = backward.index()
    partial = perf_counter_ns()
    library = catalog(4)
    full = perf_counter_ns()
    work["setup_ns"] = {"assemble_entry": entry-start, "load_model": loaded-entry,
                        "index_through_two": partial-loaded, "expand_to_four": full-partial}
    tasks = [(seq, y, raster.c_source(raster.scalar(seq)).encode()) for y, seq in selected()]
    if smoke:
        tasks = tasks[:2]
    frame = zlib.decompress(validate.FRAME.read_bytes())
    test, large = DOMAIN*17+frame, frame*8
    prepared = (db, params, library)
    for name in KINDS:
        sample(folder, name, tasks[0], folder/("warm-"+name), test, prepared)
    builds, runs, bulk, latest = [], [], [], {}
    for turn in range(1 if smoke else ROUNDS):
        for i in order("build", turn, -1, range(len(tasks))):
            for name in order("build", turn, i, KINDS):
                path = folder/f"app-{turn}-{i}-{name}"
                measured = sample(folder, name, tasks[i], path, test, prepared)
                builds.append({"turn": turn, "task": i, "name": name, **measured})
                latest[i, name] = path
        expected = b"".join(raster.lookup(y) for _, y, _ in tasks)
        data = b"".join(y for _, y, _ in tasks)
        start = perf_counter_ns()
        batch = step([validate.FACTORY], data, capture_output=True)
        duration = perf_counter_ns()-start
        require(batch.stdout == expected and not batch.stderr, "batch serialization mismatch")
        bulk.append(duration)
        print("Generation round", turn+1, "verified", flush=True)
    (folder/"input").write_bytes(large)
    for turn in range(1 if smoke else RUNS):
        for i in order("execute", turn, -1, range(len(tasks))):
            expected = large.translate(tasks[i][1])
            for name in order("execute", turn, i, RUN):
                with (folder/"input").open("rb") as stream, (folder/"output").open("wb") as out:
                    start = perf_counter_ns()
                    step([latest[i, name]], stdin=stream, stdout=out, stderr=subprocess.PIPE)
                    duration = perf_counter_ns()-start
                require((folder/"output").read_bytes() == expected, "throughput replay failed")
                runs.append({"turn": turn, "task": i, "name": name, "duration_ns": duration})
        print("Execution round", turn+1, "verified", flush=True)
    return {"environment": work, "sources": code(), "tasks": [learn.digest(y) for _, y, _ in tasks],
            "validation_bytes": len(test), "run_bytes": len(large), "builds": builds,
            "throughput": runs, "factory_batch_ns": bulk}


def stats(times):
    seq = sorted(times)
    return {"median": round(median(seq), 6), "p95": round(seq[(95*len(seq)+99)//100-1], 6)}


def summarize(raw):
    tasks = selected()
    require(raw["sources"] == code() and raw["tasks"] == [learn.digest(y) for y, _ in tasks],
            "changed timing cohort")
    require(len(raw["factory_batch_ns"]) == ROUNDS and min(raw["factory_batch_ns"]) > 0
            and raw["validation_bytes"] == 256*17+760*570 and raw["run_bytes"] == 8*760*570,
            "invalid benchmark sizes")
    for stage, key, turns, methods in (("build", "builds", ROUNDS, KINDS),
                                       ("execute", "throughput", RUNS, RUN)):
        schedule = [(j, i, m) for j in range(turns) for i in order(stage, j, -1, range(len(tasks)))
                    for m in order(stage, j, i, methods)]
        require(schedule == [(r["turn"], r["task"], r["name"]) for r in raw[key]],
                "order or coverage changed")
    by_method = {}
    for name in KINDS:
        rows = [r for r in raw["builds"] if r["name"] == name]
        require(all(min(row["build_ns"], row["verify_ns"], row["bytes"]) > 0 for row in rows),
                "nonpositive measurement")
        require(all(len({(r["sha256"], r["bytes"]) for r in rows if r["task"] == i}) == 1
                    for i in range(len(tasks))), "nonrepeatable generation")
        by_method[name] = {"build_ms": stats(r["build_ns"]/1e6 for r in rows),
                           "verify_ms": stats(r["verify_ns"]/1e6 for r in rows),
                           "total_ms": stats((r["build_ns"]+r["verify_ns"])/1e6 for r in rows),
                           "median_bytes": median(r["bytes"] for r in rows)}
    timeline = {(r["task"], r["turn"], r["name"]): r for r in raw["builds"]}
    paired = {}
    draw = np.random.Generator(np.random.PCG64(70421)).integers(0, len(tasks), (10_000, len(tasks)))
    for a, b in RATIOS:
        report = {}
        for total in (False, True):
            def elapsed(i, j, name):
                rec = timeline[i, j, name]
                return rec["build_ns"]+(rec["verify_ns"] if total else 0)
            ratios = np.array([median(elapsed(i, j, b)/elapsed(i, j, a) for j in range(ROUNDS))
                               for i in range(len(tasks))])
            estimates = np.sort(np.median(ratios[draw], axis=1))
            report["total" if total else "build"] = {
                "median_ratio": round(float(np.median(ratios)), 5),
                "interval_95": [round(float(estimates[i]), 5) for i in (249, 9749)]}
        paired[a+"_vs_"+b] = report
    throughput = {name: stats(r["duration_ns"]/1e6 for r in raw["throughput"] if r["name"] == name)
                  for name in RUN}
    return {"tasks": len(tasks), "measured_builds": len(raw["builds"]), "times": by_method,
            "paired": paired, "measured_executions": len(raw["throughput"]), "elapsed_ms": throughput,
            "factory_batch_ms": stats(t/1e6 for t in raw["factory_batch_ns"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("smoke", "record", "verify"))
    args = parser.parse_args()
    raw_file = learn.DATA/"timings.json"
    if args.action in ("smoke", "record"):
        require(not raw_file.exists() or args.action == "smoke", "timings already recorded")
        with TemporaryDirectory() as temp:
            measurements = collect(Path(temp), args.action == "smoke")
        if args.action == "smoke":
            print("All ten methods produced the expected pixels.")
            raise SystemExit
        learn.publish(raw_file, measurements)
    result = summarize(json.loads(raw_file.read_bytes()))
    learn.publish(learn.DATA/"speed.json", result, args.action == "verify")
    print(json.dumps(result["paired"], indent=2))
