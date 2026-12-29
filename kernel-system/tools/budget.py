#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Retrospective cost curves, separate from the physically executed active probes."""
import argparse
import csv
import json
from pathlib import Path
import random
import numpy as np
from surface import ROOT,Surface,read,tag,save,rfloat
from learn import ledger

ORDERS=64
SEED=612123


def rank(k,cost,noise,eligible):
    """Continue the original variance per cost order beyond the actual stopping rule."""
    c=k.copy()
    remain=set(map(int,eligible))
    order=[]
    while remain:
        score=np.sum(c**2,axis=0)/(c.diagonal()+2*noise**2)/cost
        j=max(sorted(remain),key=lambda i:score[i])
        remain.remove(j)
        order.append(j)
        c-=np.outer(c[:,j],c[j])/(c[j,j]+2*noise[j]**2)
    return order


def curve(order,k,noise,mean,observed,actual,cost,held):
    """Sequential rank-one conditioning on observed training labels only."""
    if (len(order)!=len(observed) or set(order)!=set(observed)
            or set(held)&set(order)):
        raise ValueError("incorrect replay split")
    c=k.copy()
    v=mean.copy()
    x=np.zeros((len(order)+1,3))
    x[0,1]=np.mean(abs(v[held]-actual))
    x[0,2]=np.max(abs(v[held]-actual))
    for i,j in enumerate(order):
        col=c[:,j].copy()
        w=col/(c[j,j]+noise[j])
        v+=w*(observed[j]-v[j])
        c-=np.outer(w,col)
        diff=abs(v[held]-actual)
        x[i+1,:]=[x[i,0]+cost[j],diff.mean(),diff.max()]
    return x


def replay(entry,s):
    name=entry["build"]
    root=s.root
    folder=root/"models"/name
    single=entry["update"]["role"]=="single"
    stats=read(root/"results"/name/"outcomes.json")
    if tag(stats)!=entry["update"]["outcomes"]:
        raise ValueError("different performance labels")
    train=list(map(int,s.train))
    y={i:stats["workloads"][s.ids[i]]["change_pp"] for i in train}
    target=np.array([stats["workloads"][s.ids[i]]["change_pp"] for i in s.test])
    components=[name] if single else s.actions[name]["members"]
    prior=np.zeros(len(s.ids))
    plan=[]
    if not single:
        model=read(folder/"forecast.json")
        if tag(model)!=entry["update"]["forecast"]:
            raise ValueError("wrong prior")
        prior=np.array([model["cases"][n]["predicted_pp"] for n in s.ids])
    else:
        plan=[r["case"] for r in read(folder/"plan.json")["selected"]]
    k=s.prior(components)
    cost=100*s.cost/s.cost.sum()
    noise=s.noise**2*(1/stats["repeats"]+1/len(s.baseline))+.01
    active=rank(k,cost,s.noise,train)
    cheapest=sorted(train,key=lambda i:cost[i])
    if [s.ids[i] for i in active[:len(plan)]]!=plan:
        raise ValueError("actual probe order mismatch")
    def run(order):
        return curve(order,k,noise,prior,y,target,cost,s.test)
    a=run(active)
    b=run(cheapest)
    gen=random.Random(SEED)
    random_order=np.stack([run(gen.sample(train,len(train))) for _ in range(ORDERS)])
    med=np.median(random_order,axis=0)
    if not (np.allclose(a[-1],b[-1]) and np.allclose(a[-1],med[-1])):
        raise ValueError("batch posterior should be order independent")
    # Check the recursive update against a direct solve on all 25 training labels.
    full=s.fit(components,train,[y[i] for i in train],stats["repeats"],prior)
    target_hat=np.array([full["cases"][s.ids[i]]["predicted_pp"] for i in s.test])
    if abs(np.mean(abs(target_hat-target))-a[-1,1])>1e-7:
        raise ValueError("sequential and batch model differ")
    rows=[]
    for i in range(len(train)+1):
        rows.append(dict(jobs=i,chosen=s.ids[active[i-1]] if i else "",cheap=s.ids[cheapest[i-1]] if i else "",
                        active_cost_pct=rfloat(a[i,0]),active_mae_pp=rfloat(a[i,1]),
                        active_largest_pp=rfloat(a[i,2]),cheap_cost_pct=rfloat(b[i,0]),
                        cheap_mae_pp=rfloat(b[i,1]),random_cost_pct=rfloat(med[i,0]),
                        random_mae_pp=rfloat(med[i,1])))
    return dict(build=name,ledger=entry["hash"],prior="zero" if single else "donor forecast",
                random_seed=SEED,random_orders=ORDERS,executed=plan,
                test=[s.ids[i] for i in s.test],labels=[s.ids[i] for i in train],rows=rows)


def evaluate(root=ROOT,check=False):
    s=Surface(root)
    table=[]
    for entry in ledger(root):
        if entry["update"]["role"] not in ["single","composite"]:
            continue
        key=entry["build"]
        analysis=replay(entry,s)
        out=root/"analysis/budgets"/(key+".json")
        if check:
            if read(out)!=analysis:
                raise ValueError("different budget replay "+key)
        else:
            save(out,analysis)
        table.extend(dict(build=key,**item) for item in analysis["rows"])
        r=analysis["rows"][4]
        print(key,"replay at 4 jobs, MAE",r["active_mae_pp"],"cheapest",r["cheap_mae_pp"],
              "random",r["random_mae_pp"],"cost",r["active_cost_pct"],flush=True)
    if table:
        import io
        f=io.StringIO(newline="")
        writer=csv.DictWriter(f,fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
        file=root/"results/replay-budget.csv"
        data=f.getvalue().encode()
        if check:
            if file.read_bytes()!=data:
                raise ValueError("budget table differs")
        else:
            file.write_bytes(data)
    return table


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--check",action="store_true")
    evaluate(check=p.parse_args().check)
