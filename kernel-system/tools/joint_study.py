#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Measure the combined effect of an optimized built-in image and an edited driver.

Use only earlier driver observations and fresh ordinary-driver calibrations
before predicting the held-back combination. Keep all four physical systems
separate. Each observation has its own VM, module set, trial and readback.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import io
from pathlib import Path
from statistics import mean,median

import numpy as np
from modules import sha
from surface import ROOT,read,save,tag,digest,rfloat
from joint_build import BASE,KERNEL,DRIVER,JOINT,SYSTEMS,composition,RECEIPT,TRACE
from learn import identity,units,ledger,append
import zdrive
import zramstudy as prior
import zramguest
import components_map

PROTOCOL="config/joint.json"
LOCK="models/joint/forecast.json"
FINAL="models/joint/after.json"
RESULT="results/joint/observed.json"
RAW="results/joint/counts.csv"
LOG=Path("logs/joint/mounted")
FILES=("tools/joint_study.py","tools/joint_build.py","tools/zdrive.py","tools/zramstudy.py","tools/zramguest.py")
JOBS=zdrive.JOBS
SCORED=zdrive.SCORED
N=7
PAIRS={"combined":(BASE,JOINT),"kernel":(BASE,KERNEL),"driver":(BASE,DRIVER),
       "driver_on_kernel":(KERNEL,JOINT),"kernel_on_driver":(DRIVER,JOINT)}
ESTIMATES=("model","observed_driver","kernel_only","zero")


def protocol(root,original):
    proof=read(root/RECEIPT)
    if proof!=composition(root):
        raise ValueError("unverified combined kernel")
    previous=read(root/zdrive.FINAL)
    if (previous["evaluation"]!=tag(read(root/zdrive.RESULT)) or len(previous["order"])!=16 or
            previous["features"]!=prior.FEATURES or previous["order"][-len(SCORED):]!=SCORED):
        raise ValueError("different driver training data")
    return dict(schema=1,systems=list(SYSTEMS),edges={k:list(v) for k,v in PAIRS.items()},
                calibration=N,groups=N,scored=SCORED,labels=JOBS,identity=tag(proof),
                guest=tag(original),source=tag(previous),code={p:digest(root/p) for p in FILES},
                design="Rotate the launch order. Reuse job inputs, never a measurement boot. Verify every output after a read-only remount.",
                prediction="Add the earlier model's estimated instruction saving to each calibration pair's kernel-only saving. Take the median percentage per job. Git has no input features.",
                estimand="Median paired instruction change. For each group report (joint - kernel - driver + original) / original times 100. Positive interactions cost more than an additive model.",
                scope="Generalization to a new combination on known data. The repeated groups are descriptive, with no statistical independence assumption.")


def positions(keys,number):
    seq=list(keys)
    if number<1 or len(seq) not in (2,4) or len(seq)!=len(set(seq)):
        raise ValueError("invalid set of test conditions")
    offset=(number-1)%len(seq)
    if (number-1)//len(seq)%2:
        seq.reverse()
    return seq[offset:]+seq[:offset]


class Trial:
    def __init__(self,root,runtime=None):
        self.root=root
        self.runtime=runtime
        self.lab=zdrive.Mounted(root,runtime)
        self.contract=protocol(root,self.lab.plan)
        prior.materialize(root,runtime,PROTOCOL,self.contract)
        self.lab.builds.update({k:zramguest.module_set(k,root) for k in (KERNEL,JOINT)})
        self.checks=read(root/zdrive.LOG/"original/trial.json")["checks"]
        for k,(image,modules,names) in self.lab.builds.items():
            if not names or (image,modules["zram"])!=tuple(read(root/RECEIPT)["systems"][k][x] for x in ("image","driver")):
                raise ValueError("missing driver or trace markers")

    def visit(self,key,phase,number):
        mode="profile" if phase=="trace" else "measure"
        image,modules,names=self.lab.builds[key]
        label=f"{phase}-{number:02d}-{key}"
        path=self.root/LOG/label
        extra=zdrive.suffix(self.root,key,mode,self.lab.inputs,names)
        context=dict(schema=1,suite="zram-joint",build=key,image=image,cpus=1,mode=mode,trial=label,
                     plan=tag(self.contract),modules=modules,extra=sha(extra),
                     functions=tag(names) if mode=="profile" else None)
        output=path/"trial.json"
        receipt=path/"inputs.json"
        if not output.exists():
            if not self.runtime or (path.exists() and any(path.iterdir())):
                raise ValueError("missing or incomplete combination trial "+label)
            save(receipt,context)
            zdrive.boot(self.root/"builds"/key/"bzImage",self.runtime,extra,path,mode)
        if read(receipt)!=context:
            raise ValueError("changed experiment context")
        values=zdrive.parse(path,mode,self.lab.plan,self.lab.manifest,names)
        if values["checks"]!=self.checks:
            raise ValueError("different application output after remount")
        files=["inputs.json","serial.txt"]+(["counters.csv"] if mode=="measure" else [])
        trial=dict(**context,artifacts={f:digest(path/f) for f in files},**values)
        prior.materialize(self.root,self.runtime,output.relative_to(self.root),trial)
        return trial

    def group(self,phase,number,workers):
        keys=(BASE,KERNEL) if phase=="calibrate" else SYSTEMS
        with ThreadPoolExecutor(min(workers,len(keys))) as pool:
            tasks={k:pool.submit(self.visit,k,phase,number) for k in positions(keys,number)}
            results={k:tasks[k].result() for k in keys}
        if self.runtime:
            print("Verified",phase,number,"with",len(keys),"independent boots",flush=True)
        return results


def forecast(calibration,earlier,fields,previous):
    if len(calibration)!=N or any(set(r)!={BASE,KERNEL} for r in calibration):
        raise ValueError("unmatched prior or early access to a joint outcome")
    rates=prior.matrix(fields,SCORED)@np.asarray(earlier["coefficients"],dtype=float)
    estimates={k:{} for k in ESTIMATES}
    for name,rate in zip(SCORED,rates,strict=True):
        cost=previous["cases"][name]["kernel"]
        reused=median(a-b for a,b in zip(cost["before"],cost["after"],strict=True))
        for model,amount in (("model",rate*fields[name]["pages"]),("observed_driver",reused),("kernel_only",0)):
            changes=[]
            for group in calibration:
                a=group[BASE]["cases"][name]["kernel"]
                b=group[KERNEL]["cases"][name]["kernel"]
                if min(a,b)<=0:
                    raise ValueError("empty workload")
                changes.append(100*(a-b+amount)/a)
            estimates[model][name]=rfloat(median(changes))
        estimates["zero"][name]=0.
    return dict(pair_ids=[{k:tag(v) for k,v in g.items()} for g in calibration],
                driver=tag(earlier),observed=tag(previous),forecasts=estimates,withheld=["ze_pack"])


def freeze(test,workers):
    root=test.root
    if not (root/LOCK).is_file() and (root/LOG).exists() and any(
            not f.name.startswith("calibrate-") for f in (root/LOG).iterdir()):
        raise ValueError("joint observations appeared before the forecast")
    before=[test.group("calibrate",n,workers) for n in range(1,N+1)]
    frozen=forecast(before,read(root/zdrive.FINAL),test.lab.plan["fields"],read(root/zdrive.RESULT))
    frozen["protocol"]=tag(test.contract)
    prior.materialize(root,test.runtime,LOCK,frozen)
    if test.runtime:
        print("Locked before the joint measurements",tag(frozen),flush=True)
    return before,frozen


def describe(groups,names):
    if not names or len(names)!=len(set(names)) or set(names)-set(JOBS):
        raise ValueError("bad job list")
    pairs={}
    for key,(a,b) in PAIRS.items():
        pairs[key]=zdrive.describe([(g[a],g[b]) for g in groups],names)
    interaction={}
    for metric in ("kernel","total"):
        c,k,d=[pairs[x][metric] for x in ("combined","kernel","driver")]
        runs=[rfloat(100*(j-o-z+b)/b) for b,o,z,j in zip(
            c["before"],k["after"],d["after"],c["after"],strict=True)]
        interaction[metric]=dict(runs=runs,cost_pp=rfloat(median(runs)),
                                 median_abs_pp=rfloat(median(map(abs,runs))))
    return dict(pairs=pairs,interaction=interaction)


def score(before,groups,lock):
    if len(groups)!=N or len(before)!=N or any(set(g)!=set(SYSTEMS) for g in groups):
        raise ValueError("expected four matched conditions in every group")
    seen=set()
    all_trials=[v for g in [*before,*groups] for v in g.values()]
    for g in [*before,*groups]:
        for k,row in g.items():
            if (row["trial"] in seen or row["build"]!=k or row["checks"]!=all_trials[0]["checks"] or
                    row["mode"]!="measure" or row["plan"]!=lock["protocol"]):
                raise ValueError("trial repeated or mismatched")
            seen.add(row["trial"])
    if [{k:tag(v) for k,v in g.items()} for g in before]!=lock["pair_ids"]:
        raise ValueError("calibration changed after forecast")
    for name in zdrive.ORDER:
        u=[t["cases"][name]["user"] for t in all_trials]
        if min(u)<.9*median(u) or max(u)>1.1*median(u):
            raise ValueError("different user activity "+name)
    cases={k:dict(title=title,**describe(groups,[k])) for k,title in JOBS.items()}
    errors={}
    if set(lock["forecasts"])!=set(ESTIMATES):
        raise ValueError("different reference models")
    for key,pred in lock["forecasts"].items():
        if set(pred)!=set(SCORED):
            raise ValueError("scoring set changed")
        errors[key]=rfloat(mean(abs(cases[k]["pairs"]["combined"]["kernel"]["change_pp"]-pred[k]) for k in SCORED))
    return dict(lock=tag(lock),cases=cases,mae_pp=errors,n=N,
                groups={n:describe(groups,keys) for n,keys in zdrive.GROUPS.items()},
                trials=[{k:tag(v) for k,v in g.items()} for g in groups])


def update(earlier,images,fields,groups,result):
    data={**images,**fields}
    # Each new row is conditional on the optimized built-in image.
    # Kernel-only savings must never become a driver training target.
    names=list(earlier["order"])
    y=list(earlier["labels"])
    support=list(names)
    for k in SCORED:
        label=median(g[KERNEL]["cases"][k]["kernel"]-g[JOINT]["cases"][k]["kernel"] for g in groups)
        y.append(rfloat(label/fields[k]["pages"]))
        names.append(KERNEL+"/"+k)
        support.append(k)
    coef,_,rank,_=np.linalg.lstsq(prior.matrix(data,support),np.asarray(y,dtype=float),rcond=None)
    if rank!=3 or len(names)!=len(set(names)) or not np.isfinite(coef).all():
        raise ValueError("inconsistent post-evaluation updates")
    return dict(parent=tag(earlier),observed=tag(result),features=prior.FEATURES,order=names,
                labels=y,coefficients=list(map(rfloat,coef)),withheld=["ze_pack"])


def csv_rows(groups,lock):
    f=io.StringIO()
    out=csv.writer(f)
    out.writerow(["group","job","system","kernel","user","total","sectors","joint_forecast_savings_pp","trial_digest"])
    for n,g in enumerate(groups,1):
        for k in JOBS:
            for system in SYSTEMS:
                row=g[system]
                case=row["cases"][k]
                out.writerow([n,k,system,case["kernel"],case["user"],case["kernel"]+case["user"],
                             row["accounting"][k]["delta_sectors"],
                             lock["forecasts"]["model"].get(k,"") if system==JOINT else "",tag(row)])
    return f.getvalue().encode()


def study(root=ROOT,runtime=None,workers=2,calibrate=False):
    test=Trial(root,runtime)
    before,frozen=freeze(test,workers)
    if calibrate:
        return frozen
    groups=[test.group("test",i,workers) for i in range(1,N+1)]
    result=score(before,groups,frozen)
    traces=test.group("trace",1,workers)
    result["traces"]={k:dict(trial=tag(t),trace=t["trace"]) for k,t in traces.items()}
    updated=update(read(root/zdrive.FINAL),test.lab.manifest["images"],test.lab.plan["fields"],groups,result)
    prior.materialize(root,runtime,RESULT,result)
    prior.materialize(root,runtime,FINAL,updated)
    raw=csv_rows(groups,frozen)
    if runtime and not (root/RAW).exists():
        (root/RAW).write_bytes(raw)
    if (root/RAW).read_bytes()!=raw:
        raise ValueError("different joint CSV")
    if runtime:
        d=result["groups"]["all"]["pairs"]
        print("Measured savings", {n:v["kernel"]["change_pp"] for n,v in d.items()},flush=True)
        print("Errors",result["mae_pp"],flush=True)
    return dict(observed=tag(result),prediction=tag(frozen),updated=tag(updated),plan=tag(test.contract))


def evidence_files(root):
    return [*FILES,TRACE,PROTOCOL,"config/broad.config",components_map.path(root,JOINT).relative_to(root).as_posix()]


def register(root=ROOT):
    rows={e["build"]:e for e in ledger(root)}
    parents={k:rows[k]["hash"] for k in (KERNEL,DRIVER)}
    m=identity(root,JOINT)
    pre=rows[DRIVER]["update"]["mounted"]
    if pre["updated"]!=tag(read(root/zdrive.FINAL)) or pre["observed"]!=tag(read(root/zdrive.RESULT)):
        raise ValueError("unregistered prior driver evidence")
    result=study(root)
    info=dict(role="module",parent=KERNEL,parents=parents,image=m["image"],index=m["index_hash"],
              config=m["config"],changed=m["changed"],tests=units(root,JOINT),
              spec=tag(read(root/"config/actions.json")[JOINT]),composition=tag(read(root/RECEIPT)),joint=result)
    step=append(root,JOINT,info)
    print("Ledger",step["number"],JOINT,step["hash"],flush=True)
    return info


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runtime",type=Path)
    ap.add_argument("--calibrate-only",action="store_true")
    ap.add_argument("-j",type=int,choices=range(1,5),default=2)
    a=ap.parse_args()
    print(study(ROOT,a.runtime,a.j,a.calibrate_only))
