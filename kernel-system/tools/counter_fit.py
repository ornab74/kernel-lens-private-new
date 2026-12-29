#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Predict and score changes in native formatter CPU time from field mixes."""
from statistics import median

import numpy as np
from surface import rfloat, tag

LEVELS=("digits","pairwrite")
FEATURES=("intercept","small_unpadded_one_byte","other_small","padded","extra_digits_over_six")
PENALTY=0.2


def traits(row):
    n=row["count"]
    return [1.,row["fast"]/n,(row["small"]-row["fast"])/n,
            row["padded"]/n,(row["digits"]/n-1)/6]


def model(case_info,train,values):
    if (not train or len(set(train))!=len(train) or set(train)!=set(values) or not set(train).issubset(case_info)
            or any(case_info[name]["split"]!="train" for name in train)):
        raise ValueError("target leakage or incomplete training panel")
    x=np.array([traits(case_info[k]) for k in train])
    y=np.array([[values[k][variant] for variant in LEVELS] for k in train])
    if not np.isfinite(y).all():
        raise ValueError("invalid native labels")
    penalty=np.eye(x.shape[1])*PENALTY
    penalty[0,0]=0.
    weights=np.linalg.solve(x.T@x+penalty,x.T@y)
    return dict(terms=list(FEATURES),penalty=PENALTY,train=train,labels=tag(values),
                mean={k:rfloat(float(y[:,i].mean())) for i,k in enumerate(LEVELS)},
                weights={k:[rfloat(float(w)) for w in weights[:,i]] for i,k in enumerate(LEVELS)})


def predict(fit,case):
    if fit["terms"]!=list(FEATURES):
        raise ValueError("inconsistent native predictor")
    return {k:rfloat(sum(c*x for c,x in zip(fit["weights"][k],traits(case)))) for k in LEVELS}


def changes(times):
    # Both original and control execute the unmodified code at distinct locations.
    ref=.5*(times["original"]+times["control"])
    measures={k:100*(times[k]/ref-1) for k in LEVELS}
    return dict(**measures,control=100*(times["control"]/times["original"]-1),
                additional=100*(times["pairwrite"]/times["digits"]-1))


def summary(rows):
    if len(rows)!=16:
        raise ValueError("expected sixteen measurements across two layouts")
    samples=[changes(row) for row in rows]
    out={}
    for key in samples[0]:
        values=[r[key] for r in samples]
        out[key]=dict(cost_pct=rfloat(median(values)),min_pct=rfloat(min(values)),max_pct=rfloat(max(values)),
                      median_abs_pct=rfloat(median(map(abs,values))),lower=sum(v<0 for v in values),
                      by_layout=[dict(lower=sum(v<0 for v in subset),cost_pct=rfloat(median(subset)))
                                 for subset in (values[:8],values[8:])])
    return out


def label(rows):
    out=summary(rows)
    return {k:out[k]["cost_pct"] for k in LEVELS}


def aggregate(index,times,keys):
    if not keys:
        raise ValueError("no groups in subset")
    # Convert per-field estimates to one replay of each specified sample.
    rows=[{name:sum(times[k][block][name]*index[k]["count"] for k in keys)
           for name in ("original","control",*LEVELS)} for block in range(16)]
    return dict(cases=len(keys),fields=sum(index[k]["count"] for k in keys),**summary(rows))


def score(index,rows,lock,test):
    if any(index[k]["split"]!="reserved" for k in test) or not test:
        raise ValueError("incorrect reserved split")
    out={}
    for variant in LEVELS:
        def mae(value):
            return rfloat(sum(abs(rows[k][variant]["cost_pct"]-value(k)) for k in test)/len(test))
        out[variant]=dict(mae_pp=mae(lambda k:lock["predictions"][k][variant]),
                          mean_pp=mae(lambda k:lock["model"]["mean"][variant]),
                          zero_pp=mae(lambda k:0.))
    return out


def screen(totals):
    check=totals["pairwrite"]
    threshold=max(1.,totals["control"]["median_abs_pct"])
    return dict(threshold=threshold,
                investigate=check["cost_pct"] < -threshold and all(s["lower"]>=6 for s in check["by_layout"]))
