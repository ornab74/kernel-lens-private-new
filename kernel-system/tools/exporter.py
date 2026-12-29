#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prospective use of a released intervention on new Prometheus jobs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import re
import tempfile
import numpy as np
from surface import (Surface, ROOT, read, save, tag, digest, load_gz, trial,
                     compare_runtime, amount, rfloat)
from run import boot
from learn import signed_delta, ledger
from fields import fields

NAMES = ["netprobe","hostprobe","fullprobe"]
TITLES = ["Network counters","Five system collectors","All enabled collectors"]
PAIRS = 7
KEY = "exporter"
MODEL = ROOT/"models"/KEY
RESULTS = ROOT/"results"/KEY


def get(build, label, runtime=None, mode="measure"):
    dest = ROOT/"logs"/KEY/label
    if not (dest/"trial.json").exists() and runtime:
        boot(ROOT/"builds"/build/"bzImage",runtime,dest,mode,timeout=3600,suite=KEY)
    t=trial(ROOT,build,KEY+"/"+label,mode)
    if t.get("suite")!=KEY:
        raise ValueError("wrong workload")
    return t


def profile(runtime):
    t=get("base","profile",runtime,"profile")
    fields(ROOT/"builds/base",ROOT/"logs/exporter/profile",RESULTS)
    return t


def reference(runtime):
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(lambda n:get("base","r"+str(n),runtime),[1,2,3]))


def external_model(s, rates, seen, values, iterations):
    # Form a joint Hellinger affinity including names unique to the new app.
    old=np.sqrt(s.hits/s.hits.sum(1,keepdims=True))
    new=np.sqrt(seen/values[:,None])
    sim=new @ old.T
    # Residual mass of unmatched names only contributes to the query's diagonal.
    K=s.prior([rates])
    v=s.exposure(rates)
    center=s.train
    noise=s.noise[center]**2*(1/iterations+1/len(s.baseline))+.1**2
    cross_base=(.9+.1*sim[:,center])*100
    def weights(x):
        cross=(x @ v[center].T)*cross_base
        a = np.linalg.solve(K[np.ix_(center,center)]+np.diag(noise),cross.T).T
        std = np.sqrt(np.maximum(0,(x*x).sum(1)*100-(a*cross).sum(1)))
        return a,std
    return weights,sim


def forecast():
    s=Surface()
    stack=read(ROOT/"models/stack/forecast.json")
    tx=[get("base","r"+str(i)) for i in (1,2,3)]
    sample=get("base","profile",mode="profile")
    for t in [*tx,sample]:
        compare_runtime(tx[0],t)
    with tempfile.TemporaryDirectory() as tmp:
        fields(ROOT/"builds/base",ROOT/"logs/exporter/profile",Path(tmp))
        if digest(Path(tmp)/"fields.json.gz")!=digest(RESULTS/"fields.json.gz"):
            raise ValueError("external trace mismatch")
    baseline=np.median(np.array([amount(t,NAMES) for t in tx]),axis=0)
    rows=load_gz(RESULTS/"fields.json.gz")["counts"]
    hits=np.array([[rows[n].get(f,0) for f in s.names] for n in NAMES],dtype=float)
    total=np.array([sum(rows[n].values()) for n in NAMES],dtype=float)
    values={}
    members=stack["spec"]["members"]
    for part in members:
        groups=[]
        for names in s.actions[part]["features"]:
            idx=[s.names.index(x) for x in names]
            p=s.hits[:,idx].sum(1)/s.base
            groups.append((hits[:,idx].sum(1)/baseline)/p[s.train].max())
        values[part]=np.array(groups).T/np.sqrt(len(groups))
    out={n:dict(title=title,parts={},weights={},baseline=int(baseline[j]),flags=[],
               shared_call_fraction=rfloat(hits[j].sum()/total[j]))
         for j,(n,title) in enumerate(zip(NAMES,TITLES))}
    for key in members:
        m=read(ROOT/"models"/key/"training.json")
        if stack["models"][key]!=tag(m) or m["targets"]!=[s.ids[i] for i in s.train]:
            raise ValueError("different teacher")
        weights,sim=external_model(s,key,hits,total,len(m["measurement_hashes"]))
        q=values[key]
        if key in stack["interactions"]:
            bridge=stack["interactions"][key]
            q=np.maximum(0,q+values[bridge["upstream"]]@np.array(bridge["coefficients"]))
        A,unc=weights(q)
        labels=np.array(m["labels"])
        y=A @ labels
        for i,n in enumerate(NAMES):
            r=out[n]
            r["weights"][key]=[rfloat(v) for v in A[i]]
            r["parts"][key]=rfloat(y[i])
            r.setdefault("variance_proxy",{})[key]=rfloat(unc[i]**2)
            r["nearest"]=s.ids[s.train[sim[i,s.train].argmax()]]
            r["similarity"]=rfloat(sim[i,s.train].max())
            if q[i].max()*np.sqrt(q.shape[1])>1.25:
                r["flags"].append(key+" exposure exceeds training range")
    for r in out.values():
        r["predicted_pp"]=rfloat(sum(r["parts"].values()))
        if r["similarity"]<.6:
            r["flags"].append("weak overlap")
    return dict(names=NAMES,baseline=tx[0]["image"],candidate=read(ROOT/"builds/stack/build.json")["image"],
                cases=out,teachers=stack["models"],source=tag(stack),reference=[tag(t) for t in tx],
                trace=tag(sample),runtime=sample["runtime"],pairs=PAIRS,
                donors=[s.ids[i] for i in s.train])


def freeze():
    f=forecast()
    save(MODEL/"forecast.json",f)
    print("Sealed",tag(f),[(k,v["predicted_pp"],v["flags"]) for k,v in f["cases"].items()],flush=True)
    return f


def pair(i, runtime=None):
    order=["base","stack"] if i%2 else ["stack","base"]
    with ThreadPoolExecutor(2) as pool:
        pending={k:pool.submit(get,k,f"p{i:02d}-{k}",runtime) for k in order}
        a,b=[pending[k].result() for k in ("base","stack")]
    compare_runtime(a,b)
    compare_runtime(get("base","r1"),a)
    return a,b


def verify():
    saved=read(MODEL/"forecast.json")
    if saved!=forecast():
        raise ValueError("sealed forecasts changed")
    return saved


def measure(runtime):
    verify()
    for i in range(1,PAIRS+1):
        a,b=pair(i,runtime)
        print("pair",i,signed_delta(amount(a,NAMES),amount(b,NAMES)).round(3),flush=True)


def evaluate():
    pred=verify()
    originals,selected=zip(*(pair(i) for i in range(1,PAIRS+1)))
    def load(rows,keys):
        return np.vstack([sum(amount(t,NAMES,f) for f in keys) for t in rows])
    x,y=load(originals,["kernel"]),load(selected,["kernel"])
    both=signed_delta(load(originals,["kernel","user"]),load(selected,["kernel","user"]))
    raw=signed_delta(x,y)
    scores={}
    for j,name in enumerate(NAMES):
        p=pred["cases"][name]
        center=np.median(raw[:,j])
        scores[name]=dict(title=p["title"],predicted_pp=p["predicted_pp"],change_pp=rfloat(center),
                          mae_pp=rfloat(abs(p["predicted_pp"]-center)),flags=p["flags"],
                          min_pp=rfloat(raw[:,j].min()),max_pp=rfloat(raw[:,j].max()),
                          runs=[rfloat(v) for v in raw[:,j]],lower_count=int((raw[:,j]>0).sum()),
                          combined_pp=rfloat(np.median(both[:,j])),nearest=p["nearest"],
                          before=x[:,j].astype(int).tolist(),after=y[:,j].astype(int).tolist(),
                          requests=int(originals[0]["checks"][name]))
    out=dict(pairs=PAIRS,forecast=tag(pred),cases=scores,
             mae_pp=rfloat(np.mean([z["mae_pp"] for z in scores.values()])),
             zero_mae_pp=rfloat(np.mean([abs(z["change_pp"]) for z in scores.values()])),
             base=[tag(t) for t in originals],changes=[tag(t) for t in selected])
    save(RESULTS/"scores.json",out)
    # Only now are the new labels added to the lookup memory. Separately retain
    # the three-point correction fit, without giving it a prospective score.
    f=load_gz(RESULTS/"fields.json.gz")["counts"]
    union=sorted(set().union(*(f[n] for n in NAMES)))
    Z=np.sqrt(np.asarray([[f[n].get(sym,0) for sym in union] for n in NAMES],dtype=float))
    Z/=np.linalg.norm(Z,axis=1,keepdims=True)
    K=(Z@Z.T)**2
    y=np.array([scores[n]["change_pp"] for n in NAMES])
    m=np.array([scores[n]["predicted_pp"] for n in NAMES])
    scatter=np.maximum(.20,1.4826*np.median(abs(raw-y),axis=0))
    fit=np.linalg.solve(K+np.diag(scatter**2/PAIRS+.01),K.T).T
    posterior=m+fit@(y-m)
    save(MODEL/"released.json",dict(after_score=tag(out),names=NAMES,prior=m.tolist(),
                changes=y.tolist(),matrix=fit.tolist(),updated=posterior.tolist()))
    print("new application",scores,"MAE",out["mae_pp"],flush=True)
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("runtime",type=Path)
    p.add_argument("steps",nargs="+",choices=["profile","reference","freeze","measure","evaluate"])
    args=p.parse_args()
    for step in args.steps:
        if step=="profile":profile(args.runtime)
        if step=="reference":reference(args.runtime)
        if step=="freeze":freeze()
        if step=="measure":measure(args.runtime)
        if step=="evaluate":evaluate()
