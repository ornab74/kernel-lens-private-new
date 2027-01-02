"""Execute every table workload and preserve the paired times, after model freeze."""
from argparse import ArgumentParser
from itertools import islice
import json
import os
from pathlib import Path
from random import Random
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns as clock

from benchmark import PIPE_IDS, metadata
from chain import prompt
from chain_cases import REAL, panel, table
from evidence import keep
from language import POLICY, ROOT, require
from support import binary, build, cc_command, h, hardened, hashes, store
from wide_data import QUERIES as REPORTS, fixture
from wide_validate import write
import wide_reader
from .data import HOME, QUERIES, data
from .panel import predict, expected
from .reader import request, source

PLAN = HOME/"schedule.json"
TIMES = HOME/"host.json.gz"
WARM, ROUNDS, SEED = 3, 24, 317851
METHODS = ("third", "gcc", "native_gcc", "tcc")
SOURCES = ("table/bench.py", "table/results.py", "table/data.py", "table/data.json", "table/TIMING.md",
           "table/panel.py", "table/reader.py", "table/verification.json", "table/proof-table",
           "wide/schedule.json", "wide/proof-pipe", "wide_reader.py", "wide_validate.py", "wide_data.py",
           "benchmark.py", "chain_cases.py", "chain_truth.py", "support.py", "evidence.py")


def cases():
    symbols = table("symbols")
    for i, _, spec, _ in islice(panel(), max(PIPE_IDS)+1):
        if i in PIPE_IDS:
            yield "pipe-"+str(i), "primary", spec, symbols
    for name, spec in REAL.items():
        yield name, "reports", spec, table(name)
    yield "large-symbols", "reports", REAL["symbols"], symbols*3
    for name, spec in REPORTS.items():
        yield "fresh-"+name, "reports", spec, fixture(name)
    big, http = data(), table("requests")
    for name, spec in QUERIES.items():
        group = "broad" if name.startswith("broad-") else "aggregate"
        yield name, group, spec, http if name.startswith("http-") else big


def measurements():
    prior = json.loads((ROOT/"wide/schedule.json").read_bytes())["cases"]
    for key, group, spec, raw in cases():
        third, text = predict(spec), prompt(*spec)
        require(request(third) == text, "readback")
        c = source(third)
        rc, answer = expected(spec, raw)
        require(rc == 0, "expected success "+key)
        doc = dict(group=group, prompt=text.decode(), image=h(third), source=h(c),
                   input=h(raw), output=h(answer), bytes=len(raw), result_bytes=len(answer))
        files = {"third": third}
        if group != "aggregate":
            old = write(text)
            files["second"] = old
            require(wide_reader.source(old).split(b"\n", 1)[1] == c.split(b"\n", 1)[1] and
                    old[POLICY:POLICY+120] == third[POLICY:POLICY+120], "changed semantics or policy")
            doc.update(second=h(old))
        if group in ("primary", "reports"):
            before = prior[key]
            require((before["prompt"], before["input"], before["answer"], before["revised"]) ==
                    (text.decode(), h(raw), h(answer), doc["second"]), "previous panel differs")
        yield key, files, raw, answer, c, doc


def methods(doc):
    return METHODS+(("second",) if "second" in doc else ())


def order(index):
    rng = Random(SEED)
    keys = sorted(index)
    for i in range(WARM+ROUNDS):
        for key in rng.sample(keys, len(keys)):
            names = methods(index[key])
            for method in rng.sample(names, len(names)):
                yield i, key, method


def register():
    index = {k: row for k, *_, row in measurements()}
    require(len(index) == 31 and sum("second" in x for x in index.values()) == 25, "cohorts")
    schedule = list(order(index))
    require(len(schedule) == 4023, "schedule")
    store(PLAN, dict(sources=hashes(*SOURCES), cases=index, seed=SEED, rounds=ROUNDS, warm=WARM,
                     order=h(json.dumps(schedule).encode())), True)
    print(len(index), "workloads", len(schedule), "scheduled trials", h(PLAN.read_bytes()))


def plan():
    result = json.loads(PLAN.read_bytes())
    require(result["sources"] == hashes(*SOURCES) and
            result["order"] == h(json.dumps(list(order(result["cases"]))).encode()), "protocol changed")
    return result


def prepare(tmp, index):
    answers = {}
    for key, files, raw, answer, c, row in measurements():
        require(row == index[key], "workload drift")
        d = tmp/key
        d.mkdir()
        (d/"input").write_bytes(raw)
        answers[key] = answer
        for exe, b in files.items():
            binary(d/exe, b)
        for cc in ("gcc", "tcc"):
            build(cc, d/cc, c)
        command = cc_command("gcc", d/"native_gcc")
        j = command.index("-O2")
        command[j:j+1] = ["-O3", "-march=native"]
        p = subprocess.run(command, input=c, capture_output=True, timeout=30)
        require(p.returncode == 0 and not p.stderr, ("native GCC", key, p.stderr[:500]))
        for m in methods(row):
            require(hardened(d/m), ("confinement", key, m))
    require(set(answers) == set(index), "incomplete case preparation")
    return answers


def collect(path, cpu):
    index = plan()["cases"]
    require(not path.exists(), "use a new path")
    os.sched_setaffinity(0, {cpu if cpu is not None else max(os.sched_getaffinity(0))})
    meta = metadata()
    env = {"LC_ALL": "C", "PATH": os.defpath}
    with TemporaryDirectory() as d:
        tmp = Path(d)
        require(subprocess.check_output(["stat", "-f", "-c", "%T", tmp]).strip() == b"tmpfs", "tmpfs")
        answers = prepare(tmp, index)
        targets = {(k, m): h((tmp/k/m).read_bytes()) for k in index for m in methods(index[k])}
        output = tmp/"result"
        last, trials = None, []
        for r, k, m in order(index):
            if r != last:
                print("Round", r, flush=True)
                last = r
            exe, inp = tmp/k/m, tmp/k/"input"
            t0 = clock()
            with inp.open("rb") as src, output.open("xb") as dst:
                process = subprocess.run([exe], stdin=src, stdout=dst, stderr=subprocess.PIPE, env=env)
            ns = clock()-t0
            require(process.returncode == 0 and not process.stderr and output.read_bytes() == answers[k],
                    ("result mismatch", r, k, m))
            trials.append([r, k, m, ns])
            output.unlink()
        keep(path, dict(schedule=h(PLAN.read_bytes()), environment=meta, observations=trials,
                        images={k: {m: targets[k, m] for m in methods(index[k])} for k in index}), True)
    print("Checked", len(trials), "program outputs")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("register", "collect"))
    cli.add_argument("--path", type=Path, default=TIMES)
    cli.add_argument("--cpu", type=int)
    args = cli.parse_args()
    if args.action == "register":
        register()
    else:
        collect(args.path, args.cpu)
