"""Time the portable process separately from the language model and the Python writer."""
from argparse import ArgumentParser
import gzip
import json
import os
from pathlib import Path
from random import Random
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from reader import decode
from shared import check, encode, filehash, read_program, record, save, sha
from study.bench import WARM, COUNT, host
from .catalog import GROUPS, examples
from .export import HERE, WRITER, pack_plan

RAW = HERE/"latency.json.gz"
SUMMARY = HERE/"latency.json"
PROTOCOL = HERE/"timing-plan.json"
SEED = 416730


def protocol(create=False):
    data = dict(program=filehash(WRITER),code=filehash(HERE/"latency.py"),catalog=filehash(HERE/"catalog.py"),
                groups=GROUPS, warm=WARM, rounds=COUNT,seed=SEED)
    record(PROTOCOL,encode(data),create)
    return filehash(PROTOCOL)


def tasks():
    check(filehash(WRITER) == json.loads((HERE/"build.json").read_bytes())["writer"],"writer identity")
    result = {}
    for group in GROUPS:
        catalog = json.loads((HERE/(group+".json")).read_bytes())["applications"]
        for ex in examples(group):
            plan = pack_plan(ex.plan)
            elf = read_program(ex.folder/"app")
            expected = catalog[ex.name]
            check(sha(elf)==expected["application"] and sha(plan)==expected["plan"] and decode(elf)==ex.plan,
                  "program identity")
            result[group+"/"+ex.name] = ex.plan,plan,elf
    return result


def sequence(names):
    rng = Random(SEED)
    for i in range(-WARM, COUNT):
        items = sorted(names)
        rng.shuffle(items)
        yield i,items


def collect(path):
    schedule = protocol()
    inputs = tasks()
    check(not path.exists(),"choose a new file")
    raw = []
    affinity = os.sched_getaffinity(0)
    os.sched_setaffinity(0,{max(affinity)})
    try:
        with TemporaryDirectory() as tmp:
            environment = host(tmp)
            for r,names in sequence(inputs):
                rows = []
                for name in names:
                    plan,packed,expected = inputs[name]
                    dest = Path(tmp)/f"run-{r}-{len(rows)}"
                    start = perf_counter_ns()
                    p = subprocess.run([WRITER],input=packed,capture_output=True,timeout=5,check=True)
                    wrote = perf_counter_ns()
                    check(not p.stderr and decode(p.stdout)==plan,"decoded program changed")
                    save(dest,p.stdout,True)
                    result = read_program(dest)
                    end = perf_counter_ns()
                    check(result == expected, "image mismatch")
                    rows.append([name,wrote-start,end-start,sha(result)])
                if r>=0:
                    raw.append(rows)
    finally:
        os.sched_setaffinity(0,affinity)
    save(path,gzip.compress(encode(dict(schedule=schedule,host=environment,measurements=raw)),mtime=0))


def summarize(path):
    data = json.loads(gzip.decompress(path.read_bytes()))
    check(data["schedule"] == protocol() and len(data["host"]["affinity"])==1, "measurement setup")
    inputs = tasks()
    results = {key:[] for key in inputs}
    rows = data["measurements"]
    check(len(rows)==COUNT,"measurement count")
    for r,names in sequence(inputs):
        if r<0:
            continue
        for name,item in zip(names,rows[r],strict=True):
            key,first,last,digest = item
            check(key==name and digest==sha(inputs[name][2]) and 0<first<last,"changed observation")
            results[name].append((first,last))
    medians = {name:dict(process_ns=median(x for x,y in trials),verified_file_ns=median(y for x,y in trials))
               for name,trials in results.items()}
    group_totals = {}
    for group in GROUPS:
        examples = [row for name,row in medians.items() if name.startswith(group+"/")]
        if examples:
            group_totals[group] = {k:median(r[k] for r in examples) for k in examples[0]}
    return dict(raw=filehash(path), host=data["host"], trials=len(medians)*COUNT,
                group_medians_ns=group_totals, medians_ns=medians)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["register","collect","summary"])
    parser.add_argument("--raw",type=Path,default=RAW)
    parser.add_argument("--summary",type=Path,default=SUMMARY)
    parser.add_argument("--create",action="store_true")
    args = parser.parse_args()
    if args.action == "register":
        print(protocol(True))
    elif args.action == "collect":
        collect(args.raw)
    else:
        report = summarize(args.raw)
        record(args.summary.resolve(),encode(report),args.create)
        print(report["trials"],report["group_medians_ns"])
