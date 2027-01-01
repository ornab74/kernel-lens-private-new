"""Check the new native runtimes against every prior application and TSV contract."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from random import Random
import subprocess
from tempfile import TemporaryDirectory

from chain import EXAMPLE, prompt
from chain_cases import REAL, invalid as bad_chains, panel, table
from chain_eval import RAW
from chain_truth import oracle
from certify import invalid as bad_fixed, new_or_same
from datasets import corpus
from evidence import load, keep
from language import DEFAULTS, LITERAL, ROOT, choices, command, name, require
import limits
from oracles import expected
from probes import cases
from support import binary, build, check_process, h, hashes, hardened, store
from wide_train import APPS, PIPE, HOME, LABEL, chain
import wide_reader


def write(text):
    exe = PIPE if text.startswith(b"column ") else APPS
    raw = subprocess.check_output([exe], input=text+b"\n", timeout=4, env={})
    require(wide_reader.request(raw) == text, "wrong lifted request")
    return raw


def native(key, b, literal):
    raw = write(command(key, b, literal))
    correct = bytearray(LABEL[key](b))
    if key == "find":
        correct[LITERAL:LITERAL+len(literal)+1] = bytes([len(literal)])+literal
    require(correct == raw, "revised label differs")
    return raw


def preserve(key, raw, create):
    dirpath = HOME/"examples"/key
    new_or_same(dirpath/"app", raw, create, True)
    new_or_same(dirpath/"recovered.c", wide_reader.source(raw), create)


def binaries(tmp, raw, compilers):
    binary(tmp/"app", raw)
    result = [tmp/"app"]
    for cc in compilers:
        build(cc, tmp/cc, wide_reader.source(raw))
        result.append(tmp/cc)
    return result


def fixed(tmp, compilers, create):
    real = corpus()
    old = json.loads((ROOT/"validation.json").read_bytes())["records"]
    gates = json.loads((ROOT/"compact/validation.json").read_bytes())["results"]
    result = {}
    for k in LABEL:
        for b in choices():
            ident = name(k, b)
            selected, text = DEFAULTS[k]
            raw = native(k, b, text)
            src = wide_reader.source(raw)
            if k == "gate":
                require(h(raw) == gates[ident]["policy"] and h(src) == gates[ident]["source"], "unchanged gate")
                continue
            prior = old[ident]
            require(h(src.replace(h(raw).encode(), prior["image"].encode(), 1)) == prior["source"],
                    "behavioral C changed")
            count = 0
            workers = binaries(tmp, raw, compilers)
            for w in workers:
                require(hardened(w), "policy missing")
            for case, data in [("real", real[k]), *cases(k, b, text)]:
                truth = expected(k, b, data, text)
                for impl in workers:
                    check_process([impl], data, truth, (ident, case, impl.name))
                count += 1
            require(count == prior["cases"], "coverage changed")
            result[ident] = dict(elf=h(raw), source=h(src), cases=count)
            if selected == b:
                preserve(k, raw, create)
        print(k, "passed", flush=True)
    return result


def extra(tmp, create):
    tests = 0
    for k in ("sort", "find", "http", "png", "pipe"):
        b, text = DEFAULTS.get(k, ((), b""))
        if k == "png":
            b = (0, 0, 0, 0, 1)
        raw = write(prompt(*EXAMPLE)) if k == "pipe" else native(k, b, text)
        limits.check_layout(raw)
        binary(tmp/"app", raw)
        for tag, data, truth in limits.contracts(k, b):
            check_process([tmp/"app"], data, truth, (k, tag), timeout=60)
            tests += 1
        if k == "pipe":
            preserve(k, raw, create)
    rng = Random(2919038)
    for b in choices():
        for k in ("find", "png", "sort"):
            literal = b"a"*62+b"B" if k == "find" else b""
            raw = native(k, b, literal)
            binary(tmp/"app", raw)
            if k == "sort":
                # One varying digit at a time, plus mixed signs and common suffixes.
                inputs = [b"".join(f"{((i % 127) << shift)}\n".encode() for i in reversed(range(600)))
                          for shift in range(0, 64, 8)]
                inputs.append(b"".join(f"{rng.randint(-2**63, 2**63-1)}\n".encode() for _ in range(2000)))
            elif k == "find":
                sep = b"\0" if b[2] else b"\n"
                inputs = [sep.join(b"m"*j+literal+b"z"*(i % 17)
                                   for i, j in enumerate(range(93)))]
            else:
                inputs = [f"P6\n{w} 7\n255\n".encode()+rng.randbytes(21*w) for w in range(1, 18)]
            for data in inputs:
                check_process([tmp/"app"], data, expected(k, b, data, literal), ("additional", k, b))
                tests += 1
    for key, spec in REAL.items():
        data = table(key)
        binary(tmp/"app", write(prompt(*spec)))
        check_process([tmp/"app"], data, oracle(spec, data)[0], key)
        tests += 1
    rejected = 0
    for model, invalid in [(APPS, bad_fixed()), (PIPE, bad_chains())]:
        for data in invalid:
            check_process([model], data, (2, b""), "invalid request")
            rejected += 1
    return dict(extra=tests, rejected=rejected)


def query(task):
    case, row, prior, compilers = task
    i, _, spec, data = case
    raw = write(prompt(*spec))
    require(raw == chain.label(*spec) and h(data) == row["input"] and i == row["id"], "query label")
    truth, visits = oracle(spec, data)
    require(visits == row["steps"] and h(truth[1]) == row["output"], "different truth")
    c = wide_reader.source(raw)
    require(h(c.replace(h(raw).encode(), row["elf"].encode(), 1)) == prior, "C changed")
    with TemporaryDirectory() as tmp:
        for exe in binaries(Path(tmp), raw, compilers):
            check_process([exe], data, truth, ("query", i))
    return [h(raw), h(c)]


def main(create=False, rebuild=False, workers=2):
    require(not create or rebuild, "record both C compilers")
    require(1 <= workers <= 6, "workers")
    compilers = ("gcc", "tcc") if rebuild else ()
    with TemporaryDirectory() as d:
        apps = fixed(Path(d), compilers, create)
        checks = extra(Path(d), create)
    tasks = ((c, r, p, compilers) for c, r, p in
             zip(panel(), load(RAW), load(ROOT/"chain_recovery.json.gz"), strict=True))
    identities = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for item in pool.map(query, tasks, chunksize=8):
            identities.append(item)
            if len(identities) % 1024 == 0:
                print(len(identities), "queries", flush=True)
    checks.update(contracts=sum(r["cases"] for r in apps.values()), variants=len(apps),
                  unique_queries=len({pair[0] for pair in identities}))
    require(checks["contracts"] == 2272 and checks["unique_queries"] == 4096, "application panel")
    ids = keep(HOME/"queries.json.gz", identities, create)
    dependencies = hashes("wide/training.json", "wide_validate.py", "wide_reader.py", "chain_recovery.json.gz",
                          "validation.json", "chains.json.gz", "compact/validation.json",
                          "wide/proof-apps", "wide/proof-pipe", "limits.py", "support.py", "probes.py")
    store(HOME/"validation.json", dict(summary=checks, fixed=apps, sequences=ids, sources=dependencies), create)
    print(checks, compilers)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--rebuild", action="store_true", help="also repeat every GCC and TinyCC rebuild")
    cli.add_argument("--workers", type=int, default=2)
    main(**vars(cli.parse_args()))
