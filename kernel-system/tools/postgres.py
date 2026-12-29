#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""A prospective, matched five-build PostgreSQL test with a shared baseline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile

import numpy as np

import applications as apps
import exporter
from fields import fields
from learn import signed_delta
import monitoring
from pguser import JOBS, TITLES
from run import boot
from surface import ROOT, Surface, amount, compare_runtime, digest, load_gz, read, rfloat, save, tag, trial

SUITE="postgres"
RESULTS=ROOT/"results"/SUITE
MODELS=ROOT/"models"/SUITE
LOGS=ROOT/"logs"/SUITE
POLICY=read(ROOT/"config/postgres-policy.json")
KEYS=POLICY["builds"]
N=POLICY["groups"]


def order(i):
    if not 1<=i<=N:
        raise ValueError("invalid comparison group")
    j=(i-1)%len(KEYS)
    return KEYS[j:]+KEYS[:j]


def contract(t,serial):
    if t.get("suite")!=SUITE or list(t["cases"])!=["noop",*JOBS]:
        raise ValueError("unexpected database panel")
    if POLICY["jobs"]!={n:t["checks"].get(n) for n in JOBS}:
        raise ValueError("database result differs from the protocol")
    lines=serial.splitlines()
    expected=[POLICY["version_line"],POLICY["ready_line"],"BEGIN pgread",
              "CHECK pgbackup "+POLICY["jobs"]["pgbackup"],POLICY["stopped_line"],"LENS COMPLETE"]
    if any(lines.count(s)!=1 for s in expected) or [s for s in lines if s in expected]!=expected:
        raise ValueError("unverified PostgreSQL version, session or shutdown")


def get(key,label,runtime=None,mode="measure"):
    path=LOGS/label
    if runtime and not (path/"trial.json").exists():
        boot(ROOT/"builds"/key/"bzImage",runtime,path,mode,timeout=7200,suite=SUITE)
    t=trial(ROOT,key,SUITE+"/"+label,mode)
    contract(t,(path/"serial.txt").read_text(errors="replace"))
    return t


def reference(runtime=None):
    count=POLICY["reference_runs"]
    with ThreadPoolExecutor(2) as pool:
        tasks=[pool.submit(get,"base","profile",runtime,"profile")]
        tasks.extend(pool.submit(get,"base","r"+str(i+1),runtime) for i in range(count))
        trace,*refs=[f.result() for f in tasks]
    for t in [trace,*refs]:
        compare_runtime(refs[0],t)
    if runtime and not (RESULTS/"fields.json.gz").is_file():
        fields(ROOT/"builds/base",LOGS/"profile",RESULTS)
    with tempfile.TemporaryDirectory() as tmp:
        fields(ROOT/"builds/base",LOGS/"profile",Path(tmp))
        for name,load in (("coverage.json",read),("fields.json.gz",load_gz)):
            if load(Path(tmp)/name)!=load(RESULTS/name):
                raise ValueError("PostgreSQL trace could not be reproduced")
    manifest=ROOT/"config/postgres-manifest.json"
    files=read(manifest)
    if (digest(manifest)!=trace["runtime"]["manifest.json"] or
        files["bench/pg.py"][-1]!=digest(ROOT/"guest/pg.py")):
        raise ValueError("database guest inputs changed")
    return refs,trace


def previous(key):
    if key not in KEYS[1:]:
        raise ValueError("unexpected build")
    apps_model=read(apps.MODELS/key/"released.json")
    if key=="stack":
        old=apps_model
        if old!=apps.forecast(key,read(apps.RESULTS/key/"scores.json")):
            raise ValueError("application fit changed")
        scrape=read(exporter.MODEL/"forecast.json")
    else:
        old=read(monitoring.MODELS/key/"released.json")
        if old!=monitoring.forecast(key,read(monitoring.RESULTS/key/"scores.json")):
            raise ValueError("service fit changed")
        scrape=old
    if old["order"]!=old["train"] or len(old["train"])!=45:
        raise ValueError("expected 45 released observations")
    return old,apps_model,scrape


def features(s,prev,app_model,scrape_model,refs):
    app=load_gz(apps.RESULTS/"fields.json.gz")["counts"]
    scr=load_gz(exporter.RESULTS/"fields.json.gz")["counts"]
    new=load_gz(RESULTS/"fields.json.gz")["counts"]
    fresh=np.median(np.vstack([amount(t,JOBS) for t in refs]),axis=0)
    lines={n:s.fields[n] for n in s.ids}
    costs=dict(zip(s.ids,s.base))
    for dataset,ids,values in ((app,apps.JOBS,[app_model["cases"][n]["base"] for n in apps.JOBS]),
                               (scr,exporter.NAMES,[scrape_model["cases"][n]["baseline"] for n in exporter.NAMES]),
                               (new,JOBS,fresh)):
        if set(lines).intersection(ids):
            raise ValueError("duplicate observation")
        lines.update({n:dataset[n] for n in ids})
        costs.update(zip(ids,values))
    names=prev["order"]+list(JOBS)
    if names[:len(s.ids)]!=list(s.ids) or sorted(lines)!=sorted(names):
        raise ValueError("inconsistent job ordering")
    return names,[lines[n] for n in names],np.asarray([costs[n] for n in names])


def composite_prior(s,plan,X,rows,known):
    p=np.zeros(len(rows)-known)
    if plan is None:
        return p
    hits=np.asarray([[row.get(f,0) for f in s.names] for row in rows[known:]],float)
    total=np.asarray([sum(row.values()) for row in rows[known:]],float)
    for part in plan["spec"]["members"]:
        fit=read(ROOT/"models"/part/"training.json")
        if plan["models"][part]!=tag(fit):
            raise ValueError("changed combination member")
        x=X[part][known:]
        bridge=plan["interactions"].get(part)
        if bridge:
            x=np.maximum(0,x+X[bridge["upstream"]][known:]@np.asarray(bridge["coefficients"]))
        weights,_=exporter.external_model(s,part,hits,total,len(fit["measurement_hashes"]))
        p+=weights(x)[0]@np.asarray(fit["labels"])
    return p


def forecast(key,refs,trace,update=None):
    prev,app_model,scrape=previous(key)
    s=Surface()
    names,rows,prices=features(s,prev,app_model,scrape,refs)
    known=len(prev["train"])
    if [len(s.ids),known]!=POLICY["training"]:
        raise ValueError("different observation counts")
    plan=None if key=="locality" else read(ROOT/"models"/key/"forecast.json")
    parts=plan["spec"]["members"] if plan else [key]
    X=apps.exposure(s,parts,rows,prices)
    V=np.column_stack([X[n] for n in parts])
    words=sorted(set().union(*(r.keys() for r in rows)))
    H=np.asarray([[r.get(f,0) for f in words] for r in rows],float)
    W=np.sqrt(H/H.sum(1,keepdims=True))
    sim=W@W.T
    K=(V@V.T)*(.9+.1*sim)*100.
    p=np.r_[prev["prior"],composite_prior(s,plan,X,rows,known)]
    y=list(prev["labels"])
    noise=list(prev["noise"])
    before,_,_=apps.solve(K,noise,p,np.asarray(y),len(s.ids))
    _,weights,_=apps.solve(K,noise,p,np.asarray(y),known)
    if not np.allclose(weights[:known],prev["A"],atol=5e-9,rtol=1e-9):
        raise ValueError("the previous 45-label fit changed")
    if update:
        if update["build"]!=key or update["pairs"]!=N:
            raise ValueError("different database experiment")
        for name in JOBS:
            row=update["cases"][name]
            y.append(row["change_pp"])
            scatter=max(.2,1.4826*np.median(abs(np.asarray(row["runs"])-row["change_pp"])))
            noise.append(scatter**2/N+.01)
    z,A,u=apps.solve(K,noise,p,np.asarray(y),len(y))
    cases={}
    for j,name in enumerate(JOBS):
        i=known+j
        flags=[]
        if K[i,i]<1e-12:
            flags.append("no exposure")
        elif u[i]>.5*K[i,i]:
            flags.append("weak conditional evidence")
        support=sim[i,:known]
        if support.max()<.6:
            flags.append("low trace overlap")
        if any(X[n][i].max()*np.sqrt(X[n].shape[1])>1.25 for n in parts):
            flags.append("exposure above training range")
        donors=sorted([[names[k],rfloat(a)] for k,a in enumerate(A[i]) if abs(a)>.0001],
                      key=lambda d:-abs(d[1]))
        cases[name]=dict(title=TITLES[j],predicted_pp=rfloat(z[i]),main_only_pp=rfloat(before[i]),
                         flags=flags,baseline=int(prices[i]),nearest=names[int(support.argmax())],
                         donors=donors[:5],overlap=rfloat(support.max()),spread_proxy_pp=rfloat(np.sqrt(u[i])))
    doc=dict(build=key,candidate=app_model["image"],reference=trace["image"],pairs=N,teacher=tag(prev),
             ledger=app_model["ledger"],order=names,train=names[:len(y)],labels=y,noise=noise,prior=p.tolist(),
             A=np.round(A,12).tolist(),cases=cases,profile=tag(trace),baselines=[tag(t) for t in refs],
             protocol=tag(POLICY),measurements=tag(load_gz(RESULTS/"fields.json.gz")))
    if update:
        doc["evaluation"]=tag(update)
    return doc

def seal(write=False):
    path=MODELS/"lock.json"
    if write and not path.exists() and any(LOGS.glob("g*")):
        raise ValueError("freeze before the first evaluation boot")
    refs,trace=reference()
    docs={k:forecast(k,refs,trace) for k in KEYS[1:]}
    early=MODELS/"early.json"
    if early.is_file():
        initial=read(early)
        if sorted(initial)!=sorted(KEYS[1:3]) or any(tag(docs[k])!=initial[k] for k in initial):
            raise ValueError("the two previews published during compilation changed")
    manifest=dict(protocol=tag(POLICY),forecasts={k:tag(v) for k,v in docs.items()},
                  orders=[order(i+1) for i in range(N)],inputs={p:digest(ROOT/p) for p in (
                      "config/debian-postgres.json","config/postgres-manifest.json",
                      "config/postgres-runtime.json","guest/pg.py","tools/pguser.py","tools/postgres.py")})
    for k,d in docs.items():
        f=MODELS/k/"forecast.json"
        if write:
            save(f,d)
        if read(f)!=d:
            raise ValueError("different premeasurement predictions for "+k)
    if write:
        save(path,manifest)
        print("PostgreSQL forecasts sealed",tag(manifest),flush=True)
    if read(path)!=manifest:
        raise ValueError("database protocol or predictions changed")
    return docs,refs,trace,tag(manifest)


def group(i,refs,docs,runtime=None):
    with ThreadPoolExecutor(2) as pool:
        pending={k:pool.submit(get,k,f"g{i:02d}-{k}",runtime) for k in order(i)}
        tasks={n:p.result() for n,p in pending.items()}
    for key,t in tasks.items():
        compare_runtime(refs[0],t)
        expected=refs[0]["image"] if key=="base" else docs[key]["candidate"]
        if t["image"]!=expected:
            raise ValueError("different kernel image in group")
    return tasks


def measure(runtime):
    docs,refs,trace,lock=seal()
    for i in range(1,N+1):
        rows=group(i,refs,docs,runtime)
        print("Completed PostgreSQL group",i,order(i),[tag(v)[:8] for v in rows.values()],flush=True)


def counts(rows,key,parts=("kernel",)):
    return np.vstack([sum(amount(t[key],JOBS,p) for p in parts) for t in rows])


def aggregate(x,y):
    if x.shape!=y.shape or x.shape!=(N,len(JOBS)) or (x<=0).any() or (y<=0).any():
        raise ValueError("incomplete group counts")
    a,b=x.sum(1),y.sum(1)
    delta=signed_delta(a,b)
    return dict(change_pp=rfloat(np.median(delta)),lower_count=int((delta>0).sum()),
                min_pp=rfloat(delta.min()),max_pp=rfloat(delta.max()),runs=[rfloat(v) for v in delta],
                before=a.astype(int).tolist(),after=b.astype(int).tolist())


def contrast(rows,reference,key):
    a,b=counts(rows,reference),counts(rows,key)
    ax,by=[counts(rows,k,("kernel","user")) for k in (reference,key)]
    return dict(reference=reference,build=key,all=aggregate(a,b),combined=aggregate(ax,by))


def score(rows,key,doc,lock):
    x,y=counts(rows,"base"),counts(rows,key)
    raw=signed_delta(x,y)
    combined=signed_delta(counts(rows,"base",("kernel","user")),counts(rows,key,("kernel","user")))
    cases={}
    for j,n in enumerate(JOBS):
        pred=doc["cases"][n]
        med=rfloat(np.median(raw[:,j]))
        cases[n]=dict(**pred,change_pp=med,combined_pp=rfloat(np.median(combined[:,j])),
                      min_pp=rfloat(raw[:,j].min()),max_pp=rfloat(raw[:,j].max()),
                      lower_count=int((raw[:,j]>0).sum()),runs=[rfloat(v) for v in raw[:,j]],
                      before=x[:,j].astype(int).tolist(),after=y[:,j].astype(int).tolist(),
                      check=POLICY["jobs"][n],mae_pp=rfloat(abs(med-pred["predicted_pp"])))
    def error(field):
        return rfloat(np.mean([abs(c["change_pp"]-c.get(field,0)) for c in cases.values()]))
    return dict(**contrast(rows,"base",key),cases=cases,forecast=tag(doc),lock=lock,
                pairs=N,trained=len(doc["train"]),mae_pp=error("predicted_pp"),
                main_only_mae_pp=error("main_only_pp"),zero_mae_pp=error(None),
                review=[n for n,c in cases.items() if c["change_pp"]<POLICY["review_pp"]],
                base=[tag(t["base"]) for t in rows],changes=[tag(t[key]) for t in rows])


def evaluate(check=False):
    docs,refs,trace,lock=seal()
    rows=[group(i+1,refs,docs) for i in range(N)]
    scores={k:score(rows,k,d,lock) for k,d in docs.items()}
    compare=[contrast(rows,a,b) for a,b in (("locality","tuned"),("stack","tuned"),("tuned","adapted"))]
    panel=dict(builds=KEYS,protocol=tag(POLICY),groups=N,lock=lock,comparisons=compare,
               scores={k:tag(v) for k,v in scores.items()})
    def publish(path,doc):
        if not check:
            save(path,doc)
        if read(path)!=doc:
            raise ValueError("database evidence differs at "+str(path))
    # No post-fit labels until every prediction has been scored.
    for k,report in scores.items():
        publish(RESULTS/k/"scores.json",report)
    for k,report in scores.items():
        updated=forecast(k,refs,trace,report)
        if updated["train"]!=updated["order"] or len(updated["labels"])!=49:
            raise ValueError("incomplete updated model")
        publish(MODELS/k/"released.json",updated)
        print(k,"PostgreSQL reductions",report["all"]["change_pp"],report["combined"]["change_pp"],
              "forecast errors at 35 and 45 labels",report["main_only_mae_pp"],report["mae_pp"],flush=True)
    publish(RESULTS/"panel.json",panel)
    return panel


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime",type=Path)
    parser.add_argument("steps",nargs="+",choices=["reference","freeze","measure","evaluate","check"])
    args=parser.parse_args()
    for stage in args.steps:
        if stage=="reference":
            refs,trace=reference(args.runtime)
            print("Checked reference boots",len(refs),tag(trace),flush=True)
        elif stage=="freeze":
            seal(True)
        elif stage=="measure":
            measure(args.runtime)
        else:
            evaluate(stage=="check")
