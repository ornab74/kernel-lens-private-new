"""Paired, pinned measurements on the predeclared inputs. All observations are checked."""
from argparse import ArgumentParser
from dataclasses import dataclass
import gzip
from itertools import permutations
import json
import os
from pathlib import Path
import platform
from random import Random
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import get_clock_info, perf_counter_ns

from blocks import proposal
from check import build, run
import direct
from elf import services
from program import parse
from reader import decode, describe, sections
from recover import recover
from shared import ROOT, check, encode, filehash, read_program, record, save, sha
import writer
from .collect import ARCHIVE, HERE
from .evaluate import OUTPUT, PROGRAMS
from .fixtures import workload
from .references import ORACLES
from .tasks import TASKS

WARM, COUNT, SEED = 2, 24, 290181
BOOTSTRAP, BLOCK = 2000, 4
PAIRS = (("direct","teacher"), ("gcc","tcc"), ("direct","gcc","tcc"))
ORDER_NAMES = ("write", "build", "run")
SCHEDULE = HERE/"timing-plan.json"
RAW = HERE/"timings.json.gz"
TRACKS = ("assistant", "original", "paraphrase")
TIMES = ("parse", "predict", "image", "decode", "recover", "write_direct", "write_teacher",
         "build_gcc", "build_tcc", "run_direct", "run_gcc", "run_tcc")


def schedule(create=False):
    sources = """study/TIMING.md study/bench.py study/aggregate.py study/cases.json study/references.py
                 study/fixtures.py check.py blocks.py direct.py elf.py intervals.json weights.json writer.py
                 predict.py reader.py program.py proof.py recover.py lib/runtime.c lib/abi.json lib/service.bin""".split()
    spec = dict(seed=SEED, measured=COUNT, warmups=WARM, block=BLOCK, resamples=BOOTSTRAP, phases=PAIRS,
                timer_keys=TIMES, tracks=TRACKS, files={name:filehash(ROOT/name) for name in sources})
    record(SCHEDULE,encode(spec),create)
    return filehash(SCHEDULE)


def order(keys):
    rng = Random(SEED)
    choices = {}
    for key in sorted(keys):
        for phase, options in zip(ORDER_NAMES, PAIRS, strict=True):
            space = list(permutations(options))
            rows = space*(COUNT//len(space))
            rng.shuffle(rows)
            choices[key,phase] = [rng.choice(space) for _ in range(WARM)]+rows
    for r in range(-WARM,COUNT):
        sequence = sorted(keys)
        rng.shuffle(sequence)
        yield r, [(key, {phase:list(choices[key,phase][r+WARM]) for phase in ORDER_NAMES}) for key in sequence]


@dataclass
class Task:
    key: str
    track: str
    target: str
    text: str
    elf: bytes
    source: bytes
    transcript: Path | None = None

    def plan(self):
        return proposal(self.text) if self.transcript else parse(self.text)

    def meta(self):
        return dict(track=self.track, target=self.target, answer=sha(self.text.encode()),
                    transcript=filehash(self.transcript) if self.transcript else None, source=sha(self.source),
                    image=describe(self.elf), source_bytes=len(self.source))


def tasks():
    for name in TASKS:
        folder = ROOT/"examples"/name
        yield Task("assistant/"+name, "assistant", name, (HERE/"assisted"/(name+".ops")).read_text(),
                   read_program(folder/"app"), (folder/"recovered.c").read_bytes())
    results = json.loads((OUTPUT/"native.json").read_bytes())
    rebuilt = json.loads((OUTPUT/"rebuild.json").read_bytes())
    check(rebuilt["native"] == filehash(OUTPUT/"native.json"), "native/rebuild mismatch")
    for name, q in results["answers"].items():
        chosen = q["attempts"][-1]
        if q["group"] == "negative" or not chosen["solved"]:
            continue
        source = ARCHIVE/f"{name}-{chosen['step']}.json"
        text = json.loads(source.read_bytes())["model"]["text"]
        folder = PROGRAMS/name
        check(name in rebuilt["applications"], "missing rebuild")
        yield Task(q["group"]+"/"+q["target"], q["group"], q["target"], text, read_program(folder/"app"),
                   (folder/"recovered.c").read_bytes(), source)


def inputs():
    registry = json.loads((HERE/"cases.json").read_bytes())
    for name in TASKS:
        stdin = workload(name)
        expected = ORACLES[name](stdin)
        check(registry[name]["workload"] == dict(input=sha(stdin), expected=sha(expected), size=len(stdin),
                                                 length=len(expected), status=0), "workload drift "+name)
        yield name, (stdin,(0,expected))


def version(args):
    return subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=10, check=True).stdout.splitlines()[0]


def host(tmp):
    cpu = next(s.split(":",1)[-1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
               if s.startswith("model name"))
    fs = version(["stat","--file-system","--format=%T",str(tmp)])
    check(fs == "tmpfs", "time on an executable tmpfs, for instance TMPDIR=/dev/shm")
    return dict(cpu=cpu, machine=platform.machine(), linux=platform.release(), python=platform.python_version(),
                gcc=version(["gcc","--version"]), tcc=version(["tcc","-v"]),
                affinity=sorted(os.sched_getaffinity(0)), tmp=fs, resolution=get_clock_info("perf_counter").resolution)


def validated(task, emitter, dest):
    plan = task.plan()
    raw = emitter(plan)
    check(decode(raw) == plan, "wrong decoded action")
    save(dest, raw, True)
    check(read_program(dest) == raw, "file changed on disk")
    return raw


def measure_one(task, example, order, folder):
    times = {}

    def timed(name, method, *args, **kwargs):
        start = perf_counter_ns()
        result = method(*args, **kwargs)
        times[name] = perf_counter_ns()-start
        return result

    x, y = example
    plan = timed("parse", task.plan)
    text = timed("predict", direct.model().text, plan, services()[1]["addresses"])
    check(text == sections(task.elf)[1], "application text")
    check(timed("image", direct.image, plan) == task.elf, "native identity")
    check(timed("decode", decode, task.elf) == plan, "reader identity")
    check(timed("recover", recover, task.elf) == task.source, "recovery identity")
    for key in order["write"]:
        fn = direct.image if key == "direct" else writer.image
        check(timed("write_"+key, validated, task, fn, folder/key) == task.elf, "changed application")
    if task.transcript is not None:
        fresh = folder/"fresh"
        argv = [sys.executable,"-B","-S",str(ROOT/"proof.py"),"replay",str(task.transcript),str(fresh)]
        timed("python_replay", subprocess.run, argv, check=True, capture_output=True, timeout=30)
        check((fresh/"app").read_bytes() == task.elf and (fresh/"recovered.c").read_bytes() == task.source,
              "CLI differed")
    builds = {}
    for key in order["build"]:
        timed("build_"+key, build, key, task.source, folder/key)
        builds[key] = [filehash(folder/key), (folder/key).stat().st_size]
    for key in order["run"]:
        actual = timed("run_"+key, run, folder/key, x, 10)
        check(actual == y, f"{key} failed {task.key}")
    return dict(task=task.key, order=order, ns=times, builds=builds, output=sha(y[1]), status=y[0])


def collect(path):
    fingerprint = schedule()
    check(not path.exists(), "choose a new path for a new timing run")
    affinity = os.sched_getaffinity(0)
    os.sched_setaffinity(0,{max(affinity)})
    try:
        with TemporaryDirectory() as tmp:
            environment = host(tmp)
            jobs = {app.key:app for app in tasks()}
            cases = dict(inputs())
            meta = {k:app.meta() for k,app in jobs.items()}
            rows = []
            started = perf_counter_ns()
            for r, sequence in order(jobs):
                observations = []
                for key, ordering in sequence:
                    task = jobs[key]
                    with TemporaryDirectory(dir=tmp) as dest:
                        obs = measure_one(task, cases[task.target], ordering, Path(dest))
                    if r >= 0:
                        observations.append(obs)
                if r >= 0:
                    rows.append(observations)
                print("finished round", r, "programs", len(sequence), "seconds", round((perf_counter_ns()-started)/1e9,2),
                      flush=True)
            result = dict(schedule=fingerprint, tasks=meta, host=environment, observations=rows,
                          wall_ns=perf_counter_ns()-started)
            save(path,gzip.compress(encode(result),mtime=0))
    finally:
        os.sched_setaffinity(0,affinity)


def verify(path=RAW):
    result = json.loads(gzip.decompress(path.read_bytes()))
    check(result["schedule"] == schedule(), "unrecognized timing protocol")
    jobs = {app.key:app for app in tasks()}
    check(result["tasks"] == {k:app.meta() for k,app in jobs.items()}, "unrecognized benchmark programs")
    registry = json.loads((HERE/"cases.json").read_bytes())
    rounds = result["observations"]
    check(len(rounds) == COUNT and len(result["host"]["affinity"]) == 1, "incomplete timing run")
    for r, sequence in order(jobs):
        if r < 0:
            continue
        for (key, ordering), obs in zip(sequence, rounds[r], strict=True):
            app = jobs[key]
            check(key == obs["task"] and ordering == obs["order"], "changed measurement order")
            check(obs["status"] == 0 and obs["output"] == registry[app.target]["workload"]["expected"],
                  "incorrect observation")
            required = set(TIMES) | ({"python_replay"} if app.transcript is not None else set())
            check(required == set(obs["ns"]) and all(type(t) is int and t > 0 for t in obs["ns"].values()),
                  "invalid times")
            check(set(obs["builds"]) == {"gcc","tcc"} and
                  all(len(h) == 64 and size > 0 for h, size in obs["builds"].values()), "build record")
    return result


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("register", "collect", "verify"))
    cli.add_argument("--raw", type=Path, default=RAW)
    args = cli.parse_args()
    if args.action == "register":
        print(schedule(True))
    elif args.action == "collect":
        collect(args.raw)
    else:
        result = verify(args.raw)
        print(len(result["tasks"]), "tasks,", len(result["observations"]), "rounds")


if __name__ == "__main__":
    main()
