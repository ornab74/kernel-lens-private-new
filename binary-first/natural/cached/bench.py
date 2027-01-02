"""Five-way comparison with the C support object built once per compiler and ABI."""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
import gzip
import json
from math import exp,log
import os
from pathlib import Path
from random import Random
import re
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from check import run
from replication.examine import GROUPS
from replication.examine import apps,catalog
from shared import ROOT,check,encode,filehash,read_program,record,save,sha
from study.bench import host

HERE = ROOT/"cached"
PLAN = HERE/"schedule.json"
RAW = HERE/"observations.json.gz"
RESULTS = HERE/"summary.json"
ROUNDS,WARMUPS,SEED,BLOCK,RESAMPLES = 20,2,839002,4,2000
GCC = ["-std=c11","-O2","-Wall","-Wextra","-Werror","-fPIE"]
LINK = ["-pie","-Wl,-z,now,-z,relro,-z,noexecstack"]
KEYS = ("direct","recovered-gcc","recovered-tcc","readable-gcc","readable-tcc")
PHASES = ("create","run")
FILES = ("cached/PLAN.md cached/bench.py check.py shared.py study/bench.py study/fixtures.py "
         "study/references.py study/cases.json extra/data.py extra/answers.py extra/cases.json "
         "live/fixtures.py live/references.py live/cases.json live/protocol.py lib/runtime.c live/lib/runtime.c "
         "portable/build.json portable/emit live/build.json live/emit replication/examine.py").split()
MARK = b"/* Application lifted from SHA-256 "


def schedule(create=False):
    spec = dict(rounds=ROUNDS,warmups=WARMUPS,seed=SEED,methods=KEYS,groups=GROUPS,phases=PHASES,
                block=BLOCK,resamples=RESAMPLES,gcc=GCC,link=LINK,files={n:filehash(ROOT/n) for n in FILES})
    record(PLAN,encode(spec),create)
    return filehash(PLAN)


def balanced():
    rows = []
    for i in range(5):
        row = [KEYS[(i+d)%5] for d in (0,1,-1,2,-2)]
        rows.extend([row,row[::-1]])
    rows = rows*2
    columns = list(zip(*rows,strict=True))
    check(len(rows)==ROUNDS and all(Counter(v)==dict.fromkeys(KEYS,4) for v in columns),"order imbalance")
    pairs = Counter((a,b) for row in rows for a,b in zip(row,row[1:]))
    check(pairs=={(a,b):4 for a in KEYS for b in KEYS if a!=b},"carryover imbalance")
    return rows


def layout(names):
    rng = Random(SEED)
    jobs = {}
    for name in sorted(names):
        for phase in PHASES:
            rows = balanced()
            rng.shuffle(rows)
            jobs[name,phase] = [rng.choice(rows) for _ in range(WARMUPS)]+rows
    for k in range(-WARMUPS,ROUNDS):
        sequence = sorted(names)
        rng.shuffle(sequence)
        yield k,[(key,{p:jobs[key,p][k+WARMUPS] for p in PHASES}) for key in sequence]


def library(live):
    home = ROOT/"live" if live else ROOT
    text = (home/"lib/runtime.c").read_bytes()
    meta = json.loads((home/"lib/abi.json").read_bytes())
    check(sha(text)==meta["source"],"unexpected source")
    prefix,suffix = text.split(b"#ifdef PROOF_LIBRARY\n")
    hosted = prefix+suffix.split(b"#else\n")[1].replace(b"#endif\n",b"",1)
    types = re.findall(rb"^typedef [^;\n]+;",hosted,re.M)
    declarations = re.findall(rb"^(?:I |void )\*?op_\w+\([^\n)]*\)",hosted,re.M)
    names = {re.search(rb"op_(\w+)",value)[1].decode() for value in declarations}
    check(len(types)==4 and len(declarations)==len(names) and names==set(meta["addresses"]),"API mismatch")
    header = b"\n".join(types+[s+b";" for s in declarations])+b"\n"
    return hosted,header


def files_for(live):
    folder = ROOT/("live" if live else "portable")
    check(filehash(folder/"emit")==json.loads((folder/"build.json").read_bytes())["writer"],"writer mismatch")
    return folder/"emit"


def compiler(cc):
    if cc=="gcc":
        return [cc,*GCC]
    check(cc=="tcc","unexpected compiler")
    return [cc]+(["-B"+os.environ["TCC_HOME"]] if "TCC_HOME" in os.environ else [])


def compile_c(cc,source,out,obj=None):
    cmd = compiler(cc)
    if obj is None:
        cmd+=["-c"]
    elif cc=="gcc":
        cmd+=LINK
    cmd+=["-o",out]
    cmd+=(["-x","c","-","-x","none"] if cc=="gcc" else ["-"])
    if obj is not None:
        cmd+=[obj]
    p = subprocess.run(cmd,input=source,capture_output=True,timeout=30)
    check(not p.returncode and not p.stdout and not p.stderr, f"{cc} failed {p.stderr[:300]!r}")


def object_name(tmp,live,cc):
    return tmp/(("live-" if live else "batch-")+cc+".o")


def prebuild(tmp):
    info = {}
    for live in (False,True):
        text,header = library(live)
        for cc in ("gcc","tcc"):
            path = object_name(tmp,live,cc)
            start = perf_counter_ns()
            compile_c(cc,text,path)
            elapsed = perf_counter_ns()-start
            info[path.name] = dict(build_ns=elapsed,size=path.stat().st_size,sha256=filehash(path),
                                   header=sha(header),library=sha(text))
    return info


@dataclass
class Job:
    group: str
    panel: str
    target: str
    live: bool
    body: dict
    writer: Path
    image: bytes

    def describe(self):
        return dict(group=self.group,panel=self.panel,target=self.target,live=self.live,
                    image=sha(self.image),writer=filehash(self.writer),
                    inputs={k:[len(x),sha(x)] for k,x in self.body.items()})


def jobs(groups,smoke=False):
    for group in groups:
        for key,path,panel,name,digest in apps(group):
            if smoke and name not in ("symbols","bins"):
                continue
            live = panel=="live"
            service,header = library(live)
            packet = (ROOT/"live/plans"/group[5:]/(key+".liv") if live else
                      path/"plan.act" if group=="repairs" else ROOT/"portable/plans"/group/(key+".act"))
            inputs = dict(direct=packet.read_bytes())
            for label in ("recovered","readable"):
                prefix,marker,tail = (path/(label+".c")).read_bytes().partition(MARK)
                check(prefix.rstrip()==service.rstrip() and marker and tail.startswith(digest.encode()),"C prefix")
                inputs[label] = header+marker+tail
            raw = read_program(path/"app")
            check(sha(raw)==digest,"application changed")
            yield group+"/"+key,Job(group,panel,name,live,inputs,files_for(live),raw)


def workload(panel,name):
    if panel=="live":
        from live.fixtures import contracts
        from live.protocol import flatten
        return flatten(next(rows for label,rows in contracts(name) if label=="workload"))
    if panel=="extra":
        from extra.data import contracts
    else:
        from study.validate import contracts
    return next((x,y) for label,x,(code,y) in contracts(name) if label=="workload" and code==0)


def create(job,method,tmp,out):
    if method=="direct":
        with out.open("xb") as dest:
            p = subprocess.run([job.writer],input=job.body["direct"],stdout=dest,stderr=subprocess.PIPE,timeout=10)
            check(not p.returncode and not p.stderr,"writer failed")
            os.fchmod(dest.fileno(),0o700)
    else:
        kind,cc = method.split("-")
        compile_c(cc,job.body[kind],out,object_name(tmp,job.live,cc))
    return read_program(out)


def trial(tmp,job,order,example):
    x,y = example
    durations = {k:{} for k in PHASES}
    binaries = {}
    with TemporaryDirectory(dir=tmp) as d:
        folder = Path(d)
        for method in order["create"]:
            path = folder/method
            start = perf_counter_ns()
            raw = create(job,method,tmp,path)
            durations["create"][method] = perf_counter_ns()-start
            check(os.access(path,os.X_OK) and raw.startswith(b"\x7fELF"),"not executable")
            if method=="direct":
                check(raw==job.image,"wrong portable result")
            binaries[method] = [len(raw),sha(raw)]
        for method in order["run"]:
            path = folder/method
            start = perf_counter_ns()
            status,data = run(path,x,timeout=10)
            durations["run"][method] = perf_counter_ns()-start
            check((status,data)==(0,y),"wrong output for "+method+" on "+job.target)
    return dict(order=order,ns=durations,binaries=binaries,output=sha(y),status=0)


def checked_jobs(groups,smoke):
    for group in groups:
        subprocess.run([sys.executable,"-B",ROOT/"verify.py","--images",group],check=True,cwd=ROOT)
    return dict(jobs(groups,smoke))


def smoke():
    items = checked_jobs(("assistant","live-assistant"),True)
    check(len(items)==2,"smoke test size")
    with TemporaryDirectory() as d:
        tmp = Path(d)
        prebuild(tmp)
        for key,order in next(layout(items))[1]:
            item = items[key]
            trial(tmp,item,order,workload(item.panel,item.target))
            print(key,"all five builds and outputs checked")


def collect(output):
    pin = schedule()
    check(not output.exists(),"provide a fresh destination for measurements")
    previous = os.sched_getaffinity(0)
    os.sched_setaffinity(0,{max(previous)})
    try:
        with TemporaryDirectory() as d:
            tmp = Path(d)
            items = checked_jobs(GROUPS,False)
            raw = dict(schedule=pin,catalogs={g:filehash(catalog(g)) for g in GROUPS},
                       jobs={k:v.describe() for k,v in items.items()},host=host(tmp),objects=prebuild(tmp),rounds=[])
            data = {(p,t):workload(p,t) for p,t in sorted({(v.panel,v.target) for v in items.values()})}
            start = perf_counter_ns()
            for i,sequence in layout(items):
                rows = []
                for key,order in sequence:
                    item = items[key]
                    row = trial(tmp,item,order,data[item.panel,item.target])
                    if i>=0:
                        rows.append([key,row])
                if i>=0:
                    raw["rounds"].append(rows)
                print(i,"round",len(items),"programs",round((perf_counter_ns()-start)/1e9,2),"seconds",flush=True)
            raw["wall_ns"] = perf_counter_ns()-start
            save(output,gzip.compress(encode(raw),mtime=0))
    finally:
        os.sched_setaffinity(0,previous)


def resamples():
    rng = Random(SEED+1)
    for _ in range(RESAMPLES):
        pick = []
        while len(pick)<ROUNDS:
            first = rng.randrange(ROUNDS)
            pick.extend((first+k)%ROUNDS for k in range(BLOCK))
        yield pick


def interval(estimate,distribution):
    xs = sorted(distribution)
    check(len(xs)==RESAMPLES,"bootstrap size")
    return dict(estimate=round(estimate,8),low=round(xs[RESAMPLES//40],8),high=round(xs[-(RESAMPLES//40)-1],8))


def geomean(values):
    data = list(values)
    return exp(sum(log(x) for x in data)/len(data))


def summarize(items,times):
    stats,groups = {},{}
    picks = list(resamples())
    for k in sorted(items):
        check(len(times[k])==ROUNDS,"missing observations")
        med = {p:{m:median(x[p][m] for x in times[k]) for m in KEYS} for p in PHASES}
        stats[k] = dict(median_ns=med,ratios={p:{} for p in PHASES})
    for group in GROUPS:
        names = sorted(k for k,v in items.items() if v.group==group)
        if not names:
            groups[group] = dict(count=0)
            continue
        times_by_path = {p:{m:median(stats[k]["median_ns"][p][m] for k in names)
                            for m in KEYS} for p in PHASES}
        results = {p:{} for p in PHASES}
        for phase in PHASES:
            for m in KEYS[1:]:
                est,samples = [],[]
                for k in names:
                    pairs = [x[phase]["direct"]/x[phase][m] for x in times[k]]
                    estimate = median(pairs)
                    dist = [median(pairs[i] for i in draw) for draw in picks]
                    stats[k]["ratios"][phase][m] = interval(estimate,dist)
                    samples.append(dist)
                    est.append(estimate)
                result = interval(geomean(est),[geomean(row) for row in zip(*samples,strict=True)])
                results[phase][m] = dict(lower_time=sum(x<1 for x in est),**result)
        groups[group] = dict(count=len(names),median_of_medians_ns=times_by_path,ratios=results)
    return dict(measurements=stats,groups=groups)


def validate(path):
    raw = json.loads(gzip.decompress(path.read_bytes()))
    check(raw["schedule"]==schedule() and raw["catalogs"]=={g:filehash(catalog(g)) for g in GROUPS},"schedule")
    check(raw["host"]["tmp"]=="tmpfs" and len(raw["host"]["affinity"])==1,"host environment")
    check(set(raw["objects"])=={k+"-"+cc+".o" for k in ("batch","live") for cc in ("gcc","tcc")},"objects")
    for name,entry in raw["objects"].items():
        text,header = library(name.startswith("live-"))
        check(entry["library"]==sha(text) and entry["header"]==sha(header) and entry["build_ns"]>0
              and entry["size"]>0 and len(bytes.fromhex(entry["sha256"]))==32,"object identity")
    items = dict(jobs(GROUPS))
    check(raw["jobs"]=={k:v.describe() for k,v in items.items()} and len(raw["rounds"])==ROUNDS,"jobs")
    cases = {p:json.loads((ROOT/p/"cases.json").read_bytes()) for p in ("study","extra","live")}
    times = {key:[] for key in items}
    for i,sequence in layout(items):
        if i<0:
            continue
        for (key,order),(seen,row) in zip(sequence,raw["rounds"][i],strict=True):
            app = items[key]
            expected = cases[app.panel][app.target]["workload"]["expected"]
            check(key==seen and order==row["order"],"ordering changed")
            check(row["status"]==0 and row["output"]==expected,"missing verification")
            check(row["ns"].keys()==set(PHASES) and row["binaries"].keys()==set(KEYS),"method coverage")
            for method,(size,digest) in row["binaries"].items():
                check(0<size<=512*1024 and len(bytes.fromhex(digest))==32,"invalid executable")
                if method=="direct":
                    check(size==len(app.image) and digest==sha(app.image),"different machine code")
            for phase in PHASES:
                check(set(row["ns"][phase])==set(KEYS) and all(isinstance(t,int) and 0<t<10**12
                      for t in row["ns"][phase].values()),"invalid timing")
            times[key].append(row["ns"])
    return dict(**summarize(items,times),raw=filehash(path),runs=ROUNDS*len(items)*len(KEYS),
                warmups=WARMUPS*len(items)*len(KEYS),programs=len(items),host=raw["host"],
                objects=raw["objects"],wall_ns=raw["wall_ns"])


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("check","register","smoke","collect","summary"))
    cli.add_argument("--raw",type=Path,default=RAW)
    cli.add_argument("--summary",type=Path,default=RESULTS)
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    if args.action=="smoke":
        smoke()
    elif args.action=="collect":
        collect(args.raw.resolve())
    elif args.action=="summary":
        result = validate(args.raw)
        record(args.summary.resolve(),encode(result),args.create)
        print(result["programs"],"programs",result["runs"],"verified measured executions")
    else:
        print(schedule(args.action=="register"))
