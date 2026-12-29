#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Freeze a call-count transfer, make one new observation and score a five-kernel comparison."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from formatter_fit import FNS, KINDS, PAIRS, design, effects, fit, rates, rounded, update
from learn import ledger, units
from memory import freeze as freeze_history
from run import boot
from surface import ROOT, Surface, amount, compare_runtime, digest, load_gz, read, rfloat, save, tag, trial

KEYS=("base","digits","pairwrite","stack","reportpair")
SEQUENCE=[KEYS[i:]+KEYS[:i] for i in range(5)]+[KEYS[::-1],("reportpair","digits","base","stack","pairwrite")]
STORE=Path("models/formatter-transfer")
LOG="formatter-transfer"
RESULT=Path("results/formatter-kernel.json")
PRIOR=STORE/"design.json"
LOCK=STORE/"forecast.json"
AFTER=STORE/"updated.json"
POLICY=STORE/"policy.json"
SCRIPTS=("tools/formatter_fit.py","tools/formatter_transfer.py","tools/format_build.py")


def policy(root):
    native=read(root/"results/counter-native.json")
    if not native["decision"]["investigate"]:
        raise ValueError("native screening rule did not select this change")
    return dict(native=tag(native),programs={k:digest(root/k) for k in SCRIPTS},
                baseline=read(root/"builds/base/build.json")["image"],
                patches={k:digest(root/"patches"/(k+".patch")) for k in KEYS[1:]},
                specs={k:digest(root/"config"/(k+".json")) for k in ("pairwrite","reportpair")},
                sequence=SEQUENCE,inputs=list(FNS),cost="signed percentage of reference events, negative means lower",
                training="Only the 25 earlier training jobs of pairwrite versus digits supply substitution labels.",
                target="Apply the substitution to stack. Compare reportpair with stack on all ten reserved jobs.",
                score="Mean absolute error in percentage points on the ten reserved jobs.",
                primary="Report median matched changes on all 35 jobs, monitoring, utilities and the other jobs. Use all seven groups.",
                interaction="Cost difference of reportpair minus stack and pairwrite minus digits, divided by base.")


def put(root,rel,doc,writing=False):
    if writing:
        save(root/rel,doc)
    if tag(read(root/rel))!=tag(doc):
        raise ValueError("different transfer record "+str(rel))
    return doc


def medians(s,key,folders):
    runs=[trial(s.root,key,key+"/"+folder) for folder in folders]
    for row in runs:
        compare_runtime(s.baseline[0],row)
    return np.median([amount(t,s.ids) for t in runs],axis=0),[tag(t) for t in runs]


def prepare(s):
    root=s.root
    journal={}
    for r in ledger(root):
        if r["build"]=="reportpair":
            break
        journal[r["build"]]=r
    if set(KEYS[:-1])-set(journal):
        raise ValueError("missing earlier observed kernels")
    images={k:read(root/"builds"/k/"build.json") for k in KEYS}
    for k,m in images.items():
        if (k!="reportpair" and journal[k]["update"]["image"]!=m["image"]
                or m["image"]!=digest(root/"builds"/k/"bzImage")
                or m["config"]!=images["base"]["config"]
                or m["modules"]!=images["base"]["modules"]):
            raise ValueError("different kernel, configuration or module set")
    if len({m["image"] for m in images.values()})!=len(KEYS):
        raise ValueError("missing distinct treatment")
    seq="fs/seq_file.c"
    others={"fs/proc/task_mmu.c","net/ipv4/proc.c"}
    for a,b in (("digits","stack"),("pairwrite","reportpair")):
        if (set(images[a]["changed"])!={seq} or set(images[b]["changed"])!=others|{seq}
                or images[a]["delta"][seq]!=images[b]["delta"][seq]):
            raise ValueError("the two contexts must have identical sequence code")
    if any(images["stack"]["delta"][f]!=images["reportpair"]["delta"][f] for f in others):
        raise ValueError("changed network or mapping logic")
    if digest(root/"notes/counter-samples/pairwrite.c")!=images["pairwrite"]["delta"][seq]:
        raise ValueError("kernel and user-space formatter edits differ")
    train=s.train.tolist()
    donors={}
    def previous(key,folders):
        means,records=medians(s,key,folders)
        donors[key]=records
        return means
    screens=["m01","m02","m03"]
    a=previous("digits",screens)
    b=previous("pairwrite",screens)
    c=previous("stack",[f"p{i:02d}-change" for i in range(1,10)])
    samples=100*(b[train]/a[train]-1)
    profiles={}
    def matrix(key,counts):
        path=root/"results"/key/"fields.json.gz"
        profiles[key]=digest(path)
        return rates(load_gz(path),s.ids,counts)
    x=matrix("digits",a)
    z=matrix("stack",c)
    model=design(x[train],samples,z,s.noise,s.cost,train,s.ids)
    return dict(policy=tag(policy(root)),inputs=s.input_hash,order=s.ids,
                earlier={k:journal[k]["hash"] for k in KEYS[:-1]},
                images={k:m["image"] for k,m in images.items()},
                split=dict(train=[s.ids[i] for i in train],reserved=[s.ids[i] for i in s.test]),
                donor=donors,profiles=profiles,training=[rounded(row) for row in x[train]],
                target=[rounded(row) for row in z],observations=rounded(samples),model=model)


def guest(s,key,folder,runtime,selection=None):
    root=s.root
    rel=LOG+"/"+folder
    dest=root/"logs"/rel
    requested=None if selection is None else ["noop",selection]
    if runtime and not (dest/"trial.json").exists():
        boot(root/"builds"/key/"bzImage",runtime,dest,"measure",
             "all" if requested is None else ",".join(requested),timeout=7200)
    data=trial(root,key,rel,require_full=requested is None)
    if requested and list(data["cases"])!=requested:
        raise ValueError("different probe job")
    compare_runtime(s.baseline[0],data,partial=requested is not None)
    return data


def probe(s,plan,runtime):
    pick=plan["model"]["job"]
    if pick not in plan["split"]["train"]:
        raise ValueError("a held-out job cannot be a probe")
    keys=PAIRS["combined"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b=pool.map(lambda key:guest(s,key,"probe-"+key,runtime,pick),keys)
    compare_runtime(a,b)
    y=rfloat(100*(b["cases"][pick]["kernel"]/a["cases"][pick]["kernel"]-1))
    events=sum(t["cases"][pick][field] for t in (a,b) for field in ("kernel","user"))
    return dict(design=tag(plan),job=pick,records=[tag(a),tag(b)],events=events,
                prediction=update(plan["model"],y))


def score(s,plan,lock,counts,manifest):
    pred=lock["prediction"]
    rows={name:effects(counts,[j]) for j,name in enumerate(s.ids)}
    groups={"all":list(range(len(s.ids))),"reserved":s.test.tolist()}
    groups["monitor"]=[i for i,c in enumerate(s.rows) if c["group"]=="monitor"]
    groups["utilities"]=[i for i,c in enumerate(s.rows) if c["group"]=="utilities"]
    groups["other"]=[i for i,c in enumerate(s.rows) if c["group"] not in ("monitor","utilities")]
    y=[rows[k]["kernel"]["combined"]["cost_pct"] for k in s.ids]
    def mae(indices):
        return {k:rfloat(np.mean([abs(pred[k][i]-y[i]) for i in indices]))
                for k in ("zero","prior","one","guarded")}
    elapsed=sum(counts[key]["total"][i][j] for key in PAIRS["combined"]
                for i in range(len(SEQUENCE)) for j in groups["all"])
    tests=[i for i in range(len(s.ids)) if i!=plan["model"]["selected"]]
    return dict(locked=tag(lock),trials=manifest,jobs=rows,model=pred,
                groups={k:effects(counts,v) for k,v in groups.items()},
                errors=dict(reserved=mae(s.test),other_jobs=mae(tests)),
                primary=s.ids,one_job_events=lock["events"],seven_pair_events=elapsed)


def refit(s,plan,outcome):
    x=np.array(plan["training"]+plan["target"])
    y=plan["observations"]+[outcome["jobs"][k]["kernel"]["combined"]["cost_pct"] for k in s.ids]
    noise=np.concatenate((s.noise[s.train]*np.sqrt(2/3),s.noise*np.sqrt(2/7)))
    coef,cov=fit(x,y,noise)
    return dict(after=tag(outcome),terms=list(KINDS),count=len(y),coefficients=rounded(coef),
                covariance=[rounded(row) for row in cov])


def execute(phase,runtime=None,jobs=2,root=ROOT):
    writing=phase!="verify"
    if phase=="policy" and not (root/POLICY).exists() and any(
            (root/"logs"/k).is_dir() for k in ("pairwrite","reportpair",LOG)):
        raise ValueError("policy must precede the new kernel trials")
    rule=put(root,POLICY,policy(root),phase=="policy")
    print("Formatter comparison policy",tag(rule),flush=True)
    if phase=="policy":
        return rule
    s=Surface(root)
    units(root,"reportpair")
    if phase=="probe" and not (root/PRIOR).exists():
        if (any(read(p)["mode"]=="measure" for p in (root/"logs/reportpair").glob("*/trial.json"))
                or (root/"logs"/LOG).exists()):
            raise ValueError("design must precede combined trials")
        freeze_history("reportpair",root)
    plan=put(root,PRIOR,prepare(s),phase=="probe")
    print("Selected",plan["model"]["job"],tag(plan),flush=True)
    if not (root/LOCK).exists() and (phase!="probe" or any((root/"logs"/LOG).glob("group-*"))):
        raise ValueError("forecast must precede confirmation")
    lock=put(root,LOCK,probe(s,plan,runtime if phase=="probe" else None),phase=="probe")
    print("Frozen predictions",tag(lock),flush=True)
    if phase=="probe":
        return lock
    if not any(e["build"]=="reportpair" for e in ledger(root)):
        raise ValueError("complete the independent screen first")
    manifest=[]
    counts={key:dict(kernel=[],total=[]) for key in KEYS}
    for i,order in enumerate(SEQUENCE,1):
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            results=pool.map(lambda key:guest(s,key,f"group-{i:02d}-{key}",runtime if writing else None),order)
            controlled=dict(zip(order,results))
        manifest.append({key:tag(d) for key,d in controlled.items()})
        for key,d in controlled.items():
            compare_runtime(controlled["base"],d)
            for field in ("kernel","total"):
                counts[key][field].append([d["cases"][n]["kernel"]+(d["cases"][n]["user"] if field=="total" else 0)
                                           for n in s.ids])
        print("Verified full group",i,flush=True)
    out=put(root,RESULT,score(s,plan,lock,counts,manifest),writing)
    put(root,AFTER,refit(s,plan,out),writing)
    print("Reserved errors",out["errors"]["reserved"],flush=True)
    return out


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("phase",choices=("policy","probe","confirm","verify"))
    ap.add_argument("--runtime",type=Path)
    ap.add_argument("-j",type=int,default=2)
    opt=ap.parse_args()
    if opt.phase in ("probe","confirm") and not opt.runtime:
        ap.error("supply the ordinary guest runtime")
    execute(opt.phase,opt.runtime,opt.j)
