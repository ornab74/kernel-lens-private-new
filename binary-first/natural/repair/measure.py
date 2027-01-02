"""Benchmark correct searched programs, using the original workloads and checks."""
from argparse import ArgumentParser
import json
from pathlib import Path

import cohort
from shared import ROOT, check, encode, filehash, read_program, record, sha
from study.bench import Task
from .collect import SELECTED, freeze
from .evaluate import HERE, DEST, NATIVE, REBUILD, data

RAW = HERE/"timings.json.gz"
SUMMARY = HERE/"timing-results.json"


def tasks():
    report = json.loads(REBUILD.read_bytes())
    check(report["native"]==filehash(NATIVE),"changed native observations")
    for name,row in report["applications"].items():
        transcript = SELECTED/(name+".json")
        path = DEST/name
        answer = json.loads(transcript.read_bytes())["text"]
        image = read_program(path/"app")
        source = (path/"recovered.c").read_bytes()
        check(sha(image)==row["image"] and sha(source)==row["plain"],"unrecognized variant")
        yield Task("search/"+name,row["panel"],row["target"],answer,image,source,transcript)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("collect","summary"))
    cli.add_argument("--raw",type=Path,default=RAW)
    cli.add_argument("--summary",type=Path,default=SUMMARY)
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    protocol = freeze()
    jobs = cohort.sequence(tasks())
    if args.action=="collect":
        examples = {k:next((x,y) for label,x,y in data(t.track,t.target) if label=="workload") for k,t in jobs.items()}
        cohort.collect(args.raw,protocol,jobs,examples)
    else:
        expected = {}
        for key,t in jobs.items():
            test = json.loads((ROOT/t.track/"cases.json").read_bytes())[t.target]["workload"]
            expected[key] = (test["status"],test["expected"])
        stats = cohort.aggregate(args.raw,protocol,jobs,expected)
        record(args.summary,encode(stats),args.create)
        print(stats["measured_executions"],"checked workload runs")


if __name__=="__main__":
    main()
