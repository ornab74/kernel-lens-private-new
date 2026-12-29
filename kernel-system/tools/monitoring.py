#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Score the next three service jobs after learning from the seven extra apps."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import applications as apps
import exporter
from exporter import NAMES, PAIRS, TITLES
from learn import signed_delta, identity, ledger
from surface import ROOT, Surface, read, save, tag, load_gz, amount, compare_runtime, rfloat

RESULTS = ROOT/"results/exporter"
MODELS = ROOT/"models/exporter"


def freeze_inputs(key):
    if key=="stack":
        raise ValueError("the initial stack learned these jobs before the seven applications")
    released=read(apps.MODELS/key/"released.json")
    score=read(apps.RESULTS/key/"scores.json")
    if released["evaluation"]!=tag(score) or released["exporter"] is not None:
        raise ValueError("expected a separate panel and no prior scrape labels")
    if released!=apps.forecast(key,score):
        raise ValueError("application update does not reproduce")
    original=read(MODELS/"forecast.json")
    if original!=exporter.forecast():
        raise ValueError("baseline scrape features changed")
    tx=exporter.reference(None)
    trace=exporter.get("base","profile",mode="profile")
    for t in [*tx,trace]:
        compare_runtime(tx[0],t)
    return released,tx,trace


def forecast(key, update=None):
    prev,references,trace=freeze_inputs(key)
    s=Surface()
    m=identity(ROOT,key)
    entry=next(r for r in ledger(ROOT) if r["build"]==key)
    if m["image"]!=prev["image"] or prev["ledger"]!=entry["hash"]:
        raise ValueError("build mismatch")
    combined=entry["update"]["role"]=="composite"
    plan=read(ROOT/"models"/key/"forecast.json") if combined else None
    parts=plan["spec"]["members"] if combined else [key]
    source=load_gz(apps.RESULTS/"fields.json.gz")["counts"]
    seen=load_gz(RESULTS/"fields.json.gz")["counts"]
    rows=[s.fields[n] for n in s.ids]+[source[n] for n in apps.JOBS]+[seen[n] for n in NAMES]
    names=list(s.ids)+list(apps.JOBS)+NAMES
    known=len(prev["train"])
    if prev["order"]!=prev["train"] or names[:known]!=prev["train"] or len(names)-known!=3:
        raise ValueError("unexpected prior observations")
    costs=np.asarray([prev["cases"][name]["base"] for name in apps.JOBS])
    fresh=np.median(np.vstack([amount(t,NAMES) for t in references]),axis=0)
    prices=np.r_[s.base,costs,fresh]
    X=apps.exposure(s,parts,rows,prices)
    V=np.column_stack([X[n] for n in parts])
    words=sorted(set().union(*(r.keys() for r in rows)))
    H=np.asarray([[r.get(f,0) for f in words] for r in rows],float)
    W=np.sqrt(H/H.sum(1,keepdims=True))
    sim=W@W.T
    K=(V@V.T)*(.9+.1*sim)*100.
    support=sim[known:,:known]
    p=np.r_[prev["prior"],np.zeros(len(NAMES))]
    if combined:
        hits=np.asarray([[seen[n].get(f,0) for f in s.names] for n in NAMES],float)
        total=np.asarray([sum(seen[n].values()) for n in NAMES],float)
        for part in parts:
            fit=read(ROOT/"models"/part/"training.json")
            if plan["models"][part]!=tag(fit):
                raise ValueError("changed donor")
            x=X[part][known:]
            bridge=plan["interactions"].get(part)
            if bridge:
                x=np.maximum(0,x+X[bridge["upstream"]][known:]@np.asarray(bridge["coefficients"]))
            weights,_=exporter.external_model(s,part,hits,total,len(fit["measurement_hashes"]))
            p[known:]+=weights(x)[0]@np.asarray(fit["labels"])
    y=list(prev["labels"])
    noise=list(prev["noise"])
    before,_,_=apps.solve(K,noise,p,np.asarray(y),len(s.ids))
    _,prior_weights,_=apps.solve(K,noise,p,np.asarray(y),known)
    if not np.allclose(prior_weights[:known],prev["A"],atol=5e-9,rtol=1e-9):
        raise ValueError("the 42-label fit changed")
    if update:
        for name in NAMES:
            row=update["cases"][name]
            y.append(row["change_pp"])
            scatter=max(.2,1.4826*np.median(abs(np.asarray(row["runs"])-row["change_pp"])))
            noise.append(scatter**2/PAIRS+.01)
    z,A,u=apps.solve(K,noise,p,np.asarray(y),len(y))
    cases={}
    for j,name in enumerate(NAMES):
        i=known+j
        flags=[]
        if K[i,i]<1e-12:
            flags.append("no exposure")
        elif u[i]>.5*K[i,i]:
            flags.append("weak conditional evidence")
        if support[j].max()<.6:
            flags.append("low trace overlap")
        if any(X[n][i].max()*np.sqrt(X[n].shape[1])>1.25 for n in parts):
            flags.append("exposure above training range")
        cases[name]=dict(title=TITLES[j],predicted_pp=rfloat(z[i]),main_only_pp=rfloat(before[i]),
                         flags=flags,baseline=int(fresh[j]),nearest=names[int(support[j].argmax())],
                         overlap=rfloat(support[j].max()),spread_proxy_pp=rfloat(np.sqrt(u[i])))
    doc=dict(build=key,candidate=m["image"],reference=trace["image"],pairs=PAIRS,teacher=tag(prev),
             order=names,train=names[:len(y)],labels=y,noise=noise,prior=p.tolist(),
             A=np.round(A,12).tolist(),cases=cases,profile=tag(trace),baselines=[tag(t) for t in references])
    if update:
        doc["evaluation"]=tag(update)
    return doc


def freeze(key):
    doc=forecast(key)
    save(MODELS/key/"forecast.json",doc)
    print("Sealed",key,len(doc["train"]),tag(doc),{n:v["predicted_pp"] for n,v in doc["cases"].items()},flush=True)


def verify(key):
    document=read(MODELS/key/"forecast.json")
    if document!=forecast(key):
        raise ValueError("saved service predictions changed")
    return document


def pair(key,i,runtime=None):
    order=["base",key] if i%2 else [key,"base"]
    with ThreadPoolExecutor(2) as pool:
        pending={n:pool.submit(exporter.get,n,f"{key}/p{i:02d}-{n}",runtime) for n in order}
        a,b=[pending[n].result() for n in ("base",key)]
    compare_runtime(a,b)
    compare_runtime(exporter.get("base","r1"),a)
    if a["checks"]!=b["checks"]:
        raise ValueError("different scrape outputs")
    return a,b


def measure(key,runtime):
    verify(key)
    for i in range(1,PAIRS+1):
        a,b=pair(key,i,runtime)
        print("Scrape pair",i,signed_delta(amount(a,NAMES),amount(b,NAMES)).round(3),flush=True)


def evaluate(key):
    doc=verify(key)
    base,after=zip(*(pair(key,i) for i in range(1,PAIRS+1)))
    def counts(rows,parts):
        return np.vstack([sum(amount(t,NAMES,f) for f in parts) for t in rows])
    x,y=counts(base,["kernel"]),counts(after,["kernel"])
    all_x,all_y=counts(base,["kernel","user"]),counts(after,["kernel","user"])
    raw=signed_delta(x,y)
    combined=signed_delta(all_x,all_y)
    cases={}
    for i,name in enumerate(NAMES):
        f=doc["cases"][name]
        med=rfloat(np.median(raw[:,i]))
        cases[name]=dict(**f,change_pp=med,combined_pp=rfloat(np.median(combined[:,i])),
                        min_pp=rfloat(raw[:,i].min()),max_pp=rfloat(raw[:,i].max()),
                        lower_count=int((raw[:,i]>0).sum()),runs=[rfloat(z) for z in raw[:,i]],
                        before=x[:,i].astype(int).tolist(),after=y[:,i].astype(int).tolist(),
                        requests=int(base[0]["checks"][name]),mae_pp=rfloat(abs(med-f["predicted_pp"])))
    def error(field):
        return rfloat(np.mean([abs(r["change_pp"]-r.get(field,0)) for r in cases.values()]))
    report=dict(build=key,cases=cases,forecast=tag(doc),pairs=PAIRS,mae_pp=error("predicted_pp"),
                main_only_mae_pp=error("main_only_pp"),zero_mae_pp=error(None),trained=len(doc["train"]),
                base=[tag(t) for t in base],changes=[tag(t) for t in after])
    save(RESULTS/key/"scores.json",report)
    updated=forecast(key,report)
    save(MODELS/key/"released.json",updated)
    print("Scrapes",key,"errors at 35 and 42 labels",report["main_only_mae_pp"],report["mae_pp"],flush=True)
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("key")
    p.add_argument("runtime",type=Path)
    p.add_argument("steps",nargs="+",choices=["freeze","measure","evaluate"])
    opt=p.parse_args()
    for name in opt.steps:
        if name=="measure":
            measure(opt.key,opt.runtime)
        else:
            globals()[name](opt.key)
