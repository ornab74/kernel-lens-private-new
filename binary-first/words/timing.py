"""Compare a short text request with prepared C from one pinned CPU."""

from argparse import ArgumentParser
from hashlib import sha256
from itertools import islice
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

import fit
from fit import HERE, WRITER, require
import readback
import validate_words as study
import bench
import tiny

RAW, REPORT = HERE/"observations.json", HERE/"speed.json"
METHODS = ("words", "tiny")
N = 128


def digest(data):
    return sha256(data).hexdigest()


def files():
    inputs = ("TIMING.md", "timing.py", "evidence.json", "../lab/bench.py", "../lab/tiny.py",
              "../lab/results/channel.zlib")
    evidence = json.loads(study.RESULT.read_bytes())
    require(not evidence["mismatches"] and
            all(digest((HERE/k).read_bytes()) == d for k, d in evidence["sources"].items()),
            "changed correctness experiment")
    return {name: digest((HERE/name).read_bytes()) for name in inputs}


def tasks():
    for prompt, steps in islice((a for a in study.compositions() if len(a[1]) == 4), N):
        elf = fit.image(b"".join(readback.body(*step) for step in steps))
        yield prompt, steps, study.control(steps), readback.source(elf).encode()


def schedule(label, n, rounds):
    for turn in range(rounds):
        for idx in bench.order(label, turn, -1, range(n)):
            for method in bench.order(label, turn, idx, METHODS):
                yield turn, idx, method


def create(method, path, task, test):
    prompt, steps, y, source = task
    if method == "tiny":
        item = tiny.build(path, method, (y, source, None), test)
        return {k: item[k] for k in ("create", "validate", "bytes", "file")}
    start = perf_counter_ns()
    with path.open("xb") as handle:
        r = bench.step([WRITER], prompt, stdout=handle, stderr=subprocess.PIPE)
        require(not r.stderr, "writer diagnostics")
        os.fchmod(handle.fileno(), 0o755)
    built = perf_counter_ns()
    data = path.read_bytes()
    require(readback.decode(data) == steps, "incorrect arithmetic")
    r = bench.step([path], test, capture_output=True)
    require(not r.stderr and r.stdout == test.translate(y), "incorrect output")
    end = perf_counter_ns()
    return {"create": built-start, "validate": end-built, "file": digest(data), "bytes": len(data)}


def perform(root, smoke):
    require(smoke or not RAW.exists(), "use the recorded data")
    sources = files()
    tcc = shutil.which("tcc")
    require(tcc and digest(Path(tcc).read_bytes()) == tiny.TCC, "unexpected compiler")
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    if not smoke:
        for path in Path("/proc").glob("[0-9]*/comm"):
            try:
                require(not path.read_text().startswith("qemu-system"), "active guest")
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                pass
    bench.step(["gcc", "-c", study.ROOT/"baseline/entry.S", "-o", root/"entry.o"])
    cohort = list(islice(tasks(), 2 if smoke else N))
    frame = zlib.decompress((study.ROOT/"results/channel.zlib").read_bytes())
    test, big = study.DOMAIN*17+frame, frame*8
    for method in METHODS:
        create(method, root/("warm-"+method), cohort[0], test)
    builds, runs, last = [], [], {}
    for t, i, k in schedule("words-create", len(cohort), 1 if smoke else 5):
        dest = root/f"image-{t}-{i}-{k}"
        item = create(k, dest, cohort[i], test)
        builds.append({"round": t, "task": i, "method": k, **item})
        last[i, k] = dest
    (root/"frames").write_bytes(big)
    for t, i, k in schedule("words-run", len(cohort), 1 if smoke else 3):
        with (root/"frames").open("rb") as f, (root/"output").open("wb") as out:
            start = perf_counter_ns()
            proc = bench.step([last[i, k]], stdin=f, stdout=out, stderr=subprocess.PIPE)
            elapsed = perf_counter_ns()-start
        require(not proc.stderr and (root/"output").read_bytes() == big.translate(cohort[i][2]),
                "wrong full stream")
        runs.append({"round": t, "task": i, "method": k, "elapsed": elapsed})
    return {"cpu": cpu, "cpu_model": next(s.split(":", 1)[1].strip() for s in
            Path("/proc/cpuinfo").read_text().splitlines() if s.startswith("model name")),
            "python": platform.python_version(), "tcc": tiny.TCC,
            "entry": digest((root/"entry.o").read_bytes()), "sources": sources,
            "test_bytes": len(test), "run_bytes": len(big),
            "prompts": [s[0].decode() for s in cohort], "builds": builds, "runs": runs}


def summarize(data):
    cohort = list(tasks())
    require(data["test_bytes"] == 437552 and data["run_bytes"] == 3465600 and data["tcc"] == tiny.TCC
            and data["prompts"] == [s[0].decode() for s in cohort] and data["sources"] == files(),
            "changed measurement definitions")
    builds, runs = data["builds"], data["runs"]
    for label, group, rounds in (("words-create", builds, 5), ("words-run", runs, 3)):
        require([(r["round"], r["task"], r["method"]) for r in group] == list(schedule(label, N, rounds)),
                "different timing schedule")
    require(min(r["elapsed"] for r in runs) > 0, "missing stream time")
    get = {(r["round"], r["task"], r["method"]): r for r in builds}
    for i, (prompt, steps, y, source) in enumerate(cohort):
        elf = fit.image(b"".join(readback.body(*step) for step in steps))
        require(get[0, i, "words"]["file"] == digest(elf), "different executable digest")
        for name in METHODS:
            group = [get[t, i, name] for t in range(5)]
            require(len({(r["bytes"], r["file"]) for r in group}) == 1 and
                    min(min(r["create"], r["validate"], r["bytes"]) for r in group) > 0,
                    "invalid or inconsistent creation")
    def cost(r, stage):
        return r["create"]+(r["validate"] if stage == "total" else 0)
    stats, pairs = {}, {}
    draws = np.random.Generator(np.random.PCG64(7214)).integers(0, N, (10000, N))
    for name in METHODS:
        stats[name] = {stage+"_ms": bench.stats(cost(r, stage)/1e6 for r in builds if r["method"] == name)
                       for stage in ("create", "total")}
        stats[name]["run_ms"] = bench.stats(r["elapsed"]/1e6 for r in runs if r["method"] == name)
    for stage in ("create", "total"):
        ratios = np.array([median(cost(get[t, i, "tiny"], stage)/cost(get[t, i, "words"], stage)
                                  for t in range(5)) for i in range(N)])
        boot = np.median(ratios[draws], axis=1)
        pairs[stage] = {"median_ratio": round(float(np.median(ratios)), 6),
                        "interval": np.quantile(boot, [.025, .975]).round(6).tolist(),
                        "faster": int(sum(ratios > 1)), "slower": int(sum(ratios < 1)),
                        "tied": int(sum(ratios == 1))}
    return {"tasks": len(cohort), "builds": len(builds), "full_runs": len(runs),
            "times": stats, "paired": pairs, "primary_pass": pairs["total"]["interval"][0] > 1}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["smoke", "record", "verify"])
    action = cli.parse_args().action
    if action != "verify":
        with TemporaryDirectory() as folder:
            observations = perform(Path(folder), action == "smoke")
        if action == "smoke":
            print(len(observations["builds"]), "builds and", len(observations["runs"]), "streams passed")
            raise SystemExit
        with RAW.open("x") as f:
            json.dump(observations, f, separators=(",", ":"))
            f.write("\n")
    report = summarize(json.loads(RAW.read_bytes()))
    content = (json.dumps(report, indent=2)+"\n").encode()
    if action == "record":
        with REPORT.open("xb") as f:
            f.write(content)
    require(REPORT.read_bytes() == content, "changed timing results")
    print(report["primary_pass"], report["paired"]["total"])
