#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Independent evaluations on jobs outside the 35 used for model development."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import numpy as np
from appuser import JOBS
from exporter import external_model, NAMES as SCRAPES
from fields import fields
from run import boot
from surface import ROOT, Surface, read, save, tag, trial, amount, compare_runtime, digest, load_gz, rfloat
from learn import identity, ledger, signed_delta

TITLES = ("Linux sample module builds", "Git repack and fsck", "fio · Linux AIO", "fio · io_uring",
          "NGINX · keep-alive", "NGINX · new connections", "hackbench · threads")
PAIRS = 7
MODELS = ROOT/"models/applications"
RESULTS = ROOT/"results/applications"
LOGS = ROOT/"logs/applications"


def get(key,label,runtime=None,mode="measure"):
    path=LOGS/label
    if runtime and not (path/"trial.json").exists():
        boot(ROOT/"builds"/key/"bzImage",runtime,path,mode,timeout=5100,suite="applications")
    t=trial(ROOT,key,"applications/"+label,mode)
    if t.get("suite")!="applications":
        raise ValueError("wrong guest")
    return t


def reference(runtime=None,workers=2):
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(lambda n:get("base","r"+str(n),runtime),[1,2,3]))


def profile(runtime=None):
    t=get("base","profile",runtime,"profile")
    with tempfile.TemporaryDirectory() as tmp:
        fields(ROOT/"builds/base",LOGS/"profile",Path(tmp))
        RESULTS.mkdir(exist_ok=True,parents=True)
        for p in Path(tmp).iterdir():
            target=RESULTS/p.name
            if not target.exists() and runtime:
                target.write_bytes(p.read_bytes())
            if digest(p)!=digest(target):
                raise ValueError("additional trace differs")
    return t


def pair(key,n,runtime=None):
    order=["base",key] if n%2 else [key,"base"]
    with ThreadPoolExecutor(2) as pool:
        futures={k:pool.submit(get,k,f"{key}/p{n:02d}-{k}",runtime) for k in order}
        a,b=futures["base"].result(),futures[key].result()
    compare_runtime(a,b)
    compare_runtime(get("base","r1"),a)
    return a,b


def exposure(s,parts,rows,counts):
    """Evaluate the fixed training feature groups on original and external jobs."""
    paths=load_gz(ROOT/"results/base/fields.json.gz")["loc"]
    x={}
    for part in parts:
        values=[]
        for group in s.actions[part]["features"]:
            if group==["@all"]:
                values.append(np.ones(len(rows)))
                continue
            names=group
            if group[0].startswith("@path:"):
                names=[n for n in s.names if paths.get(n,[""])[0].startswith(group[0][6:])]
            hits=np.array([sum(d.get(f,0) for f in names) for d in rows])/counts
            values.append(hits/hits[s.train].max())
        x[part]=np.column_stack(values)/np.sqrt(len(values))
        if not np.allclose(x[part][:len(s.ids)],s.exposure(part),rtol=1e-12,atol=1e-12):
            raise ValueError("different training features")
    return x


def solve(K,noise,p,y,n):
    # Query only with the n labels already available at this stage.
    T=K[:n,:n]+np.diag(noise[:n])
    A=np.linalg.solve(T,K[:n,:]).T
    fit=p+A@(y[:n]-p[:n])
    unc=np.maximum(0,K.diagonal()-(A*K[:,:n]).sum(1))
    return fit,A,unc


def forecast(key,updates=None):
    s=Surface()
    e=next(row for row in ledger(ROOT) if row["build"]==key)
    m=identity(ROOT,key)
    teacher=read(ROOT/"models"/key/"released.json")
    if e["update"]["model"]!=tag(teacher) or m.get("arch","x86_64")!="x86_64":
        raise ValueError("use a registered x86-64 model")
    measured=read(ROOT/"results"/key/"outcomes.json")
    compound=e["update"]["role"]=="composite"
    plan=read(ROOT/"models"/key/"forecast.json") if compound else None
    parts=plan["spec"]["members"] if compound else [key]
    common=len(s.ids)
    labels=list(teacher["labels"])
    names=list(s.ids)
    rows=[s.fields[n] for n in s.ids]
    prices=s.base.tolist()
    variances=(s.noise**2*(1/measured["repeats"]+1/len(s.baseline))+.01).tolist()
    scrape_digest=None
    if key=="stack":
        # These three jobs were independently evaluated before starting this panel.
        archive=read(ROOT/"models/exporter/released.json")
        scores=read(ROOT/"results/exporter/scores.json")
        baseline=read(ROOT/"models/exporter/forecast.json")
        seen=load_gz(ROOT/"results/exporter/fields.json.gz")["counts"]
        if archive["after_score"]!=tag(scores) or scores["forecast"]!=tag(baseline):
            raise ValueError("different scrape model")
        scrape_digest=tag(archive)
        for name in SCRAPES:
            names.append(name)
            rows.append(seen[name])
            prices.append(baseline["cases"][name]["baseline"])
            z=scores["cases"][name]
            labels.append(z["change_pp"])
            scatter=max(.2,1.4826*np.median(abs(np.array(z["runs"])-z["change_pp"])))
            variances.append(scatter**2/scores["pairs"]+.01)
    train=len(labels)
    b=reference()
    trace=profile()
    for t in [*b,trace]:
        compare_runtime(b[0],t)
    seen=load_gz(RESULTS/"fields.json.gz")["counts"]
    cost=np.median(np.vstack([amount(t,JOBS) for t in b]),axis=0)
    rows.extend(seen[j] for j in JOBS)
    prices.extend(cost.tolist())
    names.extend(JOBS)
    X=exposure(s,parts,rows,np.asarray(prices))
    V=np.column_stack([X[part] for part in parts])
    words=sorted(set().union(*(r.keys() for r in rows)))
    H=np.asarray([[row.get(f,0) for f in words] for row in rows],dtype=float)
    W=np.sqrt(H/H.sum(1,keepdims=True))
    sim=W@W.T
    K=(V@V.T)*(.90+.10*sim)*100.
    if not np.allclose(K[:common,:common],s.prior(parts),atol=1e-10,rtol=1e-11):
        raise ValueError("inconsistent covariance")
    # Keep the already published mean function. It is zero for a single action.
    p=np.zeros(len(names))
    if compound:
        p[:common]=teacher["prior"]
        hits=np.array([[row.get(n,0) for n in s.names] for row in rows[common:]],dtype=float)
        total=np.array([sum(row.values()) for row in rows[common:]],dtype=float)
        for part in parts:
            reg=read(ROOT/"models"/part/"training.json")
            if plan["models"][part]!=tag(reg):
                raise ValueError("unregistered combination member")
            x=X[part][common:]
            bridge=plan["interactions"].get(part)
            if bridge:
                x=np.maximum(0,x+X[bridge["upstream"]][common:]@np.asarray(bridge["coefficients"]))
            weights,_=external_model(s,part,hits,total,len(reg["measurement_hashes"]))
            p[common:]+=weights(x)[0]@np.asarray(reg["labels"])
    first,A0,_=solve(K,variances,p,np.asarray(labels),common)
    if not np.allclose(A0[:common],teacher["A"],atol=5e-9,rtol=1e-9):
        raise ValueError("stack weights do not reproduce")
    if updates:
        for name in JOBS:
            row=updates["cases"][name]
            labels.append(row["change_pp"])
            scatter=max(.2,1.4826*np.median(abs(np.array(row["runs"])-row["change_pp"])))
            variances.append(scatter**2/PAIRS+.01)
    n=len(labels)
    z,A,u=solve(K,variances,p,np.asarray(labels),n)
    out={}
    for i in range(train,len(names)):
        donors=sorted([[names[j],rfloat(A[i,j])] for j in range(n) if abs(A[i,j])>.0001],
                      key=lambda r:-abs(r[1]))
        support=sim[i,:train]
        flags=[]
        if K[i,i]<1e-12:
            flags.append("no exposure")
        elif u[i]>.5*K[i,i]:
            flags.append("weak conditional evidence")
        if support.max()<.6:
            flags.append("low trace overlap")
        if any(X[part][i].max()*np.sqrt(X[part].shape[1])>1.25 for part in parts):
            flags.append("exposure above training range")
        out[names[i]]=dict(title=TITLES[i-train],predicted_pp=rfloat(z[i]),
                 main_only_pp=rfloat(first[i]),prior_pp=rfloat(p[i]),flags=flags,
                 donors=donors[:5],nearest=names[support.argmax()],similarity=rfloat(support.max()),
                 spread_proxy_pp=rfloat(np.sqrt(u[i])),base=int(cost[i-train]))
    doc=dict(build=key,ledger=e["hash"],image=m["image"],teacher=tag(teacher),
             exporter=scrape_digest,train=names[:n],pairs=PAIRS,cases=out,order=names,
             calibration=[tag(t) for t in b],profile=tag(trace),reference=b[0]["image"],
             A=np.round(A,12).tolist(),labels=labels,prior=p.tolist(),noise=variances)
    if updates:
        doc["evaluation"]=tag(updates)
    return doc


def freeze(key):
    doc=forecast(key)
    save(MODELS/key/"forecast.json",doc)
    print("Frozen",key,tag(doc),{n:v["predicted_pp"] for n,v in doc["cases"].items()},flush=True)


def verify(key):
    f=read(MODELS/key/"forecast.json")
    if f!=forecast(key):
        raise ValueError("changed forecast")
    return f


def measure(key,runtime):
    verify(key)
    for i in range(1,PAIRS+1):
        before,after=pair(key,i,runtime)
        print("Application pair",i,signed_delta(amount(before,JOBS),amount(after,JOBS)).round(2),flush=True)


def evaluate(key):
    f=verify(key)
    originals,selected=zip(*(pair(key,i) for i in range(1,PAIRS+1)))
    def counts(trials,fields):
        return np.vstack([sum(amount(t,JOBS,k) for k in fields) for t in trials])
    x,y=counts(originals,["kernel"]),counts(selected,["kernel"])
    raw=signed_delta(x,y)
    all_x,all_y=counts(originals,["kernel","user"]),counts(selected,["kernel","user"])
    cost=signed_delta(all_x,all_y)
    scores={}
    for i,name in enumerate(JOBS):
        p=f["cases"][name]
        change=rfloat(np.median(raw[:,i]))
        scores[name]=dict(title=p["title"],predicted_pp=p["predicted_pp"],main_only_pp=p["main_only_pp"],
                           mae_pp=rfloat(abs(p["predicted_pp"]-change)),change_pp=change,
                           combined_pp=rfloat(np.median(cost[:,i])),flags=p["flags"],
                           nearest=p["nearest"],min_pp=rfloat(raw[:,i].min()),max_pp=rfloat(raw[:,i].max()),
                           lower_count=int((raw[:,i]>0).sum()),runs=[rfloat(v) for v in raw[:,i]],
                           before=x[:,i].astype(int).tolist(),after=y[:,i].astype(int).tolist(),
                           check=originals[0]["checks"][name])
    def aggregate(a,b):
        c=signed_delta(a.sum(1),b.sum(1))
        return dict(change_pp=rfloat(np.median(c)),min_pp=rfloat(c.min()),max_pp=rfloat(c.max()),
                    lower_count=int((c>0).sum()),runs=[rfloat(v) for v in c])
    out=dict(pairs=PAIRS,forecast=tag(f),cases=scores,all=aggregate(x,y),combined=aggregate(all_x,all_y),
             mae_pp=rfloat(np.mean([s["mae_pp"] for s in scores.values()])),
             main_only_mae_pp=rfloat(np.mean([abs(s["main_only_pp"]-s["change_pp"]) for s in scores.values()])),
             zero_mae_pp=rfloat(np.mean([abs(s["change_pp"]) for s in scores.values()])),
             review=[n for n,c in scores.items() if c["change_pp"]<-2],
             base=[tag(t) for t in originals],changes=[tag(t) for t in selected])
    save(RESULTS/key/"scores.json",out)
    updated=forecast(key,out)
    save(MODELS/key/"released.json",updated)
    print("External panel",key,"MAE",out["mae_pp"],"median kernel delta",out["all"]["change_pp"],
          "review",out["review"],flush=True)
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("runtime",type=Path)
    p.add_argument("steps",nargs="+",choices=["profile","reference","freeze","measure","evaluate"])
    p.add_argument("--key",default="stack")
    args=p.parse_args()
    for stage in args.steps:
        if stage in ("profile","reference"):
            globals()[stage](args.runtime)
        elif stage=="measure":
            measure(args.key,args.runtime)
        else:
            globals()[stage](args.key)
