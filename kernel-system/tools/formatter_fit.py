#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Transfer an observed formatter substitution to its new kernel call sites."""
from statistics import median
import numpy as np
from surface import rfloat

PRIOR_SD=40.
RADIUS=2.
FNS=("seq_put_decimal_ull","seq_put_decimal_ull_width")
KINDS=("wrapper","other")
MEASURES=("digits","pairwrite","reportpair","replacement","combined")
PAIRS={"digits":("base","digits"),"pairwrite":("base","pairwrite"),"reportpair":("base","reportpair"),
       "replacement":("digits","pairwrite"),"combined":("stack","reportpair")}


def rounded(a):
    return [rfloat(v) for v in a]


def rates(fields,jobs,events):
    # seq_put_decimal_ull calls the width routine exactly once. Its entry
    # counts are a subset, so do not charge the same call to both columns.
    if any(fields["loc"][f][0]!="fs/seq_file.c" for f in FNS):
        raise ValueError("formatter names have ambiguous or different sources")
    counts=fields["counts"]
    if len(jobs)!=len(events) or np.any(np.asarray(events)<=0):
        raise ValueError("expected a positive kernel interval for each job")
    x=[]
    for job,total in zip(jobs,events):
        wrapper,wide=[counts[job].get(f,0)-counts["noop"].get(f,0) for f in FNS]
        if wide<wrapper or wrapper<0:
            raise ValueError("inconsistent wrapper nesting")
        x.append([100*wrapper/total,100*(wide-wrapper)/total])
    return np.array(x)


def fit(x,y,noise):
    x,y,noise=map(lambda v:np.asarray(v,dtype=float),(x,y,noise))
    if (x.ndim!=2 or x.shape!=(len(y),2) or y.shape!=noise.shape or y.ndim!=1
            or not len(y) or np.any(noise<=0) or np.any(x<0)
            or not all(np.isfinite(a).all() for a in (x,y,noise))):
        raise ValueError("invalid exposure model observations")
    weighted=x/noise[:,None]
    precision=weighted.T@weighted+np.eye(2)/PRIOR_SD**2
    cov=np.linalg.solve(precision,np.eye(2))
    coef=cov@(weighted.T@(y/noise))
    return coef,cov


def choice(k,variance,cost,train):
    n=len(cost)
    if (k.shape!=(n,n) or variance.shape!=(n,) or np.any(variance<=0)
            or not np.isfinite(k).all() or not np.isfinite(variance).all() or not np.isfinite(cost).all()
            or np.any(cost<=0) or not train or any(i<0 or i>=n for i in train)):
        raise ValueError("invalid probe design inputs")
    gain=np.maximum(0,(k*k).sum(axis=0)-np.diag(k)**2)/(np.diag(k)+variance)
    score=gain/cost
    j=max(sorted(train),key=lambda i:score[i])
    if score[j]<=0:
        raise ValueError("no useful cross-job evidence")
    return j,score


def design(x,y,z,noise,cost,train,names):
    # y contains only the independent edit's training observations.
    if (len(set(train))!=len(train) or len(train)<3 or len(names)!=len(noise) or
            x.shape!=(len(train),2) or z.shape!=(len(names),2) or np.any(z<0)):
        raise ValueError("incorrect design geometry")
    sigma=noise[train]*np.sqrt(2/3)
    coef,cov=fit(x,y,sigma)
    variance=2*noise**2
    j,scores=choice(z@cov@z.T,variance,cost,train)

    def fold(subset,a,b):
        column=z@(b@z[j])
        scale=column[j]+variance[j]
        return dict(omitted=subset,coefficients=rounded(a),prediction=rounded(z@a),
                    gain=rounded(column/scale),limit=rfloat(RADIUS*np.sqrt(scale)))

    folds=[fold(None,coef,cov)]
    for pos,i in enumerate(train):
        keep=np.arange(len(train))!=pos
        folds.append(fold(names[i],*fit(x[keep],y[keep],sigma[keep])))
    return dict(job=names[j],selected=j,scores=rounded(scores),folds=folds,
                mean=folds[0]["prediction"],prior_sd=PRIOR_SD,radius=RADIUS)


def update(plan,actual):
    j=plan["selected"]
    if not np.isfinite(actual):
        raise ValueError("invalid observation")
    changes=[]
    for fold in plan["folds"]:
        residual=actual-fold["prediction"][j]
        safe=max(-fold["limit"],min(fold["limit"],residual))
        changes.append(safe*np.asarray(fold["gain"]))
    raw=changes[0]
    lo,hi=np.min(changes,axis=0),np.max(changes,axis=0)
    least=np.maximum(0,lo)+np.minimum(0,hi)
    mean=np.asarray(plan["mean"])
    return dict(actual=rfloat(actual),zero=rounded(np.zeros_like(mean)),prior=rounded(mean),
                one=rounded(mean+raw),guarded=rounded(mean+least),low=rounded(lo),high=rounded(hi),
                skipped=[i for i in range(len(mean)) if i!=j and lo[i]<0<hi[i]])


def effects(counts,index):
    """For a specified job group, sum before taking each block's relative cost."""
    if set(counts)!={b for pair in PAIRS.values() for b in pair}:
        raise ValueError("incomplete experiment block")
    if not len(index) or len(set(index))!=len(index):
        raise ValueError("no jobs or repeated job")
    out={}
    for k in ("kernel","total"):
        values={b:np.asarray(rec[k])[:,index].sum(axis=1) for b,rec in counts.items()}
        if any(len(v)!=7 or np.any(v<=0) or not np.isfinite(v).all() for v in values.values()):
            raise ValueError("expected seven positive block sums")
        rows={name:100*(values[after]/values[before]-1) for name,(before,after) in PAIRS.items()}
        rows["interaction"]=100*((values["reportpair"]-values["stack"])-(values["pairwrite"]-values["digits"]))/values["base"]
        out[k]={name:dict(cost_pct=rfloat(median(d)),minimum=rfloat(min(d)),maximum=rfloat(max(d)),
                          below=int((d<0).sum()),blocks=rounded(d)) for name,d in rows.items()}
    return out
