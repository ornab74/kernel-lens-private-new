"""Lift native programs to C and compare each rebuild against the saved execution."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from certify import new_or_same
from chain import EXAMPLE, MAX_STEPS, OPERATIONS, OUTPUTS, prompt
from chain_cases import REAL, panel, table
from chain_eval import DEMO, RAW, generate
from chain_truth import oracle
from evidence import keep, load
from language import ROOT, require
from pipe_source import decode, source
from support import binary, build, check_process, h, hashes, hardened, store

SOURCES = ("chains.json", "pipe_source.py", "source/pipe.inc", "source/lines.inc",
           "source/runtime.inc", "chain_validate.py", "chain_eval.py", "chain_cases.py",
           "chain_truth.py", "support.py")
REPLAYS = ROOT/"chain_recovery.json.gz"


def check_one(task):
    item, row, compilers = task
    i, group, spec, data = item
    raw = generate(spec)
    require(row["id"] == i and group == row["group"] and h(raw) == row["elf"]
            and h(data) == row["input"] and h(prompt(*spec)) == row["prompt"], "wrong query")
    require(decode(raw) == spec, "incorrect lifted pipeline")
    c = source(raw)
    truth, visits = oracle(spec, data)
    require(visits == row["steps"] and h(truth[1]) == row["output"], "different reference")
    with TemporaryDirectory() as tmp:
        for cc in compilers:
            p = Path(tmp)/cc
            build(cc, p, c)
            check_process([p], data, truth, (i, cc))
    return h(c)


def extra(compilers, create):
    jobs = 0
    real = {}
    with TemporaryDirectory() as temp:
        d = Path(temp)
        for key in ["demo", *REAL]:
            data = (DEMO/"input.tsv").read_bytes() if key == "demo" else table(key)
            spec = EXAMPLE if key == "demo" else REAL[key]
            raw = generate(spec)
            require(decode(raw) == spec, "incorrect demo")
            c = source(raw)
            if key == "demo":
                new_or_same(DEMO/"recovered.c", c, create)
            truth, _ = oracle(spec, data)
            real[key] = dict(source=h(c), output=h(truth[1]), image=h(raw))
            if key in REAL:
                # External oracle on the two checked-in TSV datasets.
                script = ('$2>=128{print int(($2+63)/64)"\\t"$0}' if key == "symbols" else
                          '$1>=400 && $1<500{n++}END{print n+0}')
                check_process(["awk", "-F", "\t", script], data, truth, (key, "awk"))
            for impl in ("direct", *compilers):
                path = d/impl
                if impl == "direct":
                    binary(path, raw)
                else:
                    build(impl, path, c)
                require(hardened(path), "missing policy")
                check_process([path], data, truth, (key, impl))
        lines = [b"", b"bad", b"no\t", b"a\t\tfoo", b"x\t42", b"x\t0\t\n",
                 b"a\t2\nb\t99999999999999999999999\n", b"x\t-1\n", b"x\t1\x00",
                 b"a\t+1", b"x\t4294967295", b"x\t4294967296", b"x\t5\t\xff\n",
                 b"x\t000000000000000000000000042\n", b"x\t1\r\nx\t2\nx\t3",
                 b"b"*65535+b"\t123\n", b"B"*(2**20-2)+b"\t1\n",
                 b"b"*(2**20-1)+b"\t1\n", b"x\t0000001\n"*50000+b"bad\n"]
        trials = [((2, (("plus", 0),), m), lines) for m in OUTPUTS]
        trials += [((65535, (("mod", 2),), "values"), [b"\t"*65534+b"7\n", b"\t"*65533+b"7"]),
                   ((1, tuple(("at least", 0) for _ in range(MAX_STEPS)), "values"), [b"0\n4294967295"]),
                   ((1, tuple(("mod", 4294967295) for _ in range(MAX_STEPS)), "sum"), [b"0\n4294967295"])]
        for spec, batches in trials:
            raw = generate(spec)
            require(decode(raw) == spec, "incorrect boundary decode")
            for impl in ("direct", *compilers):
                path = d/impl
                if impl == "direct":
                    binary(path, raw)
                else:
                    build(impl, path, source(raw))
                for j, data in enumerate(batches):
                    check_process([path], data, oracle(spec, data)[0], ("boundary", j, impl))
                    jobs += 1
    return dict(examples=real, boundary_streams=jobs)


def main(create=False, tiny=False, workers=2, quick=False):
    compilers = ("gcc", "tcc") if tiny else ("gcc",)
    require(1 <= workers <= 8 and (not create or tiny and not quick), "collection settings")
    other = extra(compilers, create)
    print("Extra cases", other["boundary_streams"], flush=True)
    rows = load(RAW)
    tasks = ((item, r, compilers) for item, r in zip(panel(), rows, strict=True)
             if not quick or item[0] % 257 == 0)
    seen = []
    prior = load(REPLAYS) if not create else []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for digest in pool.map(check_one, tasks, chunksize=8):
            if not create:
                require(digest == prior[len(seen)*(257 if quick else 1)], "unexpected C source")
            seen.append(digest)
            if len(seen) % 512 == 0:
                print("Rebuilt and checked", len(seen), flush=True)
    if quick:
        print("Spot checked", len(seen))
        return
    require(len(rows) == len(seen) == len(set(seen)), "incomplete or duplicate recovery")
    identity = keep(REPLAYS, seen, create)
    record = dict(sources=hashes(*SOURCES), programs=len(seen), compilers=compilers,
                  rebuilds=len(compilers)*len(seen), recovery=identity, **other)
    if tiny:
        store(ROOT/"chain_recovery.json", record, create)
    print("Recovery", len(seen), identity, flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--tiny", action="store_true")
    cli.add_argument("--quick", action="store_true")
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--workers", type=int, default=2)
    main(**vars(cli.parse_args()))
