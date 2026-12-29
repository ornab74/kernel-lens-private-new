#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reuse measured formatter costs to propose one combination of two reviewed edits."""
from statistics import median
import numpy as np
from surface import rfloat
from formatter_fit import fit,rounded,choice

CANDIDATES=("base","digits","pairwrite")
TARGET="fieldmix"
KEYS=(*CANDIDATES,TARGET)
STAGES=("wrapper","other")
CONTRASTS={**{b:("base",b) for b in KEYS[1:]},
           "vs_digits":("digits",TARGET),"vs_pair":("pairwrite",TARGET)}


def fitted(x,y,noise):
    coefs=[np.zeros(2)]
    covs=[np.zeros((2,2))]
    for k in CANDIDATES[1:]:
        coef,cov=fit(x,y[k],noise)
        coefs.append(coef)
        covs.append(cov)
    beta=np.asarray(coefs)
    select=beta.argmin(axis=0)
    combined=beta[select,[0,1]]
    # The two fits use the same original build. This diagonal term is
    # a planning approximation. Sensitivity is added from omitted jobs below.
    variance=[covs[k][j,j] for j,k in enumerate(select)]
    return dict(coef={k:rounded(v) for k,v in zip(CANDIDATES,beta)},
                selected=[CANDIDATES[k] for k in select],
                effective=rounded(combined),variance=rounded(variance))


def propose(x,y,noise,cost,train,names):
    ids=list(train)
    if (len(set(ids))!=len(ids) or len(ids)<3 or len(names)!=len(set(names))
            or x.shape!=(len(names),2) or len(noise)!=len(names) or len(cost)!=len(names)
            or not set(ids)<=set(range(len(names))) or set(y)!=set(CANDIDATES[1:])
            or any(set(values)!={names[i] for i in ids} for values in y.values())):
        raise ValueError("require only the specified training labels")
    def run(indices):
        values={k:[a[names[i]] for i in indices] for k,a in y.items()}
        return fitted(x[indices],values,noise[indices])
    plan=run(ids)
    folds={names[j]:run([i for i in ids if i!=j]) for j in ids}
    plan["support"]=[sum(f["selected"][i]==k for f in folds.values())
                     for i,k in enumerate(plan["selected"])]
    plan["exceptions"]=[[n for n,f in folds.items() if f["selected"][i]!=k]
                         for i,k in enumerate(plan["selected"])]
    plan["agreement"]=bool(min(plan["support"])==len(ids))
    plan["folds"]=folds
    # The edit is fixed. Delete-one changes in this variance estimate do not
    # switch to a different generated program.
    chosen=plan["selected"]
    estimates=np.array([[f["coef"][k][j] for j,k in enumerate(chosen)] for f in folds.values()])
    offsets=estimates-np.mean(estimates,axis=0)
    variation=(len(ids)-1)/len(ids)*offsets.T@offsets
    sigma=variation+np.diag(plan["variance"])
    k=x@sigma@x.T
    variance=2*noise**2
    selected,scores=choice(k,variance,cost,ids)
    plan.update(job=names[selected],scores=rounded(scores),
                gain=rounded(k[:,selected]/(k[selected,selected]+variance[selected])),
                covariance=[rounded(row) for row in sigma],
                predicted={name:rounded(x@beta) for name,beta in
                           {**plan["coef"],TARGET:plan["effective"]}.items()})
    return plan


def adjust(plan,observed,names):
    if len(names)!=len(set(names)) or not np.isfinite(observed):
        raise ValueError("invalid job observation")
    j=names.index(plan["job"])
    pred=plan["predicted"][TARGET]
    residual=observed-pred[j]
    return dict(observed=rfloat(observed),residual=rfloat(residual),
                predicted=rounded(np.array(pred)+np.array(plan["gain"])*residual))


def effects(counts,indices):
    if (set(counts)!=set(KEYS) or not len(indices) or len(set(indices))!=len(indices)
            or any(set(m)!=set(("kernel","total")) for m in counts.values())):
        raise ValueError("incomplete group")
    out={}
    for field in ("kernel","total"):
        values={b:np.asarray(m[field]) for b,m in counts.items()}
        if (len({v.shape for v in values.values()})!=1 or
                any(v.ndim!=2 or len(v)!=7 or np.any(v<=0) or not np.isfinite(v).all() for v in values.values())
                or min(indices)<0 or max(indices)>=len(values[TARGET][0])):
            raise ValueError("require a complete seven-group panel")
        sums={k:v[:,indices].sum(axis=1) for k,v in values.items()}
        out[field]={}
        for key,(a,b) in CONTRASTS.items():
            pct=100*(sums[b]/sums[a]-1)
            out[field][key]=dict(cost_pct=rfloat(median(pct)),minimum=rfloat(min(pct)),
                                 maximum=rfloat(max(pct)),below=int((pct<0).sum()),blocks=rounded(pct))
    return out
