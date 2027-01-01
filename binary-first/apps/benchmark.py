"""Paired host timings. No subject program is compiled on its model path."""
from argparse import ArgumentParser
from dataclasses import dataclass
from functools import partial
from itertools import islice
import json
import os
from pathlib import Path
import platform
from random import Random
import shutil
import signal
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns as clock

import certify
import chain
import chain_eval
from chain_cases import panel, REAL, table
from chain_truth import oracle
from chain_writer import MODEL
from datasets import corpus
from evidence import keep
from language import DEFAULTS, ROOT, WRITER, choices, command, name, require
from oracles import expected
import readback
import pipe_source
from support import cc_command, h, hashes, store

SEED = 2742948
WARM = 1
ROUNDS = 9
PLAN = ROOT/"timing/schedule.json"
TARGET = ROOT/"timing/host.json.gz"
FIXED = ("find", "sort", "http", "png")
PIPE_IDS = (0, 32, 17, 161, 10, 42, 3, 35, 4, 44, 21, 45, 6, 46, 7, 47)
SOURCES = ("benchmark.py", "timing/PLAN.md", "certify.py", "chain.py", "chain_eval.py",
           "chain_cases.py", "chain_truth.py", "pipe_source.py", "readback.py", "oracles.py",
           "proof-apps", "proof-pipe", "datasets.py", "support.py", "evidence.py", "chains.json",
           "inputs/manifest.json", "inputs/tables.json", "predictions.json", "training.json",
           "chain_training.json", "validation.json", "chain_recovery.json",
           *(str(s.relative_to(ROOT)) for s in sorted((ROOT/"source").glob("*.inc"))))
DIRECT = "model"
COMPILE = ("gcc", "tcc")
LOWER = ("ready", "encoder")
TOOLS = (DIRECT, *COMPILE, *LOWER)


@dataclass
class Case:
    key: str
    group: str
    writer: Path
    prompt: bytes
    raw: bytes
    encoder: object
    source: bytes
    data: bytes
    answer: bytes
    standard: tuple = ()

    def describe(self):
        record = {"group": self.group, "prompt": self.prompt.decode(), "writer": self.writer.name,
                  "standard": list(self.standard), "variants": list(self.variants())}
        for k in ("raw", "source", "data", "answer"):
            v = getattr(self, k)
            record[k] = [len(v), h(v)]
        return record

    def variants(self):
        if self.group == "gate":
            return (DIRECT, *LOWER)
        return TOOLS + (("utility",) if self.standard else ())


def fixed(k, bits, data, large=False):
    literal = DEFAULTS[k][1]
    text = command(k, bits, literal)
    raw = certify.generate(k, bits, literal)
    encoder = partial(certify.label, k, bits, literal)
    other = []
    mode = name(k, bits)
    if k != "gate":
        code, reply = expected(k, bits, data, literal)
        require(not code, mode)
        if k == "find" and not bits[2]:
            other = ["grep", "-aF"] + (["-c"] if bits[0] else []) + (["-v"] if bits[1] else [])
            other += (["-i"] if bits[3] else [])+["--", literal.decode()]
        if k == "sort" and not bits[2]:
            other = ["sort", "-n", "--parallel=1"]+(["-r"] if bits[0] else [])+(["-u"] if bits[1] else [])
    else:
        reply = b""
    return Case("large-"+k if large else mode, "large" if large else k, WRITER, text,
                raw, encoder, readback.source(raw), data, reply, tuple(other))


def pipeline(key, group, spec, data, other=()):
    raw = chain_eval.generate(spec)
    (code, answer), _ = oracle(spec, data)
    require(not code, "TSV input")
    return Case(key, group, MODEL, chain.prompt(*spec), raw, partial(chain.label, *spec),
                pipe_source.source(raw), data, answer, tuple(other))


def cases():
    data = corpus()
    for k in (*FIXED, "gate"):
        for bits in choices(1):
            yield fixed(k, bits, data.get(k, b""))
    symbols = table("symbols")
    for i, _, spec, _ in islice(panel(), max(PIPE_IDS)+1):
        if i in PIPE_IDS:
            require(spec[0] == 2, "not a numeric column")
            yield pipeline(f"pipe-{i}", "pipe", spec, symbols)
    scripts = {"symbols": '$2>=128{print int(($2+63)/64)"\\t"$0}',
               "requests": '$1>=400 && $1<500{n++}END{print n+0}'}
    for key, spec in REAL.items():
        yield pipeline(key, "reports", spec, table(key), ("awk", "-F", r"\t", scripts[key]))
    for k in FIXED:
        if k == "png":
            _, size, depth, rgb = data[k].split(b"\n", 3)
            w, z = map(int, size.split())
            row = w*3
            mosaic = b"".join(rgb[j:j+row]*3 for j in range(0, len(rgb), row))*3
            big = f"P6\n{3*w} {3*z}\n".encode()+depth+b"\n"+mosaic
        else:
            big = data[k]*(16 if k == "sort" else 8)
        yield fixed(k, DEFAULTS[k][0], big, large=True)
    yield pipeline("large-symbols", "large", REAL["symbols"], symbols*3,
                   ("awk", "-F", r"\t", scripts["symbols"]))


def schedule(records):
    rng = Random(SEED)
    for r in range(WARM+ROUNDS):
        keys = sorted(records)
        rng.shuffle(keys)
        for key in keys:
            sequence = list(records[key]["variants"])
            rng.shuffle(sequence)
            for technique in sequence:
                yield r, key, technique


def register(panel):
    spec = dict(seed=SEED, warm=WARM, rounds=ROUNDS, sources=hashes(*SOURCES),
                cases={k: case.describe() for k, case in panel.items()})
    store(PLAN, spec, True)
    print("Locked", len(panel), "cases", h(PLAN.read_bytes()))


def plan():
    data = json.loads(PLAN.read_bytes())
    require(data["sources"] == hashes(*SOURCES) and data["seed"] == SEED, "changed timing code")
    return data


def metadata():
    tools = {}
    for key in ("gcc", "tcc", "grep", "sort", "awk"):
        path = Path(shutil.which(key))
        flag = {"tcc": "-v", "awk": "-Wversion"}.get(key, "--version")
        version = subprocess.check_output([path, flag], stderr=subprocess.STDOUT, text=True).splitlines()[0]
        tools[key] = dict(version=version, hash=h(path.read_bytes()))
    return dict(tools=tools, system=platform.system(), host_release=platform.release(),
                cpu=sorted(os.sched_getaffinity(0)), machine=platform.machine(), python=platform.python_version(),
                cpu_model=next(s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                               if s.startswith("model name")))


def trial(case, how, tmp, input_file):
    path = tmp/"new"
    dest = tmp/"result"
    worker = case.group != "gate"
    cmd = cc_command(how, path) if how in COMPILE else None
    text = case.prompt+b"\n"
    env = {"LC_ALL": "C", "PATH": os.defpath}
    if how == "utility":
        args = list(case.standard)
        args[0] = shutil.which(args[0])
    else:
        args = [path]
    t0 = clock()
    if how in LOWER:
        data = case.raw if how == "ready" else case.encoder()
        with path.open("xb") as out:
            out.write(data)
            if worker:
                os.fchmod(out.fileno(), 0o700)
    elif how == DIRECT:
        with path.open("xb") as out:
            p = subprocess.run([case.writer], input=text, stdout=out, stderr=subprocess.PIPE, env={})
            if worker:
                os.fchmod(out.fileno(), 0o700)
    elif how in COMPILE:
        p = subprocess.run(cmd, input=case.source, capture_output=True)
    else:
        require(how == "utility", "bad arm")
    t1 = clock()
    if how == DIRECT or how in COMPILE:
        require(p.returncode == 0 and not p.stderr, ("creation", case.key, how, p.stderr[:512]))
    if how == DIRECT or how in LOWER:
        raw = path.read_bytes()
        require(raw == case.raw, "non-identical direct output")
        # Require full recognition before executing the generated program.
        decoder = pipe_source if case.writer == MODEL else readback
        decoder.decode(raw)
    run, first, size = None, None, None
    if worker and how not in LOWER:
        t2 = clock()
        with input_file.open("rb") as src, dest.open("xb") as dst:
            result = subprocess.run(args, stdin=src, stdout=dst, stderr=subprocess.PIPE, env=env)
        t3 = clock()
        require(result.returncode == 0 and not result.stderr and dest.read_bytes() == case.answer,
                (case.key, how, result.returncode, result.stderr[:256]))
        first = clock()-t0
        run = t3-t2
        dest.unlink()
    if how != "utility":
        size = path.stat().st_size
        path.unlink()
    return [t1-t0 if how != "utility" else None, run, first, size]


def collect(panel, target):
    spec = plan()
    require({k: case.describe() for k, case in panel.items()} == spec["cases"], "different cases")
    info = metadata()
    rows = []
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        print("Tempfs", subprocess.check_output(["stat", "-f", "-c", "%T", tmp], text=True).strip(), flush=True)
        require(subprocess.check_output(["stat", "-f", "-c", "%T", tmp]).strip() == b"tmpfs",
                "use an executable tmpfs for this study")
        prev = None
        for r, key, how in schedule(spec["cases"]):
            case = panel[key]
            if (r, key) != prev:
                if prev is None or r != prev[0]:
                    print("Round", r, "of", WARM+ROUNDS-1, flush=True)
                (tmp/"input").write_bytes(case.data)
                prev = r, key
            signal.alarm(90)
            result = trial(case, how, tmp, tmp/"input")
            signal.alarm(0)
            rows.append([r, key, how, *result])
    keep(target, dict(plan=h(PLAN.read_bytes()), platform=info, rows=rows), True)
    print("Checked", len(rows), "trials", flush=True)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("register", "collect", "fixtures"))
    cli.add_argument("--target", type=Path, default=TARGET)
    cli.add_argument("--cpu", type=int)
    args = cli.parse_args()
    available = os.sched_getaffinity(0)
    os.sched_setaffinity(0, {args.cpu if args.cpu is not None else max(available)})
    records = {case.key: case for case in cases()}
    require(len(records) == 103, "study size")
    if args.action == "register":
        register(records)
    elif args.action == "fixtures":
        require({k: c.describe() for k, c in records.items()} == plan()["cases"], "plan differs")
        print("Verified", len(records), "inputs, references and expected files")
    else:
        require(not args.target.exists(), "choose a new path")
        collect(records, args.target)


if __name__ == "__main__":
    main()
