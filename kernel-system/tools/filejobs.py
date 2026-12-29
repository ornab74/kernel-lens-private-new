#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Rank already measured application workloads for a source file using training traces."""
from collections import defaultdict
import math
from statistics import median
from surface import ROOT, BASE, tag, read, save, load_gz, digest, trial, rfloat
from run import cases

LIMIT=4


def rank(calls,costs,limit=LIMIT):
    """Greedily maximize sum of per-function log-call maxima per event.

    This function only receives training observations. A helper present in
    several workloads contributes the best observed weight, never the sum.
    """
    selected=[]
    best={}
    total=sum(costs.values())
    if limit<1 or set(calls)!=set(costs) or any(v<=0 or not math.isfinite(v) for v in costs.values()):
        raise ValueError("invalid job costs")
    maximum={}
    weights={}
    for job,row in calls.items():
        if any(n<0 for n in row.values()):
            raise ValueError("invalid call counts")
        weights[job]={f:math.log1p(c) for f,c in row.items() if c}
        for f,v in weights[job].items():
            maximum[f]=max(maximum.get(f,0),v)
    denom=math.fsum(maximum.values())
    remaining=set(calls)
    for _ in range(limit):
        def gain(j):
            return math.fsum(max(0,w-best.get(f,0)) for f,w in weights[j].items())/costs[j]
        if not remaining:
            break
        current=min(remaining,key=lambda j:(-gain(j),costs[j],j))
        if gain(current)<=0:
            break
        remaining.remove(current)
        added=len(set(weights[current])-set(best))
        for f,w in weights[current].items():
            best[f]=max(best.get(f,0),w)
        selected.append(dict(id=current,new_names=added,cumulative=len(best),
                             cost_pct=rfloat(100*costs[current]/total),
                             exposure_pct=rfloat(100*math.fsum(best.values())/denom)))
    return selected,set(best),set(maximum)


def for_build(key,training,held,price,raw):
    groups=defaultdict(list)
    for name,(path,_) in raw["loc"].items():
        if path:
            groups[path].append(name)
    samples=raw["counts"]
    def adjusted(job,name):
        return max(0,samples[job].get(name,0)-samples["noop"].get(name,0))
    out={}
    for path,symbols in sorted(groups.items()):
        calls={n:{f:adjusted(n,f) for f in symbols} for n in training}
        selected,observed,eligible=rank(calls,price)
        # A comparison policy can inspect the same training traces. Choose the
        # cheapest positive jobs for this file, without exceeding the number
        # of choices or the proposed budget (each chosen job has a positive hit).
        cheap=sorted((n for n in training if any(calls[n].values())),key=lambda j:(price[j],j))[:len(selected)]
        cheap_seen={f for n in cheap for f,v in calls[n].items() if v}
        cost=sum(price[step["id"]] for step in selected)
        if sum(price[n] for n in cheap)>cost or len(cheap)!=len(selected):
            raise ValueError("unmatched cheap reference")
        # Only after choosing do we measure overlap with reserved workload names.
        test={f for f in symbols if any(adjusted(n,f)>0 for n in held)}
        out[path]=dict(steps=selected,observed=len(observed),eligible=len(eligible),held=len(test),
                       held_overlap=len(test&observed),held_only=len(test-eligible),
                       estimated_pct=rfloat(100*cost/sum(price.values())),
                       cheap=dict(jobs=cheap,observed=len(cheap_seen),held_overlap=len(test&cheap_seen),
                                  estimated_pct=rfloat(100*sum(price[n] for n in cheap)/sum(price.values()))))
    return out


def review(records,root=ROOT,check=False):
    pools={}
    rows=[]
    train=[r["id"] for r in cases() if r["split"]=="train"]
    test=[r["id"] for r in cases() if r["split"]=="holdout"]
    for item in records:
        k=item["build"]
        profile=root/"results"/k/"fields.json.gz"
        if not profile.is_file():
            continue
        from provenance import reference_build
        ref=reference_build(item["build"])
        if ref=="plainbase":
            ref="base"
        if ref not in pools:
            base=[trial(root,ref,ref+"/"+s) for s in BASE]
            pools[ref]=dict(traces=[tag(t) for t in base],costs={n:
                median(t["cases"][n]["kernel"]+t["cases"][n]["user"] for t in base) for n in train})
        inputs=pools[ref]
        data=for_build(k,train,test,inputs["costs"],load_gz(profile))
        result=dict(build=k,ledger=item["hash"],reference=ref,profile=digest(profile),
                    pricing=tag(inputs),limit=LIMIT,train=train,files=data)
        target=root/"analysis/file-jobs"/(k+".json")
        if check:
            if read(target)!=result:
                raise ValueError("different file-specific workload ranking")
        else:
            save(target,result)
        for p,row in data.items():
            steps=row["steps"]
            rows.append(dict(build=k,source=p,jobs=" ".join(s["id"] for s in steps),
                             estimated_train_pct=row["estimated_pct"],observed_names=row["observed"],
                             eligible_names=row["eligible"],exposure_pct=steps[-1]["exposure_pct"] if steps else 0,
                             held_names=row["held"],held_overlap=row["held_overlap"],held_only=row["held_only"],
                             cheapest_jobs=" ".join(row["cheap"]["jobs"]),
                             cheapest_observed=row["cheap"]["observed"],
                             cheapest_held_overlap=row["cheap"]["held_overlap"],
                             cheapest_train_pct=row["cheap"]["estimated_pct"]))
    return rows


if __name__=="__main__":
    from learn import ledger
    rows=review(ledger(ROOT))
    print("Source and job associations",len(rows),"with a selected panel",sum(bool(r["jobs"]) for r in rows))
