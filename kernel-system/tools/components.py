#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare compiler changes, edited source and the combination in the same boot groups."""
import numpy as np
from surface import read,tag,save,trial,amount,rfloat
from learn import identity,units,summary


def design(s,build,n):
    selected=read(s.root/"models/selection.json")
    compiler=selected["compiler"]
    if not compiler:
        return None
    roles={"base":"base","change":"tuned","compiler":compiler}
    original=identity(s.root,"base")
    source=identity(s.root,"stack")
    alone=identity(s.root,compiler)
    if (original["config"]!=build["config"] or alone["config"]!=build["config"] or
            alone["changed"] or compiler not in s.actions["tuned"]["members"]):
        raise ValueError("different compiler control")
    if (source["config"]==build["config"] and source["changed"]==build["changed"] and
            all(source["delta"][p]==build["delta"][p] for p in build["changed"])):
        roles["source"]="stack"
    # Rotate submission order across groups. Each role gets an independent
    # guest. Limit concurrent instances to two, even with four roles.
    sequence=list(roles)
    order=[]
    for i in range(n):
        k=i%len(sequence)
        group=sequence[k:]+sequence[:k]
        if (i//len(sequence))%2:
            group[1:]=group[:0:-1]
        order.append(group)
    return dict(roles=roles,images={v:identity(s.root,v)["image"] for v in roles.values()},
                tests={v:tag(units(s.root,v)) for v in roles.values()},
                decision=tag(selected),order=order)


def interaction(counts):
    """Excess combined cost, in points of the original, per matched group."""
    base,source,compiler,combined=(np.asarray(counts[k],float) for k in ("base","source","compiler","change"))
    if any(z.shape!=base.shape or (z<=0).any() for z in (base,source,compiler,combined)):
        raise ValueError("unaligned or empty cells")
    return 100*((combined-compiler)-(source-base))/base


def aggregate(x):
    return dict(median=rfloat(np.median(x)),minimum=rfloat(np.min(x)),maximum=rfloat(np.max(x)),
                values=[rfloat(z) for z in x])


def calculate(s,lock,runs,original):
    roles=lock["controls"]["roles"]
    n=len(runs)
    raw={"base":original,"change":runs}
    for role in set(roles)-set(raw):
        raw[role]=[trial(s.root,roles[role],f"tuned/p{i+1:02d}-{role}") for i in range(n)]
    pairs=[("base","compiler"),("compiler","change"),("base","change")]
    if "source" in roles:
        pairs.extend([("base","source"),("source","change")])
    out={}
    for a,b in pairs:
        result,_=summary(s,roles[b],raw[b],raw[a],paired=True)
        result["reference"]=roles[a]
        out[a+"_"+b]=result
    deviations={}
    if "source" in roles:
        for scope in ("all","non_monitor","kernel_plus_user",*s.ids):
            indices=(s.ids if scope in ("all","kernel_plus_user") else
                     [j["id"] for j in s.rows if j["group"] not in ("monitor","utilities")]
                     if scope=="non_monitor" else [scope])
            fields=["kernel","user"] if scope=="kernel_plus_user" else ["kernel"]
            counts={k:[sum(amount(t,indices,f).sum() for f in fields) for t in v] for k,v in raw.items()}
            deviations[scope]=aggregate(interaction(counts))
    doc=dict(roles=roles,groups=n,design=tag(lock),contrasts=out,interaction_cost_pp=deviations)
    save(s.root/"results/tuned/components.json",doc)
    return doc


def table(doc):
    for key,result in doc["contrasts"].items():
        for job,x in [(n,result[n]) for n in ("all","non_monitor","kernel_plus_user")]+list(result["workloads"].items()):
            yield dict(contrast=key,reference=result["reference"],build=result["build"],job=job,
                       groups=doc["groups"],median_cost_pct=-x["change_pp"],min_cost_pct=-x["max_pp"],
                       max_cost_pct=-x["min_pp"],lower=sum(v>0 for v in x["runs"]),
                       **{"pair_"+str(i+1):-v for i,v in enumerate(x["runs"])})
