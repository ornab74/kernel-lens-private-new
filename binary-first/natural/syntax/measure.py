"""Use the ordinary batch benchmarks only for newly admitted first responses."""
from argparse import ArgumentParser
from pathlib import Path

import cohort
from paired.score import cases
from shared import encode,read_program,record,sha
from study.bench import Task
from .evidence import accepted
from .select import HERE,freeze

RAW = HERE/"timings.json.gz"
SUMMARY = HERE/"timing-results.json"


def jobs():
    for name,q,folder in accepted():
        yield Task(name,q["model"]+"-"+q["group"],q["target"],q["result"]["text"],
                   read_program(folder/"app"),(folder/"recovered.c").read_bytes(),folder/"reply.json")


def examples():
    for name,q,_ in accepted():
        yield name,next((x,y) for label,x,y in cases(q["panel"],q["target"]) if label=="workload")


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("collect","summary"))
    cli.add_argument("--raw",type=Path,default=RAW)
    cli.add_argument("--summary",type=Path,default=SUMMARY)
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    identity = freeze()
    batch = cohort.sequence(jobs())
    tests = dict(examples())
    if args.action=="collect":
        cohort.collect(args.raw.resolve(),identity,batch,tests)
    else:
        truth = {k:(status,sha(y)) for k,(_,(status,y)) in tests.items()}
        result = cohort.aggregate(args.raw.resolve(),identity,batch,truth)
        record(args.summary.resolve(),encode(result),args.create)
        print(result["measured_executions"],"workload executions")
