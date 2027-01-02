"""Benchmark complete counted-loop translations separately from all registered prompt panels."""
from argparse import ArgumentParser
import json
from pathlib import Path

import cohort
from shared import ROOT,encode,filehash,read_program,record
from study.bench import Task,schedule
from study.validate import contracts
from .evidence import APPS,HERE,PLAN,inventory

RAW = HERE/"timings.json.gz"
SUMMARY = HERE/"timing-results.json"
PROTOCOL = HERE/"timing-plan.json"


def register(create=False):
    files = ("dialect/measure.py","dialect/evidence.py","cohort.py","replication/examine.py")
    record(PROTOCOL,encode(dict(study=schedule(),selection=filehash(PLAN),files={k:filehash(ROOT/k) for k in files})),create)
    return filehash(PROTOCOL)


def tasks():
    for name in inventory():
        folder = APPS/name
        row = folder/"reply.json"
        answer = json.loads(row.read_bytes())["text"]
        yield Task("dialect/"+name,"dialect",name,answer,read_program(folder/"app"),
                   (folder/"recovered.c").read_bytes(),row)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("check","register","collect","summary"))
    cli.add_argument("--raw",type=Path,default=RAW)
    cli.add_argument("--summary",type=Path,default=SUMMARY)
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    protocol = register(args.action=="register")
    if args.action in ("register","check"):
        print(protocol)
    elif args.action=="collect":
        jobs = cohort.sequence(tasks())
        data = {k:next((x,y) for label,x,y in contracts(t.target) if label=="workload") for k,t in jobs.items()}
        cohort.collect(args.raw.resolve(),protocol,jobs,data)
    else:
        jobs = cohort.sequence(tasks())
        cases = json.loads((ROOT/"study/cases.json").read_bytes())
        outcomes = {k:(0,cases[t.target]["workload"]["expected"]) for k,t in jobs.items()}
        result = cohort.aggregate(args.raw,protocol,jobs,outcomes)
        record(args.summary.resolve(),encode(result),args.create)
        print(result["measured_executions"],"verified workload runs")
