"""Measure a single use of an executable created from words or a grayscale response."""

from argparse import ArgumentParser
import gzip
from hashlib import sha256
from itertools import islice
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import zlib

import numpy as np

import validate_lanes as check
from validate_lanes import HERE, LAB, WORDS, DOMAIN, WRITER, child, digest, lanes, require, review, words
import bench
from pixels import split


RAW = HERE/"observations.json.gz"
REPORT = HERE/"speed.json"
FRONTS = {"text": WORDS/"proof-words", "curve": LAB/"proof-join"}
METHODS = ("scalar", "pipe", "cached", "gcc")
SIZES = (4096, 65536, 437552, 3465600)
N, ROUNDS = 128, 5
TEST = DOMAIN+DOMAIN[:15]


def sources():
    evidence = json.loads(check.RESULT.read_bytes())
    require(not evidence["discrepancies"] and evidence["sources"] == check.sources(),
            "different correctness experiment")
    keys = ("TIMING.md", "measure.py", "evidence.json", "../lab/bench.py",
            "../lab/results/channel.zlib", "../lab/results/timings.json",
            "../lab/results/tiny-times.json", "../words/observations.json")
    return {k: digest((HERE/k).read_bytes()) for k in keys}


def inputs():
    old = json.loads((WORDS/"observations.json").read_bytes())["prompts"]
    text = [(p, words.control(steps)) for p, steps in
            islice((r for r in words.compositions() if len(r[1]) == 4), 2*N)]
    require(old == [p.decode() for p, _ in text[:N]], "different text split")
    used = set(json.loads((LAB/"results/timings.json").read_bytes())["tasks"])
    used.update(json.loads((LAB/"results/tiny-times.json").read_bytes())["cases"])
    fresh = [y for y in split()[1] if digest(y) not in used]
    require(len(fresh) == 15210-160 == 15210-len(used), "different curve split")
    fresh.sort(key=lambda y: sha256(b"proof-lanes-timing-v1/"+y).digest())
    cases = {"text":text[N:], "curve":[(y, y) for y in fresh[:N]]}
    require(len({y for group in cases.values() for _, y in group}) == 2*N, "duplicate function")
    return cases


def fixtures():
    frame = zlib.decompress((LAB/"results/channel.zlib").read_bytes())
    chunks = (DOMAIN*16, DOMAIN*256, DOMAIN*17+frame, frame*8)
    require(tuple(map(len, chunks)) == SIZES, "different fixtures")
    return dict(zip(SIZES, chunks))


def schedule(n=N, rounds=ROUNDS):
    for t in range(rounds):
        for key in bench.order("lanes-order", t, -1, range(n*len(FRONTS))):
            front = tuple(FRONTS)[key//n]
            for name in bench.order("lanes-method", t, key, METHODS):
                sizes = bench.order("lanes-size-"+name, t, key, SIZES)
                yield t, front, key%n, name, sizes


def prepare(front, request, y, scalar=None):
    if scalar is None:
        status, scalar = child(FRONTS[front], request)
        require(status == 0, "scalar process failed")
    steps, wide = review.decode(scalar)
    require(not wide and review.curve(steps) == y, "scalar preparation")
    vector = lanes.vector(scalar)
    return request, y, scalar, vector, review.source(vector).encode()


def pipeline(front, data, dest):
    p = subprocess.PIPE
    with subprocess.Popen([FRONTS[front]], stdin=p, stdout=p, stderr=p) as first:
        with subprocess.Popen([WRITER], stdin=first.stdout, stdout=dest, stderr=p) as second:
            first.stdout.close()
            first.stdout = None
            try:
                _, error1 = first.communicate(data, timeout=30)
                _, error2 = second.communicate(timeout=30)
            except BaseException:
                first.kill()
                second.kill()
                raise
            require(first.returncode == second.returncode == 0 and not error1 and not error2,
                    "invalid pipeline")


def create(front, name, path, task):
    request, y, scalar, vector, source = task
    start = perf_counter_ns()
    if name == "gcc":
        run = bench.step(["gcc", "-O2", *bench.FLAGS, path.parent/"entry.o", "-x", "c", "-",
                          "-o", path], source, capture_output=True)
        require(not run.stdout and not run.stderr, "compiler diagnostics")
    else:
        with path.open("xb") as f:
            if name == "pipe":
                pipeline(front, request, f)
            else:
                program, data = (FRONTS[front], request) if name == "scalar" else (WRITER, scalar)
                run = bench.step([program], data, stdout=f, stderr=subprocess.PIPE)
                require(not run.stderr, "writer diagnostics")
            os.fchmod(f.fileno(), 0o755)
    created = perf_counter_ns()
    blob = path.read_bytes()
    if name != "gcc":
        steps, wide = review.decode(blob)
        require(wide == (name != "scalar") and review.curve(steps) == y
                and blob == (vector if wide else scalar), "direct readback failed")
    proc = bench.step([path], TEST, capture_output=True)
    require(not proc.stderr and proc.stdout == TEST.translate(y), "invalid sample")
    end = perf_counter_ns()
    return {"create":created-start, "validate":end-created, "file":digest(blob), "bytes":len(blob)}


def run(path, chunks, sizes, y):
    out = path.parent/"output"
    elapsed = []
    for size in sizes:
        with (path.parent/str(size)).open("rb") as f, out.open("wb") as dest:
            start = perf_counter_ns()
            r = bench.step([path], stdin=f, stdout=dest, stderr=subprocess.PIPE)
            elapsed.append(perf_counter_ns()-start)
        require(not r.stderr and out.read_bytes() == chunks[size].translate(y), "incorrect stream")
    return elapsed


def idle():
    for path in Path("/proc").glob("[0-9]*/comm"):
        try:
            require(not path.read_text().startswith("qemu-system"), "active guest")
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            pass


def collect(root, smoke):
    require(smoke or not RAW.exists(), "use the recorded measurements")
    files = sources()
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    n, rounds = (2, 1) if smoke else (N, ROUNDS)
    if not smoke:
        idle()
        require(subprocess.check_output(["stat", "-f", "-c", "%T", root]).strip() == b"tmpfs",
                "use memory-backed temporary files")
    bench.step(["gcc", "-c", HERE/"entry.S", "-o", root/"entry.o"])
    tasks = {k:[prepare(k, *v) for v in rows[:n]] for k, rows in inputs().items()}
    chunks = fixtures()
    for size, data in chunks.items():
        (root/str(size)).write_bytes(data)
    for front in FRONTS:
        for name in METHODS:
            path = root/f"warm-{front}-{name}"
            create(front, name, path, tasks[front][0])
            run(path, chunks, SIZES, tasks[front][0][1])
    records = []
    for t, k, i, name, sizes in schedule(n, rounds):
        task = tasks[k][i]
        path = root/f"app-{t}-{k}-{i}-{name}"
        item = create(k, name, path, task)
        elapsed = run(path, chunks, sizes, task[1])
        records.append({"round":t, "front":k, "task":i, "method":name,
                        **item, "sizes":sizes, "elapsed":elapsed})
        if len(records) % (len(FRONTS)*n*len(METHODS)) == 0 and not smoke:
            idle()
            print("Verified", len(records), "builds and", len(records)*len(SIZES), "uses", flush=True)
    return {"cpu":cpu, "model":next(s.split(":",1)[1].strip() for s in
            Path("/proc/cpuinfo").read_text().splitlines() if s.startswith("model name")),
            "python":platform.python_version(), "arch":platform.machine(),
            "gcc":subprocess.check_output(["gcc", "--version"], text=True).splitlines()[0],
            "flags":["-O2", *bench.FLAGS], "entry":digest((root/"entry.o").read_bytes()),
            "sources":files, "requests":{k:[digest(r[0]) for r in rows] for k, rows in tasks.items()},
            "scalar":{k:[r[2].hex() for r in rows] for k, rows in tasks.items()},
            "fixtures":[digest(data) for data in chunks.values()], "test_size":len(TEST), "records":records}


def validate(raw):
    cohort = inputs()
    require(raw["sources"] == sources() and raw["test_size"] == len(TEST)
            and raw["flags"] == ["-O2", *bench.FLAGS]
            and raw["fixtures"] == [digest(v) for v in fixtures().values()]
            and raw["requests"] == {k:[digest(p) for p, y in rows] for k, rows in cohort.items()},
            "changed timing definitions")
    records = raw["records"]
    require([(r["round"], r["front"], r["task"], r["method"], r["sizes"]) for r in records]
            == list(schedule()), "incomplete or reordered trial")
    get = {(r["round"], r["front"], r["task"], r["method"]):r for r in records}
    for front, group in cohort.items():
        require(len(raw["scalar"][front]) == N, "missing scalar file")
        for i, (request, y) in enumerate(group):
            task = prepare(front, request, y, bytes.fromhex(raw["scalar"][front][i]))
            for name in METHODS:
                trials = [get[t, front, i, name] for t in range(ROUNDS)]
                require(len({(r["file"], r["bytes"]) for r in trials}) == 1, "different files")
                if name != "gcc":
                    expected = task[2 if name == "scalar" else 3]
                    require((trials[0]["file"], trials[0]["bytes"]) == (digest(expected), len(expected)),
                            "different writer output")
                for r in trials:
                    require(len(r["elapsed"]) == len(SIZES) and
                            all(type(t) is int and t > 0 for t in
                                [r["create"], r["validate"], r["bytes"], *r["elapsed"]]),
                            "missing or invalid times")
    return get


def duration(row, size, total=True):
    t = row["elapsed"][row["sizes"].index(size)] if size else 0
    return t+(row["create"]+row["validate"] if total else 0)


def summarize(data):
    get = validate(data)
    report = {"builds":len(get), "runs":len(get)*len(SIZES), "tasks":N*len(FRONTS),
              "tail_probability":0.05/16, "panels":{}}
    for j, front in enumerate(FRONTS):
        draws = np.random.Generator(np.random.PCG64(6431+j)).integers(0, N, (40000, N))
        times, ratios, passed = {}, {}, []
        for name in METHODS:
            rows = [get[t, front, i, name] for t in range(ROUNDS) for i in range(N)]
            times[name] = {"create_ms":bench.stats(r["create"]/1e6 for r in rows),
                           "validated_ms":bench.stats(duration(r,0)/1e6 for r in rows)}
            for key, total in (("run_ms", False), ("one_use_ms", True)):
                times[name][key] = {str(size):bench.stats(duration(r,size,total)/1e6 for r in rows)
                                    for size in SIZES}
        for size in SIZES:
            comparisons = {}
            for baseline in ("scalar", "cached", "gcc"):
                values = np.array([median(
                    duration(get[t, front, i, baseline], size)/duration(get[t, front, i, "pipe"], size)
                    for t in range(ROUNDS)) for i in range(N)])
                stats = {"median_ratio":round(float(np.median(values)), 6),
                         "faster":int(sum(values > 1)), "slower":int(sum(values < 1)),
                         "tied":int(sum(values == 1))}
                if baseline == "scalar":
                    boot = np.median(values[draws], axis=1)
                    limits = np.quantile(boot, [.05/16, 1-.05/16])
                    stats["interval"] = limits.round(6).tolist()
                    stats["pass"] = bool(limits[0] > 1)
                    passed.append(stats["pass"])
                comparisons[baseline] = stats
            ratios[str(size)] = comparisons
        threshold = next((size for i, size in enumerate(SIZES) if all(passed[i:])), None)
        report["panels"][front] = {"times":times, "paired_over_pipe":ratios, "first_size":threshold}
    return report


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["smoke", "record", "verify"])
    action = cli.parse_args().action
    if action != "verify":
        with TemporaryDirectory() as folder:
            raw = collect(Path(folder), action == "smoke")
        if action == "smoke":
            print(len(raw["records"]), "creations and", len(raw["records"])*len(SIZES), "stream runs passed")
            raise SystemExit
        with RAW.open("xb") as f:
            f.write(gzip.compress(json.dumps(raw, separators=(",", ":")).encode(), mtime=0))
    output = summarize(json.loads(gzip.decompress(RAW.read_bytes())))
    result = (json.dumps(output, indent=2)+"\n").encode()
    if action == "record":
        with REPORT.open("xb") as f:
            f.write(result)
    require(REPORT.read_bytes() == result, "different result")
    print("First qualifying sizes", {k:v["first_size"] for k,v in output["panels"].items()})
