#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Forecast source-location errors on a new architecture without changing a line choice."""
import argparse
from bisect import bisect_right
from pathlib import Path

import first_lines as lines
from first_model import Model,POLICY
from provenance import ROOT,digest,load_gz
from surface import read,save,tag

BASE=Path("models/entry-confidence")
PLAN=BASE/"plan.json"
TARGET="rvbase"
DEV="armplus"
SEED=DEV
CODE="tools/entry_confidence.py"
SCALE=POLICY["scale"]
CUTS=(0,500000,750000,900000,950000,990000,999000,999600,999900,1000000)
LENGTHS=(0,3,5,7,8,11)
CUTOFF=999600
METHODS=("original","disjoint","empirical")
# Rows refer to the original immutable projection by integer ordinal.
COLUMNS=("projection_index",*METHODS)


def policy(root,entries):
    seed=next(e for e in entries if e["build"]==SEED)
    return dict(version=1,through=seed["hash"],code=digest(root/CODE),
                upstream=tag(read(root/lines.PLAN)),development=DEV,transfer=TARGET,
                unit="One proposed line for a new, uniquely identified function and module",
                question="Does this exact source path and line match the compiler entry?",
                unchanged="Preserve every path, line, abstention and offer. Rescore correctness only.",
                columns=list(COLUMNS),scale=SCALE,
                original="Hierarchical estimate from the first-appearance model",
                disjoint=dict(prior=[.25]*4,smoothing=POLICY["smoothing"],
                    rule="Subtract the next more specific group before updating the estimate at each level."),
                empirical=dict(minimum=list(CUTS),prior=[.5,.5],empty="original",
                    rule="Count prior out-of-build prediction outcomes per original score bin."),
                audit_minimum=CUTOFF,
                review="Original score at least 0.9996, sorted by new score ascending, original score ascending, module and symbol. Lock first and first 1% rounded up. No substitutions.",
                primary="Mean squared probability error (Brier score) on every eligible compiler-labelled proposal. Smaller is better.",
                secondary="Expected and observed misses on fixed original-score cohorts and along the review order",
                limit="Development includes a seen platform. One prospective build, correlated names and rare misses do not establish portability.")


def bin_for(score):
    if type(score)!=int or not 0<=score<=SCALE:
        raise ValueError("invalid confidence")
    return bisect_right(CUTS,score)-1


def exclusive(model,site,choice):
    """Back off over non-overlapping sets of *earlier* observations."""
    groups=site.groups()
    if choice not in site.positions() or tuple(map(len,groups))!=LENGTHS:
        raise ValueError("wrong line or prediction hierarchy")
    counts=[model.hist.get(g,(0,0,0,0)) for g in groups]+[(0,0,0,0)]
    p=[.25]*4
    a=POLICY["smoothing"]
    for outer,child in zip(counts,counts[1:]):
        row=[u-v for u,v in zip(outer,child)]
        if min(row)<0:
            raise ValueError("nested counts disagree")
        n=sum(row)
        if n:
            p=[(x+a*y)/(n+a) for x,y in zip(row,p)]
    return round(SCALE*sum(p[i] for i,x in enumerate(site.positions()) if choice==x))


class Reliability:
    """Replay predictions in journal order. Fit the rates only on earlier builds."""
    def __init__(self):
        self.model=Model()
        self.bins=[[0,0] for _ in CUTS]

    def update(self,delta):
        # The most specific key captures whether any two positions coincide.
        # Numeric line offsets play no role once these equivalences are known.
        fresh=[[0,0] for _ in CUTS]
        for group,*row in delta:
            if len(group)!=11:
                continue
            keys=[tuple(group[:j]) for j in LENGTHS]
            positions=(1,1 if group[1] else 2,1 if group[0] else 0)
            guess=self.model.predict(keys,positions)
            slot=fresh[bin_for(guess["confidence"])]
            slot[0]+=sum(row)
            slot[1]+=sum(row[i] for i,x in enumerate(positions) if x==guess["line"])
        self.model.extend(delta)
        for old,(n,correct) in zip(self.bins,fresh):
            old[0]+=n
            old[1]+=correct
        return [sum(x) for x in zip(*fresh)]

    def rate(self,score):
        n,correct=self.bins[bin_for(score)]
        return round(SCALE*(correct+.5)/(n+1)) if n else score

    def forecast(self,pending,arch):
        rows=[]
        seen=set()
        for i,row in enumerate(pending):
            identity=tuple(row[:2])
            if identity in seen:
                raise ValueError("duplicate source identity")
            seen.add(identity)
            if not row[8]:
                if row[6] or row[9:]!=[0,0,False]:
                    raise ValueError("inconsistent abstention")
                continue
            site=lines.at_site(identity,row[2:4],arch,*row[4:8])
            pick=self.model.project(site)
            if [pick[f] for f in ("line","confidence","support","offer")]!=row[8:]:
                raise ValueError("original source prediction changed")
            rows.append([i,row[9],exclusive(self.model,site,row[8]),self.rate(row[9])])
        return rows


def prior_fit(root,entries):
    fitting=Reliability()
    previous=None
    source=[]
    for item in entries:
        key=item["build"]
        d=read(root/lines.RECORD/(key+".json"))
        delta=load_gz(root/lines.HOME/key/"update.json.gz")
        m=d["metrics"]["all"]
        if (d["ledger"]!=item["hash"] or d["build"]!=key or d["previous"]!=previous
            or d["prior"]!=fitting.model.samples or d["delta"]!=tag(delta)
            or fitting.update(delta)!=[m["eligible"],m["selected"]]):
            raise ValueError("different past prediction outcomes "+key)
        previous=tag(d)
        source.append([key,previous,d["delta"]])
    return fitting,source


def reviews(rows,pending):
    high=[r for r in rows if r[1]>=CUTOFF]
    budget=(len(high)+99)//100
    order={}
    for pos,name in enumerate(METHODS,1):
        head=sorted(high,key=lambda r:(r[pos],r[1],*pending[r[0]][:2]))[:budget]
        first=None
        if head:
            i=head[0][0]
            row=pending[i]
            first=dict(index=i,module=row[0],symbol=row[1],file=row[4],line=row[8],score=head[0][pos])
        order[name]=dict(first=first,indices=[x[0] for x in head])
    return dict(population=len(high),budget=budget,methods=order)


def prepare(root,entries,write=False):
    doc=policy(root,entries)
    if write:
        if entries[-1]["build"]!=SEED or (root/"builds"/TARGET/"build.json").exists():
            raise ValueError("set confidence policy before the transfer build")
        save(root/PLAN,doc)
    if read(root/PLAN)!=doc:
        raise ValueError("confidence policy changed")
    return doc


def project(root,previous,key,doc):
    if not previous or previous[-1]["build"]!=lines.TARGETS[key] or any(e["build"]==key for e in previous):
        raise ValueError("wrong history for confidence projection")
    meta=read(root/"builds"/key/"build.json")
    lines.ready(root,key,previous,meta["image"])
    original=read(root/lines.HOME/key/"before.json")
    pending=load_gz(root/lines.HOME/key/"predictions.json.gz")
    fit,sources=prior_fit(root,previous)
    if (tag(fit.model.dump())!=original["weights"] or fit.model.samples!=original["train"]
        or fit.model.samples!=sum(n for n,c in fit.bins)):
        raise ValueError("different historical training set")
    rows=fit.forecast(pending,meta["arch"])
    if len(rows)!=original["proposed"]:
        raise ValueError("confidence projection lost proposals")
    forecast=dict(build=key,image=meta["image"],plan=tag(doc),prior=previous[-1]["hash"],
                  stage="before registration" if key==TARGET else "historical development",
                  source=tag(original),inputs=sources,arch=meta["arch"],samples=fit.model.samples,
                  rates=[[b,*v] for b,v in zip(CUTS,fit.bins)],
                  predictions=tag(rows),estimated=len(rows),review=reviews(rows,pending))
    return forecast,rows,pending


def frozen(root,previous,key,doc,write=False):
    if key==TARGET and write and (root/lines.RECORD/(key+".json")).exists():
        raise ValueError("target outcomes already available")
    result=project(root,previous,key,doc)
    name="before" if key==TARGET else "development"
    lines.block(root/BASE/key/"scores.json.gz",result[1],not write)
    lines.put(root/BASE/key/(name+".json"),result[0],not write)
    return result


def ready(root,previous,image):
    doc=prepare(root,previous)
    forecast,rows,pending=frozen(root,previous,TARGET,doc)
    if forecast["image"]!=image:
        raise ValueError("confidence projection belongs to a different image")
    return [CODE,str(PLAN),str(BASE/TARGET/"before.json"),str(BASE/TARGET/"scores.json.gz")]


if __name__=="__main__":
    from learn import ledger
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("plan","freeze"))
    mode=parser.parse_args().mode
    entries=ledger(ROOT)
    doc=prepare(ROOT,entries,write=mode=="plan")
    key=DEV if mode=="plan" else TARGET
    if key==DEV:
        entries=entries[:-1]
    lock,values,identities=frozen(ROOT,entries,key,doc,write=True)
    print(key,lock["estimated"],"proposals",lock["review"]["population"],"high scores",tag(lock))
