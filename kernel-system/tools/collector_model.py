#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Transfer the measured cost of a single formatting change to three real scrapes."""
import numpy as np
from formatter_fit import fit,choice,rounded,update
from surface import rfloat


def model(x,y,sd,workloads,z,noise,cost,labels):
    """Leave a complete training workload out of both contexts at the same time."""
    x,y,sd,z,noise,cost=map(lambda t:np.asarray(t,dtype=float),(x,y,sd,z,noise,cost))
    if (len(workloads)!=len(y) or len(set(workloads))<3 or z.shape!=(len(labels),2)
        or len(labels)!=len(set(labels)) or noise.shape!=(len(labels),)
        or np.any(z<0) or not np.isfinite(z).all() or np.any(noise<=0)):
        raise ValueError("bad transfer rows")
    w,c=fit(x,y,sd)
    variance=2*noise**2
    j,scores=choice(z@c@z.T,variance,cost,list(range(len(labels))))

    def fold(name,weight,cov):
        column=z@cov@z[j]
        scale=column[j]+variance[j]
        return dict(omitted=name,prediction=rounded(z@weight),gain=rounded(column/scale),
                    limit=rfloat(2*np.sqrt(scale)))
    folds=[fold(None,w,c)]
    for name in sorted(set(workloads)):
        keep=np.array([k!=name for k in workloads])
        folds.append(fold(name,*fit(x[keep],y[keep],sd[keep])))
    return dict(coefficients=rounded(w),covariance=[rounded(row) for row in c],
                selected=j,job=labels[j],scores=rounded(scores),order=labels,
                mean=folds[0]["prediction"],folds=folds)


def projection(plan,earlier,observed):
    if (len(earlier)!=len(plan["mean"]) or not np.isfinite(earlier).all() or
            plan["order"][plan["selected"]]!=plan["job"]):
        raise ValueError("different projection inputs")
    return dict(**update(plan,observed),early=rounded(earlier))


def errors(order,selected,observed,forecast):
    """Withhold the measured cell, then withhold both copies of its endpoint."""
    if (len(set(order))!=6 or len(order)!=6 or selected not in order or
        len({k.rsplit("/",1)[1] for k in order})!=3 or not np.isfinite(observed).all()):
        raise ValueError("expected two contexts for each of three endpoints")
    masks={"remaining":[k for k in order if k!=selected],
           "different_job":[k for k in order if k.split("/")[-1]!=selected.split("/")[-1]]}
    if len(masks["different_job"])!=4:
        raise ValueError("unbalanced endpoint")
    scores={}
    for group,keys in masks.items():
        ids=[order.index(k) for k in keys]
        scores[group]={m:rfloat(np.mean([abs(observed[i]-forecast[m][i]) for i in ids]))
                       for m in ("zero","early","prior","one","guarded")}
    return dict(jobs=masks,mae_pp=scores)
