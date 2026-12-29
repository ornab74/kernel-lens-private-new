#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Lock and evaluate two unsigned decimal formatting edits with actual guest counter mixes."""
import argparse
from hashlib import sha256
from pathlib import Path
import runpy
import tempfile

from counter_code import CHECKS, FLAGS, HARNESS, NAMES, ORDERS, SCHEDULE, build, compare_patch, hashed, parse, program, run
from counter_rows import BUILD, NET, NOTES, NAMES as FILES, SEQ, cases, describe, split
from counter_fit import FEATURES, PENALTY, aggregate, label, model, predict, score, screen, summary
from report_samples import LOG as CAPTURE
from surface import ROOT, digest, read, save, tag

CALLS=1200000
CYCLES=2
GROUPS=4
CODE=("tools/native_counters.py","tools/counter_fit.py","tools/counter_rows.py",
      "tools/counter_code.py","tools/report_samples.py","guest/report-samples.sh",CHECKS,HARNESS)
LOG=Path("logs/counter-native")
STORE=Path("models/counter-native")
PLAN=STORE/"plan.json"
LOCK=STORE/"predictions.json"
OBS=Path("results/counter-native.json")
REFIT=STORE/"after.json"


def pin(file,value,writing):
    if writing:
        save(file,value)
    if tag(read(file))!=tag(value):
        raise ValueError("different counter evidence "+str(file))


def prefix(key,order,cycle):
    return int(sha256(f"{key}/{order}/{cycle}".encode()).hexdigest(),16)%GROUPS


def design(root,fields):
    groups={k:dict(**describe(rows),split=split(k)) for k,rows in sorted(fields.items())}
    if {kind:sum(r["split"]==kind for r in groups.values())
            for kind in ("train","reserved","control")}!={"train":12,"reserved":28,"control":4}:
        raise ValueError("changed predeclared split")
    return dict(schema=1,script={f:digest(root/f) for f in CODE},
                captures={k:digest(root/CAPTURE/k/"receipt.json") for k in BUILD},
                callers=digest(root/"builds/stack/source"/NET),
                programs={k:hashed(program(k,root)) for k in ORDERS},
                sources={k:digest(f) for k,f in (("original",root/NOTES/SEQ),
                         ("digits",root/"builds/digits/source"/SEQ),
                         ("pairwrite",root/NOTES/"pairwrite.c"))},
                patches={k:digest(root/"patches"/(k+".patch")) for k in ("digits","pairwrite")},
                groups=groups,flags=FLAGS,layouts=ORDERS,variants=NAMES,schedule=SCHEDULE,
                calls=CALLS,cycles=CYCLES,groups_per_cycle=GROUPS,clock="CLOCK_THREAD_CPUTIME_ID",
                learning=dict(terms=FEATURES,penalty=PENALTY,target="median cost change in percent",
                              metric="equal sample mean absolute error in percentage points on reserved samples"),
                target="Sum CPU estimates for one replay of every field in the 28 reserved samples, then take the median over 16 sweeps. Negative changes mean lower cost.",
                screen="Investigate the new pairwrite kernel change if reserved CPU falls by more than both 1% and the median absolute control difference, with at least six of eight decreases in each program layout.",
                limits="Unprivileged x86-64 functions with user-space shims. Network fields model the unsigned reporting calls in the edited IPv4 source. No profiling of the full kernel, wall clock or service throughput.")


def programs(root,tmp,writing,rebuild):
    programs={}
    compare_patch(tmp,root)
    for order in ORDERS:
        path=root/LOG/(order+".json")
        if writing or rebuild:
            binary,info=build(tmp,order,root)
            pin(path,info,writing)
            programs[order]=binary
        info=read(path)
        if (info["code"]!=hashed(program(order,root)) or info["flags"]!=FLAGS or
                info["order"]!=list(NAMES if order=="forward" else NAMES[::-1])
                or info["sizes"]["original"]!=info["sizes"]["control"]):
            raise ValueError("inconsistent compiler receipt")
    return programs


def observe(root,exes,plan,items,keys,write):
    logs={}
    times={k:[] for k in keys}
    for order in ORDERS:
        build_id=tag(read(root/LOG/(order+".json")))
        for cycle in range(CYCLES):
            # Each subprocess times all four implementations for a single sample.
            for k in sorted(keys,key=lambda name:hashed(f"{name}|{order}|{cycle}".encode())):
                start=prefix(k,order,cycle)
                name=k.replace("/","-")+"-"+order+"-"+str(cycle)
                path=root/LOG/"observations"/(name+".json")
                info=dict(record=tag(plan["groups"][k]),program=build_id,case=k,
                          layout=order,cycle=cycle,offset=start,calls=CALLS,groups=GROUPS)
                if write and not path.exists():
                    data=run(exes[order],items[k],start,CALLS,GROUPS)
                    parse(data,items[k],start,CALLS,GROUPS)
                    save(path,dict(info=info,**data))
                doc=read(path)
                if doc["info"]!=info:
                    raise ValueError("different timing conditions "+name)
                logs[name]=tag(doc)
                for row in parse(doc,items[k],start,CALLS,GROUPS):
                    times[k].append({v:x["ns"]/x["calls"] for v,x in row.items()})
    return times,logs


def result(plan,lock,times,logs):
    index=plan["groups"]
    test=[k for k in index if index[k]["split"]=="reserved"]
    real=[k for k in index if index[k]["split"]!="control"]
    rows={k:summary(v) for k,v in times.items()}
    subsets={"reserved":test,"all_samples":real,"base":[k for k in real if k.startswith("base/")],
             "broadbase":[k for k in real if k.startswith("broadbase/")],
             "after_network":[k for k in real if k.split("/")[1]=="network"],
             "without_network_files":[k for k in test if k.split("/")[-1] in ("memory","stat","vmstat")]}
    for name in FILES:
        subsets[name]=[k for k in real if k.endswith("/"+name)]
    totals={name:aggregate(index,times,values) for name,values in subsets.items()}
    return dict(inputs=tag(plan),lock=tag(lock),observations=tag(logs),
                samples=rows,totals=totals,accuracy=score(index,rows,lock,test),
                decision=screen(totals["reserved"]))


def study(mode="verify",root=ROOT,rebuild=False):
    values=cases(root)
    plan=design(root,values)
    writing=mode in ("train","test")
    if mode=="train" and not (root/PLAN).exists() and (root/LOG/"observations").exists():
        raise ValueError("plan must precede measurements")
    pin(root/PLAN,plan,mode=="train")
    idx=plan["groups"]
    train=[k for k in idx if idx[k]["split"]=="train"]
    new=[k for k in idx if k not in train]
    if not (root/LOCK).exists():
        if mode!="train":
            raise ValueError("lock predictions before testing")
        for k in new:
            if any((root/LOG/"observations").glob(k.replace("/","-")+"-*.json")):
                raise ValueError("test outcomes present before lock")
    with tempfile.TemporaryDirectory() as tmp:
        exes=programs(root,Path(tmp),writing,rebuild)
        checks=root/LOG/"boundaries.json"
        if mode=="train" or rebuild:
            suite=runpy.run_path(str(root/CHECKS))
            pin(checks,suite["check"](root/NOTES,root/NOTES/"pairwrite.c"),mode=="train")
        detail=read(checks)
        if (detail["cases"]!=5675670 or detail["cases"]!=detail["complete"]+detail["overflow"] or
                detail["candidate"]!=plan["sources"]["pairwrite"] or
                detail["upstream"]!=plan["sources"]["original"]):
            raise ValueError("wrong boundary study")
        print("Native protocol",tag(plan),flush=True)
        timings,logs=observe(root,exes,plan,values,train,mode=="train")
        fit=model(idx,train,{k:label(timings[k]) for k in train})
        locked=dict(plan=tag(plan),training=tag(logs),model=fit,boundaries=tag(detail),
                    predictions={k:predict(fit,idx[k]) for k in new})
        pin(root/LOCK,locked,mode=="train")
        print("Locked on",len(train),"samples",tag(locked),flush=True)
        if mode=="train":
            return locked
        measured,extra=observe(root,exes,plan,values,new,mode=="test")
    timings.update(measured)
    logs.update(extra)
    expected={p.stem for p in (root/LOG/"observations").iterdir() if p.suffix==".json"}
    if set(logs)!=expected:
        raise ValueError("untracked or missing native observations")
    doc=result(plan,locked,timings,logs)
    pin(root/OBS,doc,mode=="test")
    # Only measured guest distributions may influence future forecasts.
    retained=[k for k in idx if idx[k]["split"]!="control"]
    refit=model({k:dict(idx[k],split="train") for k in retained},retained,
                {k:label(timings[k]) for k in retained})
    pin(root/REFIT,dict(after=tag(doc),model=refit),mode=="test")
    print("Reserved results",doc["totals"]["reserved"],flush=True)
    print("Errors",doc["accuracy"],doc["decision"],flush=True)
    return doc


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode",choices=("train","test","verify"))
    ap.add_argument("--rebuild",action="store_true",help="also check GCC outputs and rerun the boundary sweep")
    opt=ap.parse_args()
    study(opt.mode,rebuild=opt.rebuild)
