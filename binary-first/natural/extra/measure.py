"""Apply the primary timing protocol to the independently registered practical jobs."""
from argparse import ArgumentParser
from collections import defaultdict
import gzip
import json
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from shared import check, encode, filehash, read_program, record, save, sha
from study.bench import COUNT, TIMES, Task, host, measure_one, order, schedule
from study.aggregate import RATIOS, ratios, resamples
from .answers import ORACLES
from .baseline import HERE
from .collect import OBS, freeze
from .data import INDEX, receipt, workload
from .requests import REQUESTS
from .verify import folder

RAW = HERE/"timings.json.gz"
SUMMARY = HERE/"timing-results.json"
PLAN = HERE/"timing-plan.json"
GROUPS = ("assistant","autonomous")


def register(create=False):
    plan = dict(benchmark=schedule(), study=freeze(), source=filehash(HERE/"measure.py"), groups=GROUPS)
    record(PLAN,encode(plan), create)
    return filehash(PLAN)


def tasks():
    for group in GROUPS:
        path = HERE/(group+"-rebuild.json")
        result = json.loads(path.read_bytes())
        check(result["native"] == filehash(HERE/(group+"-native.json")), "different rebuild")
        for name, item in result["applications"].items():
            base = folder(group)/name
            transcript = base/"reply.json"
            answer = json.loads(transcript.read_bytes())["text"]
            app = read_program(base/"app")
            source = (base/"recovered.c").read_bytes()
            check(sha(app) == item["image"] and sha(source) == item["plain"],"unrecognized variant")
            yield Task(group+"/"+name,group,name,answer,app,source,transcript)


def collect(path):
    identity = register()
    check(not path.exists(),"choose a new file")
    previous = os.sched_getaffinity(0)
    os.sched_setaffinity(0,{max(previous)})
    try:
        with TemporaryDirectory() as temp:
            environment = host(temp)
            jobs = {q.key:q for q in tasks()}
            library = json.loads(INDEX.read_bytes())
            inputs = {}
            for name in REQUESTS:
                x = workload(name)
                pair = x,(0,ORACLES[name](x))
                check(receipt(*pair)==library[name]["workload"],"different benchmark data")
                inputs[name] = pair
            measurements = []
            start = perf_counter_ns()
            for r, sequence in order(jobs):
                rows = []
                for key, ordering in sequence:
                    task = jobs[key]
                    with TemporaryDirectory(dir=temp) as d:
                        observed = measure_one(task,inputs[task.target],ordering,Path(d))
                    if r >= 0:
                        rows.append(observed)
                if r >= 0:
                    measurements.append(rows)
                print("round",r,"seconds",round((perf_counter_ns()-start)/1e9,2), flush=True)
            data = dict(protocol=identity,host=environment,observations=measurements,wall_ns=perf_counter_ns()-start,
                        tasks={k:t.meta() for k,t in jobs.items()})
            save(path,gzip.compress(encode(data),mtime=0))
    finally:
        os.sched_setaffinity(0,previous)


def language():
    table = json.loads((HERE/"autonomous-native.json").read_bytes())["answers"]
    clock = json.loads((OBS/"collection.json").read_bytes())
    result = {}
    for name, attempts in table.items():
        info = [json.loads((OBS/f"{name}-{j+1}.json").read_bytes()) for j in range(len(attempts))]
        elapsed = info[-1]["since_start_ns"]-info[0]["started_ns"] if info[0]["invocation"] == info[-1]["invocation"] else None
        result[name] = dict(solved=attempts[-1]["solved"], attempts=len(attempts),
                            model_ns=sum(x["model_ns"] for x in attempts), first_model_ns=attempts[0]["model_ns"],
                            tokens=sum(x["completion_tokens"] for x in attempts), wall_ns=elapsed,
                            checks_ns=sum(x["check_ns"] for x in attempts))
    wall = clock["final_invocation_ns"] if clock["invocations"] == 1 else None
    return dict(batch_ns=wall, per_request=result, median_model_ns=median(r["model_ns"] for r in result.values()),
                tokens=sum(x["tokens"] for x in result.values()), answers=sum(x["attempts"] for x in result.values()))


def aggregate(path):
    rows = json.loads(gzip.decompress(path.read_bytes()))
    jobs = {t.key:t for t in tasks()}
    check(rows["protocol"]==register() and rows["tasks"] == {k:t.meta() for k,t in jobs.items()}, "timing identity")
    check(len(rows["observations"])==COUNT and len(rows["host"]["affinity"]) == 1,"round count")
    registry = json.loads(INDEX.read_bytes())
    times = defaultdict(list)
    for r, sequence in order(jobs):
        if r < 0:
            continue
        for (key,phases),item in zip(sequence,rows["observations"][r],strict=True):
            check(key==item["task"] and phases==item["order"],"timing order")
            check(item["output"]==registry[jobs[key].target]["workload"]["expected"] and item["status"]==0,
                  "incorrect output")
            check(set(item["ns"])==set(TIMES)|{"python_replay"} and all(type(x) is int and x>0 for x in item["ns"].values()),
                  "invalid observations")
            check(set(item["builds"]) == {"gcc","tcc"} and
                  all(len(h)==64 and size>0 for h,size in item["builds"].values()),"invalid build")
            times[key].append(item["ns"])
    draws = list(resamples())
    summaries, programs = {}, {}
    for group in GROUPS:
        names = sorted(key for key,item in jobs.items() if item.track == group)
        if not names:
            continue
        for t in names:
            programs[t] = dict(median_ns={k:median([v[k] for v in times[t]]) for k in times[t][0]}, ratios={})
        totals = dict(programs=len(names),median_of_median_ns={
            k:median([programs[t]["median_ns"][k] for t in names]) for k in times[names[0]][0]})
        for key in RATIOS:
            totals[key], each = ratios(names,times,key,draws)
            for n in names:
                programs[n]["ratios"][key] = each[n]
        summaries[group] = totals
    return dict(host=rows["host"], rounds=COUNT, raw=filehash(path), language=language(), groups=summaries,
                measurements=programs, measured_executions=3*len(programs)*COUNT)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("register","collect","summary"))
    cli.add_argument("--raw", type=Path, default=RAW)
    cli.add_argument("--summary",type=Path, default=SUMMARY)
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    if args.action=="register":
        print(register(True))
    elif args.action=="collect":
        collect(args.raw)
    else:
        stats = aggregate(args.raw)
        record(args.summary.resolve(),encode(stats),args.create)
        print(stats["measured_executions"], "checked executions")
