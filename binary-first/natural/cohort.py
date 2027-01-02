"""Extend the primary paired timing protocol to other proposal collections."""
from collections import defaultdict
import gzip
import json
import os
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from portable.export import WRITER, pack_plan
from shared import check, encode, filehash, save, sha
from study.aggregate import RATIOS, ratios, resamples
from study.bench import COUNT, TIMES, host, measure_one, order


def sequence(tasks):
    return {job.key:job for job in tasks}


def collect(path,protocol,jobs,examples):
    check(not path.exists(),"choose a new file")
    previous = os.sched_getaffinity(0)
    os.sched_setaffinity(0,{max(previous)})
    try:
        with TemporaryDirectory() as temp:
            environment = host(temp)
            portable = {k:pack_plan(t.plan()) for k,t in jobs.items()}
            raw = []
            start = perf_counter_ns()
            for r,schedule in order(jobs):
                rows = []
                for key,ordering in schedule:
                    task = jobs[key]
                    with TemporaryDirectory(dir=temp) as folder:
                        item = measure_one(task,examples[key],ordering,Path(folder))
                        tick = perf_counter_ns()
                        child = subprocess.run([WRITER],input=portable[key],capture_output=True,timeout=5,check=True)
                        item["ns"]["portable"] = perf_counter_ns()-tick
                        check(child.stdout==task.elf and not child.stderr,"portable writer changed")
                    if r>=0:
                        rows.append(item)
                if r>=0:
                    raw.append(rows)
                print("round",r,"elapsed",round((perf_counter_ns()-start)/1e9,3),flush=True)
            data = dict(protocol=protocol,host=environment,writer=filehash(WRITER),observations=raw,
                        tasks={k:t.meta() for k,t in jobs.items()},wall_ns=perf_counter_ns()-start)
            save(path,gzip.compress(encode(data),mtime=0))
    finally:
        os.sched_setaffinity(0,previous)


def aggregate(path,protocol,jobs,expected):
    raw = json.loads(gzip.decompress(path.read_bytes()))
    check(raw["protocol"]==protocol and raw["writer"]==filehash(WRITER),"timing protocol changed")
    check(raw["tasks"]=={k:t.meta() for k,t in jobs.items()} and len(raw["observations"])==COUNT,"trial coverage")
    check(len(raw["host"]["affinity"])==1 and raw["host"]["tmp"]=="tmpfs","timing host")
    times = defaultdict(list)
    for r,schedule in order(jobs):
        if r<0:
            continue
        for (key,phases),item in zip(schedule,raw["observations"][r],strict=True):
            check(key==item["task"] and phases==item["order"],"timing order")
            check((item["status"],item["output"])==expected[key],"output changed")
            check(set(item["ns"])==set(TIMES)|{"python_replay","portable"} and
                  all(type(x) is int and x>0 for x in item["ns"].values()),"invalid observation")
            check(set(item["builds"])=={"gcc","tcc"} and
                  all(len(h)==64 and size>0 for h,size in item["builds"].values()),"invalid C build")
            times[key].append(item["ns"])
    draws = list(resamples())
    summaries,per = {},{}
    for k in sorted(jobs):
        check(len(times[k])==COUNT,"repetitions")
        per[k] = dict(median_ns={phase:median([trial[phase] for trial in times[k]]) for phase in times[k][0]},
                      ratios={})
    for group in sorted({job.track for job in jobs.values()}|{"all"}):
        keys = sorted(k for k,t in jobs.items() if group=="all" or t.track==group)
        if not keys:
            continue
        totals = dict(programs=len(keys),median_of_median_ns={
            p:median([per[k]["median_ns"][p] for k in keys]) for p in times[keys[0]][0]})
        for metric in RATIOS:
            totals[metric],individual = ratios(keys,times,metric,draws)
            for k in keys:
                per[k]["ratios"][metric] = individual[k]
        summaries[group] = totals
    return dict(host=raw["host"],rounds=COUNT,raw=filehash(path),groups=summaries,measurements=per,
                measured_executions=3*len(per)*COUNT,wall_ns=raw["wall_ns"])
