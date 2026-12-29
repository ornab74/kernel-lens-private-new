#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Separate native thread-time study of the extracted page classifier only."""
import argparse
from hashlib import sha256
from pathlib import Path
import platform
from statistics import median
import subprocess
import tempfile
import resource
import time

import numpy as np
from policy import stage_patch
from surface import ROOT,digest,read,rfloat,save,tag
import zramdata as zd
from zpages_check import KEY,SOURCE,CHECKS,function
from zramstudy import FEATURES,matrix

COUNT=8
LOG=Path("logs/zpages/native")
CODE="tests/zram-host.c"
PLAN="models/zpages/native-plan.json"
LOCK="models/zpages/native-predictions.json"
FINAL="models/zpages/native-after.json"
RESULT="results/zpages/native.json"
FLAGS=["-std=gnu11","-O2","-Wall","-Wextra","-Werror","-fno-tree-vectorize",
       "-fno-strict-aliasing","-fno-toplevel-reorder"]
HOLDOUT=[*zd.REAL,*zd.CHECKS]
ORDERS=[["original","revised"],["revised","original"]]


def validate(raw,data,start):
    x=np.frombuffer(data,dtype="<u8").reshape(-1,zd.PAGE//8)
    matched=np.all(x==x[:,:1],axis=1)
    key=(int(matched.sum()),int(np.sum(x[matched,0],dtype=np.uint64)))
    rows=[]
    for i,line in enumerate(raw.splitlines()):
        values=list(map(int,line.split()))
        if len(values)!=9:
            raise ValueError("missing native fields")
        number,offset,turns,same,total,*times=values
        if (number!=i or offset!=(i+2*start)%4 or (same,total)!=key or
                not 1<=turns<=1<<20 or turns&(turns-1) or min(times)<=0):
            raise ValueError("inconsistent native iteration, readback or duration")
        rows.append([v/turns for v in times])
    if len(rows)!=COUNT or len({int(l.split()[2]) for l in raw.splitlines()})!=1:
        raise ValueError("incomplete or unequal repetition counts")
    return rows


def stats(runs,pages):
    if len(runs)!=2*COUNT or pages<=0:
        raise ValueError("missing native pair")
    change,noise,saved=[],[],[]
    for a,b,c,d in runs:
        change.append(100*(b/a-1))
        noise.append(100*(d/c-1))
        saved.append((a-b)/pages)
    return dict(pages=pages,paired=len(runs),faster=sum(d<0 for d in change),
                baseline_ns_page=rfloat(median(v[0] for v in runs)/pages),
                edited_ns_page=rfloat(median(v[1] for v in runs)/pages),
                cost_pct=rfloat(median(change)),min_pct=rfloat(min(change)),max_pct=rfloat(max(change)),
                layout_pct=[rfloat(median(v)) for v in (change[:COUNT],change[COUNT:])],
                saved_ns_page=rfloat(median(saved)),
                control_pct=rfloat(median(noise)),
                absolute_control_pct=rfloat(median(abs(v) for v in noise)),
                ratios=list(map(rfloat,change)),same_code=list(map(rfloat,noise)))


def fit(rows,fields,names):
    features=matrix(fields,names)
    y=[rows[k]["saved_ns_page"] for k in names]
    coef,_,rank,_=np.linalg.lstsq(features,np.asarray(y),rcond=None)
    if rank!=3:
        raise ValueError("insufficient native calibration")
    return dict(features=FEATURES,names=list(names),savings_ns=y,weights=list(map(rfloat,coef)))


def predict(model,fields,names):
    if set(names)&set(model["names"]) or model["features"]!=FEATURES:
        raise ValueError("overlapping native test rows")
    values=matrix(fields,names)@np.asarray(model["weights"])
    return dict(zip(names,map(rfloat,values),strict=True))


def extract(src,target,root=ROOT):
    original,edited=stage_patch(root,src,KEY)
    checked=read(root/CHECKS)
    versions={}
    for key,content in (("original",original[SOURCE]),("revised",edited[SOURCE])):
        if sha256(content).hexdigest()!=checked["original" if key=="original" else "changed"]:
            raise ValueError("different kernel input "+key)
        versions[key]="__attribute__((noipa, aligned(64)))\n"+function(content,key)
    files=[]
    hashes=[]
    for index,order in enumerate(ORDERS):
        header=target/"zpages.h"
        header.write_text("\n".join(versions[n] for n in order)+"\n")
        program=target/("zbench"+str(index))
        subprocess.run(["gcc",*FLAGS,"-I"+str(target),root/CODE,"-o",program],check=True)
        text=subprocess.check_output(["nm","-n",program],text=True)
        linked=[line.split()[-1] for line in text.splitlines() if line.split()[-1] in versions]
        if linked!=order:
            raise ValueError("compiler did not keep the requested layout")
        files.append(program)
        hashes.append(dict(header=digest(header),executable=digest(program),order=order))
    return files,hashes


def policy(root):
    return dict(schema=1,count_per_layout=COUNT,layout=ORDERS,training=list(zd.PROBES),
                real=list(zd.REAL),controls=list(zd.CHECKS),flags=FLAGS,
                clock="CLOCK_THREAD_CPUTIME_ID",manifest=digest(root/zd.MANIFEST),
                checks=digest(root/CHECKS),harness=digest(root/CODE),
                code=digest(root/"tools/native_pages.py"),
                metric="Median percent change in paired time for one scan of all six inputs. Negative is lower.",
                forecast="Median thread nanoseconds saved per page for each of the six held-out inputs.",
                scope="Userspace classifier only, excluding compression, block I/O, kernel and VM overhead.")


def name(path,busy):
    return Path(str(path).replace("native","native-during-build")) if busy else Path(path)


def collect(key,raw,programs,root,busy):
    log=name(LOG,busy)
    result=[]
    hashes={}
    for i in range(2):
        path=root/log/(key+"-"+str(i)+".txt")
        if programs and not path.exists():
            def cpu_us():
                r=resource.getrusage(resource.RUSAGE_CHILDREN)
                return round((r.ru_utime+r.ru_stime)*1e6)
            before=cpu_us()
            start=time.monotonic_ns()
            data=subprocess.check_output([programs[i],str(len(raw)//zd.PAGE),
                                          str(COUNT),str(i)],input=raw)
            usage={"wall_ns":time.monotonic_ns()-start,"cpu_us":cpu_us()-before}
            validate(data,raw,i)
            save(path.with_suffix(".json"),usage)
            path.parent.mkdir(exist_ok=True,parents=True)
            with path.open("xb") as f:
                f.write(data)
        result.extend(validate(path.read_bytes(),raw,i))
        usage=read(path.with_suffix(".json"))
        if min(usage["wall_ns"],usage["cpu_us"])<=0:
            raise ValueError("missing compiler-load context")
        hashes[str(i)]=dict(pairs=digest(path),usage=usage)
    return result,hashes


def summary(groups,series,fields):
    if not groups:
        raise ValueError("empty native aggregation")
    by_iteration=[[sum(series[k][i][slot] for k in groups) for slot in range(4)]
                  for i in range(2*COUNT)]
    return stats(by_iteration,sum(fields[k]["pages"] for k in groups))


def study(root=ROOT,src=None,smoke=False,busy=False):
    write=src is not None
    planfile,lockfile,logfile,resultfile,finalfile=[name(p,busy) for p in (PLAN,LOCK,LOG,RESULT,FINAL)]
    context="during kernel builds" if busy else "no concurrent lab jobs"
    settings=dict(policy(root),condition=context)
    data=zd.load(root)
    fields=read(root/zd.MANIFEST)["images"]
    def record(name,item):
        if write:
            save(root/name,item)
        if read(root/name)!=item:
            raise ValueError("native record differs "+name)
    with tempfile.TemporaryDirectory() as d:
        compiled=None
        if write:
            compiled,binaries=extract(src,Path(d),root)
            if smoke:
                for i,program in enumerate(compiled):
                    item=data["early"]
                    output=subprocess.check_output([program,str(len(item)//zd.PAGE),
                                                    str(COUNT),str(i)],input=item)
                    validate(output,item,i)
                print("Both executable orders and output controls passed.")
                return
            plan=dict(settings=settings,machine=platform.machine(),
                      compiler=subprocess.check_output(["gcc","--version"],text=True).splitlines()[0],
                      binaries=binaries)
            save(root/planfile,plan)
        plan=read(root/planfile)
        if plan["settings"]!=settings or [r["order"] for r in plan["binaries"]]!=ORDERS:
            raise ValueError("different native protocol")
        trials={}
        observations={}
        hashes={}
        def gather(names):
            for n in names:
                if n in trials:
                    raise ValueError("duplicate native measurement")
                trials[n],hashes[n]=collect(n,data[n],compiled,root,busy)
                observations[n]=stats(trials[n],fields[n]["pages"])
        gather(zd.PROBES)
        initial=fit(observations,fields,list(zd.PROBES))
        predictions=predict(initial,fields,HOLDOUT)
        if not (root/lockfile).exists() and any((root/logfile/(k+"-"+str(i)+".txt")).exists()
                                           for k in HOLDOUT for i in range(2)):
            raise ValueError("native observations appeared before the forecast")
        lock=dict(plan=tag(plan),fit=initial,probes=tag(hashes),predicted_ns_page=predictions)
        record(lockfile,lock)
        print("Frozen native model",tag(lock),flush=True)
        gather(HOLDOUT)
    groups={"real":list(zd.REAL),"without_volume":[n for n in zd.REAL if n!="volume"],
            "no_uniform":[n for n in zd.REAL if fields[n]["same"]==0]}
    combined={k:summary(names,trials,fields) for k,names in groups.items()}
    def error(pred):
        return rfloat(np.mean([abs(observations[n]["saved_ns_page"]-pred[n]) for n in zd.REAL]))
    usage=[r["usage"] for orders in hashes.values() for r in orders.values()]
    share=sum(v["cpu_us"] for v in usage)*1000/sum(v["wall_ns"] for v in usage)
    result=dict(lock=tag(lock),artifacts=hashes,rows=observations,inputs=groups,groups=combined,
                condition=context,cpu_share=rfloat(share),
                error_ns_page=error(predictions),zero_ns_page=error(dict.fromkeys(zd.REAL,0)))
    record(resultfile,result)
    record(finalfile,dict(labels=tag(result),fit=fit(observations,fields,list(zd.JOBS))))
    print("Native classifier cost",combined["real"]["cost_pct"],"%, error",result["error_ns_page"],
          "ns/page, no-change error",result["zero_ns_page"],flush=True)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,help="collect fresh measurements in a new record directory")
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--during-build",action="store_true",help="label an independent sensitivity run while compilers are active")
    args=parser.parse_args()
    if args.smoke and not args.source:
        parser.error("pass --source for the compiler smoke test")
    study(src=args.source,smoke=args.smoke,busy=args.during_build)
