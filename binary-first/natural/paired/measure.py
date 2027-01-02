"""Time eligible first-answer programs using the original workload and timing functions."""
from argparse import ArgumentParser
from collections import defaultdict
import gzip
import json
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from shared import check,encode,filehash,read_program,record,save
from .collect import BASE,HERE,freeze,read
from .score import KINDS,accepted,activate,cases


def eligible(kind):
    from study.bench import Task
    for name,q,folder in accepted(kind):
        transcript = folder/"reply.json"
        t = Task(name,q["group"],q["target"],read(transcript)["text"],read_program(folder/"app"),
                 (folder/"recovered.c").read_bytes(),transcript)
        registry = read(BASE/q["panel"]/"cases.json")[q["target"]]["workload"]
        if kind=="live":
            item = t,(folder/"readable.c").read_bytes(),(folder/"plan.liv").read_bytes()
        else:
            item = (t,)
        yield name,(item,registry,q)


def example(q):
    row = next(v for v in cases(q["panel"],q["target"]) if v[0]=="workload")
    return row[1] if q["panel"]=="live" else row[1:]


def configuration(kind,jobs):
    return dict(kind=kind,protocol=freeze(),catalog=filehash(HERE/(kind+"-rebuild.json")),
                tasks={k:item[0].meta() for k,(item,_,_) in jobs.items()})


def timed(kind,jobs):
    from study.bench import host,order,measure_one
    from live.measure import trial
    inputs = {k:example(q) for k,(_,_,q) in jobs.items()}
    samples = []
    affinity = os.sched_getaffinity(0)
    os.sched_setaffinity(0,{max(affinity)})
    try:
        with TemporaryDirectory() as work:
            environment = host(work)
            start = perf_counter_ns()
            for r,sequence in order(jobs):
                batch = []
                for name,phases in sequence:
                    item = jobs[name][0]
                    with TemporaryDirectory(dir=work) as tmp:
                        if kind=="live":
                            row = trial(item,inputs[name],phases,Path(tmp))
                        else:
                            row = measure_one(item[0],inputs[name],phases,Path(tmp))
                    if r>=0:
                        batch.append(row)
                if r>=0:
                    samples.append(batch)
                if jobs:
                    print(kind,r,len(jobs),"programs",flush=True)
            return dict(host=environment,observations=samples,wall_ns=perf_counter_ns()-start)
    finally:
        os.sched_setaffinity(0,affinity)


def aggregate(kind,jobs,data):
    from live.measure import QUANT,RUN
    from study.bench import COUNT,TIMES,order
    check(len(data["host"]["affinity"])==1 and data["host"]["tmp"]=="tmpfs","host settings")
    rows = data["observations"]
    check(len(rows)==COUNT and data["wall_ns"]>0,"rounds")
    samples = defaultdict(list)
    phases = set(TIMES)|{"python_replay"}
    if kind=="live":
        phases |= {"structured","portable"}|{q+"_"+k for k in RUN for q in QUANT}
    for i,sequence in order(jobs):
        if i<0:
            continue
        for (k,ordering),r in zip(sequence,rows[i],strict=True):
            check(k==r["task"] and ordering==r["order"],"task or phase order")
            expected = jobs[k][1]
            if kind=="live":
                check(r["checked"]==expected,"command transcript")
                for b in RUN:
                    check(r["ns"]["p50_"+b]<=r["ns"]["p95_"+b]<=r["ns"]["p99_"+b]<=r["ns"]["online_"+b],
                          "timing quantiles")
            else:
                check(r["status"]==0 and r["output"]==expected["expected"],"output changed")
            check(set(r["builds"])=={"gcc","tcc"} and all(len(d)==64 and n>0 for d,n in r["builds"].values()),
                  "compiler result")
            check(set(r["ns"])==phases and all(0<n<10**12 for n in r["ns"].values()),"timing values")
            samples[k].append(r["ns"])
    check(set(samples)==set(jobs) and all(len(s)==COUNT for s in samples.values()),"timing count")
    return dict(rounds=COUNT,host=data["host"],measured_executions=COUNT*len(jobs)*(6 if kind=="live" else 3),
                median_ns={k:{p:median(t[p] for t in rows) for p in phases} for k,rows in samples.items()})


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("kind",choices=KINDS)
    parser.add_argument("action",choices=("collect","summary"))
    parser.add_argument("--raw",type=Path)
    parser.add_argument("--summary",type=Path)
    parser.add_argument("--create",action="store_true")
    args = parser.parse_args()
    activate(args.kind)
    jobs = dict(eligible(args.kind))
    setup = configuration(args.kind,jobs)
    raw = (args.raw or HERE/(args.kind+"-timings.json.gz")).resolve()
    if args.action=="collect":
        check(not raw.exists(),"use an empty timing destination")
        data = timed(args.kind,jobs)
        save(raw,gzip.compress(encode(dict(data,setup=setup)),mtime=0))
    else:
        data = json.loads(gzip.decompress(raw.read_bytes()))
        check(data["setup"]==setup,"timing configuration")
        summary = dict(aggregate(args.kind,jobs,data),raw=filehash(raw))
        record((args.summary or HERE/(args.kind+"-timings.json")).resolve(),encode(summary),args.create)
        print(args.kind,len(jobs),"programs",summary["measured_executions"],"measured executions")
