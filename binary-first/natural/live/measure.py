"""Balanced whole-program and open-pipe latency measurements from frozen interactive replays."""
from argparse import ArgumentParser
from collections import defaultdict
import gzip
import json
from math import ceil
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from .target import BASE,HERE,active
from .collect import OBS,schedule
from .score import GROUPS,output
from .distribute import WRITER,encode_plan
from .fixtures import INDEX,contracts
from .protocol import check_pipe,flatten,receipt
from shared import check,encode,filehash,read_program,record,save,sha

RAW = HERE/"timings.json.gz"
SUMMARY = HERE/"timing-results.json"
PLAN = HERE/"timing-plan.json"
RUN = ("direct","gcc","tcc")
QUANT = ("online","first","p50","p95","p99")


def register(create=False):
    active()
    from study.bench import WARM,COUNT,SEED,BLOCK,BOOTSTRAP
    check(filehash(HERE/"weights.json")==filehash(BASE/"weights.json"),"instruction model changed")
    sources = ("live/measure.py live/TIMING.md live/emit live/distribute.py live/weights.json "
               "study/bench.py study/aggregate.py writer.py predict.py").split()
    spec = dict(study=schedule(),warm=WARM,measured=COUNT,seed=SEED,block=BLOCK,draws=BOOTSTRAP,groups=GROUPS,
                sources={k:filehash(BASE/k) for k in sources})
    record(PLAN,encode(spec),create)
    return filehash(PLAN)


def tasks(groups=GROUPS):
    from study.bench import Task
    for group in groups:
        table = json.loads((HERE/(group+"-rebuild.json")).read_bytes())
        check(table["native"]==filehash(HERE/(group+"-native.json")),"wrong native results")
        for name,meta in table["applications"].items():
            folder = output(group,name)
            reply = folder/"reply.json"
            text = json.loads(reply.read_bytes())["text"]
            elf = read_program(folder/"app")
            plain = (folder/"recovered.c").read_bytes()
            structured = (folder/"readable.c").read_bytes()
            check((sha(elf),sha(plain),sha(structured),filehash(reply))==
                  tuple(meta[k] for k in ("image","plain","structured","answer")),"changed files")
            task = Task(group+"/"+name,group,name,text,elf,plain,reply)
            packet = encode_plan(task.plan())
            check(packet==(HERE/"plans"/group/(name+".liv")).read_bytes(),"different portable input")
            yield task.key,(task,structured,packet)


def times_for_pipe(path,rows):
    ns,whole = check_pipe(path,rows)
    steady = sorted(ns[1:])
    check(len(steady)==len(rows)-1>0 and steady[0]>0 and sum(ns)<=whole,"exchange timing")
    return dict(online=whole,first=ns[0],p50=median(steady),
                p95=steady[ceil(len(steady)*.95)-1],p99=steady[ceil(len(steady)*.99)-1])


def trial(item,rows,order,folder):
    import direct,writer
    from check import run,build
    from elf import services
    from reader import decode,sections
    from recover import recover
    from readable import lift
    from study.bench import validated

    task,structured,packet = item
    ns,builds = {},{}

    def measure(key,fn,*a,**kw):
        tick = perf_counter_ns()
        result = fn(*a,**kw)
        ns[key] = perf_counter_ns()-tick
        return result

    plan = measure("parse",task.plan)
    check(measure("predict",direct.model().text,plan,services()[1]["addresses"])==sections(task.elf)[1],"text")
    check(measure("image",direct.image,plan)==task.elf,"assembly")
    check(measure("decode",decode,task.elf)==plan,"plan")
    check(measure("recover",recover,task.elf)==task.source,"plain C")
    check(measure("structured",lift,task.elf)[0]==structured,"structured C")
    for k in order["write"]:
        f = direct.image if k=="direct" else writer.image
        check(measure("write_"+k,validated,task,f,folder/k)==task.elf,"writer changed")
    fresh = folder/"replay"
    measure("python_replay",subprocess.run,
            [sys.executable,"-B","-S","-m","live","replay",task.transcript,fresh],
            check=True,capture_output=True,timeout=30,cwd=BASE)
    check((fresh/"app").read_bytes()==task.elf and (fresh/"readable.c").read_bytes()==structured
          and (fresh/"recovered.c").read_bytes()==task.source,"CLI output")
    child = measure("portable",subprocess.run,[WRITER],input=packet,capture_output=True,timeout=5,check=True)
    check(child.stdout==task.elf and not child.stderr,"portable output")
    for k in order["build"]:
        measure("build_"+k,build,k,task.source,folder/k)
        builds[k] = [filehash(folder/k),(folder/k).stat().st_size]
    x,y = flatten(rows)
    for k in order["run"]:
        check(measure("run_"+k,run,folder/k,x,10)==(0,y),"batch output")
    for k in order["run"]:
        for metric,v in times_for_pipe(folder/k,rows).items():
            ns[metric+"_"+k] = v
    return dict(task=task.key,order=order,builds=builds,ns=ns,checked=receipt(rows))


def collect(path):
    from study.bench import order,host
    identity = register()
    check(not path.exists(),"choose a new destination")
    before = os.sched_getaffinity(0)
    os.sched_setaffinity(0,{max(before)})
    try:
        with TemporaryDirectory() as tmp:
            info = host(tmp)
            work,observed = dict(tasks()),[]
            examples = {t.target:next(rows for label,rows in contracts(t.target) if label=="workload")
                        for t,_,_ in work.values()}
            start = perf_counter_ns()
            for r,schedule in order(work):
                batch = []
                for key,ordering in schedule:
                    with TemporaryDirectory(dir=tmp) as folder:
                        item = trial(work[key],examples[work[key][0].target],ordering,Path(folder))
                    if r>=0:
                        batch.append(item)
                if r>=0:
                    observed.append(batch)
                print("round",r,"elapsed",round((perf_counter_ns()-start)/1e9,3),flush=True)
            result = dict(host=info,setup=identity,wall_ns=perf_counter_ns()-start,
                          tasks={k:t.meta() for k,(t,_,_) in work.items()},observations=observed)
            save(path,gzip.compress(encode(result),mtime=0))
    finally:
        os.sched_setaffinity(0,before)


def comparison(names,times,metric,draws):
    from study.aggregate import interval,geometric
    each = {}
    by_round = {}
    values = {}
    for name in names:
        paired = [v[metric+"_direct"]/v[metric+"_gcc"] for v in times[name]]
        values[name] = median(paired)
        by_round[name] = [median([paired[i] for i in pick]) for pick in draws]
        each[name] = interval(values[name],by_round[name])
    result = interval(geometric(values.values()),
                      [geometric([by_round[k][j] for k in names]) for j in range(len(draws))])
    result["lower_time"] = sum(y<1 for y in values.values())
    return result,each


def language():
    from .collect import load
    summaries = {}
    for name,rows in load().items():
        summaries[name] = dict(answers=len(rows),model_ns=sum(q["model"]["elapsed_ns"] for q in rows),
                               selection_ns=sum(q["check_ns"] for q in rows),
                               tokens=sum(q["model"]["usage"]["completion_tokens"] for q in rows))
    return dict(requests=summaries,collection=filehash(OBS/"collection.json"),
                answers=sum(s["answers"] for s in summaries.values()),
                tokens=sum(s["tokens"] for s in summaries.values()))


def aggregate(path):
    from study.bench import COUNT,TIMES,order
    from study.aggregate import RATIOS,ratios,resamples
    data = json.loads(gzip.decompress(path.read_bytes()))
    work = dict(tasks())
    check(data["setup"]==register() and data["tasks"]=={k:t.meta() for k,(t,_,_) in work.items()},"jobs changed")
    check(len(data["host"]["affinity"])==1 and data["host"]["tmp"]=="tmpfs","host")
    check(len(data["observations"])==COUNT,"wrong number of rounds")
    cases = json.loads(INDEX.read_bytes())
    results,groups,samples = {},{},defaultdict(list)
    verified = 0
    phases = set(TIMES)|{"structured","python_replay","portable"}|{q+"_"+k for k in RUN for q in QUANT}
    for r,expected in order(work):
        if r<0:
            continue
        for (key,ordering),row in zip(expected,data["observations"][r],strict=True):
            check(row["task"]==key and row["order"]==ordering,"order")
            check(row["checked"]==cases[work[key][0].target]["workload"],"commands")
            check(set(row["builds"])=={"gcc","tcc"} and all(len(h)==64 and size>0
                  for h,size in row["builds"].values()),"build records")
            times = row["ns"]
            check(phases==times.keys() and all(0<n<10**12 for n in times.values()),"timings")
            for k in RUN:
                check(times["p50_"+k]<=times["p95_"+k]<=times["p99_"+k]<=times["online_"+k],"latency order")
            verified+=3*row["checked"]["commands"]
            samples[key].append(times)
    draws = list(resamples())
    for group in GROUPS:
        names = sorted(k for k,(t,_,_) in work.items() if t.track==group)
        if not names:
            continue
        for k in names:
            results[k] = dict(median_ns={p:median([t[p] for t in samples[k]]) for p in phases},ratios={})
        stats = dict(programs=len(names),median_of_median_ns={
            k:median([results[n]["median_ns"][k] for n in names]) for k in phases})
        for metric in RATIOS:
            stats[metric],each = ratios(names,samples,metric,draws)
            for k in names:
                results[k]["ratios"][metric] = each[k]
        for metric in ("online","p50","p95","p99"):
            label = metric+"_over_gcc"
            stats[label],each = comparison(names,samples,metric,draws)
            for k in names:
                results[k]["ratios"][label] = each[k]
        groups[group] = stats
    return dict(raw=filehash(path),host=data["host"],rounds=COUNT,wall_ns=data["wall_ns"],
                language=language(),groups=groups,measurements=results,online_commands=verified,
                measured_executions=6*len(work)*COUNT)


def dry_run():
    """Check the measurement harness without recording observations for the study."""
    from study.bench import order
    from .examples import visible
    key,unit = next(tasks(("assistant",)))
    ordering = next(order([key]))[1][0][1]
    with TemporaryDirectory() as tmp:
        row = trial(unit,visible(unit[0].target)[0],ordering,Path(tmp))
    print(key,row["checked"]["commands"],"smoke commands",len(row["ns"]),"measurements")


if __name__=="__main__":
    from .target import select
    select()
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("check","register","collect","summary","smoke"))
    cli.add_argument("--raw",type=Path,default=RAW)
    cli.add_argument("--summary",type=Path,default=SUMMARY)
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    if args.action=="collect":
        collect(args.raw)
    elif args.action=="summary":
        result = aggregate(args.raw)
        record(args.summary,encode(result),args.create)
        print(result["measured_executions"],"launches",result["online_commands"],"pipe exchanges")
    elif args.action=="smoke":
        dry_run()
    else:
        print(register(args.action=="register"))
