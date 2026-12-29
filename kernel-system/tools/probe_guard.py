#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""A prospective sensitivity check for transferring one workload's correction."""
from pathlib import Path
import argparse
import numpy as np
from learn import ledger
from surface import ROOT,Surface,read,tag,digest
from provenance import reference_build
from one_test import BANK,pool,pick,rounded,summarize,check_or_save,paths as one_paths

TARGETS=("armplusstack","rvstack")
POLICY="models/probe-guard/policy.json"
TOOL="tools/probe_guard.py"


def paths(root,key):
    if key not in TARGETS:
        raise ValueError("no prospective sensitivity test for this build")
    return root/"models"/key/"one-test/guard.json",root/"results"/key/"probe-guard.json"


def policy(root=ROOT,write=False):
    history={r["build"]:r for r in ledger(root)}
    basis=history["broadopt"]
    prior=read(one_paths(root,"broadopt")[2])
    if tag(prior)!=basis["update"]["one_test"]:
        raise ValueError("incorrect original one-test experiment")
    lock=root/POLICY
    if write and not lock.exists():
        for key in TARGETS:
            if key in history or any(p.exists() for p in one_paths(root,key)) or any((root/"logs"/key).glob("one-*")):
                raise ValueError("policy must be saved before the new observations")
    spec=dict(schema=1,source={p:digest(root/p) for p in (TOOL,"tools/one_test.py")},
              triggered_by=dict(build="broadopt",registration=basis["hash"],study=tag(prior)),
              targets={k:BANK[k] for k in TARGETS},
              rule="Keep the selected probe fixed. Recompute its clipped update with each earlier build removed. "
                   "For each other job choose the point nearest zero in the interval spanning all updates, "
                   "including the full bank. Add it to the original full-bank estimate.",
              primary="Mean absolute error on the original ten reserved jobs, in percentage points.",
              comparisons=["before","one","guarded","standard"],
              limits="The earlier builds share code. Sensitivity is not a confidence interval. "
                     "These are familiar workloads on new builds. No additional execution enters the forecast.")
    check_or_save(lock,spec,write)
    return spec


def conservative(corrections):
    a=np.asarray(corrections,dtype=float)
    if a.ndim!=2 or len(a)<2 or not a.shape[1] or not np.isfinite(a).all():
        raise ValueError("missing, malformed or nonfinite donor corrections")
    # Projection of zero onto each closed interval.
    return np.maximum(0,a.min(axis=0))+np.minimum(0,a.max(axis=0))


def propose(s,plan,observation):
    names=plan["donors"]
    if (len(names)<3 or len(set(names))!=len(names) or plan["order"]!=s.ids or
            observation["plan"]!=tag(plan) or plan["inputs"]!=s.input_hash):
        raise ValueError("not a matching multi-donor observation")
    j=s.ids.index(plan["selected"])
    if j not in s.train:
        raise ValueError("probe outside the training split")
    mean=np.asarray(plan["mean"])
    complete=np.asarray(observation["predicted"])-mean
    if complete.shape!=(len(s.ids),) or not np.isfinite(observation["observed"]):
        raise ValueError("invalid probe observation")
    corrections={}
    for removed in names:
        take=[name for name in names if name!=removed]
        labels=np.column_stack([plan["labels"][k] for k in take])
        match=np.column_stack([plan["overlap"][k] for k in take])
        _,mu,cov=pool(labels,match)
        _,_,gain,limit=pick(cov,s.sim,s.noise,s.cost,[j])
        shift=float(np.clip(observation["observed"]-mu[j],-limit,limit))
        corrections[removed]=rounded(shift*gain)
    full=rounded(complete)
    supported=conservative([full,*corrections.values()])
    supported[j]=full[j]
    return dict(full=full,omissions=corrections,supported=rounded(supported),
                predicted=rounded(mean+supported),selected=plan["selected"])


def freeze(root,key,s,write=False,confirm=False):
    forecast,_=paths(root,key)
    spec=policy(root)
    if write and not forecast.exists():
        if (any((root/"logs"/key).glob("p*-*")) or (root/"models"/key/"early.json").exists()
                or (root/"results"/key/"outcomes.json").exists()):
            raise ValueError("other observations already available")
    a,b,_=one_paths(root,key)
    plan,obs=read(a),read(b)
    if plan["build"]!=key or plan["donors"]!=spec["targets"][key] or s.reference!=reference_build(key):
        raise ValueError("different donor family")
    data=dict(policy=tag(spec),build=key,plan=tag(plan),forecast=tag(obs),**propose(s,plan,obs))
    check_or_save(forecast,data,write)
    if confirm:
        print("Sensitivity forecast saved before ordinary calibration",key,tag(data),flush=True)
    return data


def assess(root,key,write=False):
    s=Surface(root,reference_build(key))
    forecast=freeze(root,key,s)
    original=read(one_paths(root,key)[2])
    if (original["plan"]!=forecast["plan"] or original["forecast"]!=forecast["forecast"]
            or original["holdout_ids"]!=[s.ids[i] for i in s.test]):
        raise ValueError("original estimate differs")
    cases=original["cases"]
    def values(label):
        return [cases[k][label] for k in s.ids]
    models={k:values(k) for k in ("before","one","standard")}
    models["guarded"]=forecast["predicted"]
    scores=summarize(s.ids,original["holdout_ids"],forecast["selected"],values("actual"),
                     models,original["conventional"])
    for subset in ("holdout","unselected"):
        for k in ("before","one","standard"):
            if scores[subset]["scores"][k]!=original[subset]["scores"][k]:
                raise ValueError("discarded or changed an original score")
    evidence={k:dict(full=forecast["full"][i],retained=forecast["supported"][i],
                     guarded=models["guarded"][i],actual=cases[k]["actual"])
              for i,k in enumerate(s.ids)}
    def decisions(ids):
        items=[evidence[n] for n in ids if n!=forecast["selected"]]
        return dict(other_jobs=len(items),suppressed=sum(bool(r["full"]) and not r["retained"] for r in items),
                    reduced=sum(0<abs(r["retained"])<abs(r["full"]) for r in items),
                    unchanged=sum(r["retained"]==r["full"] for r in items))
    result=dict(build=key,specification=forecast["policy"],forecast=tag(forecast),original=tag(original),
                decisions=decisions(s.ids),reserved=decisions(original["holdout_ids"]),cases=evidence,**scores)
    check_or_save(paths(root,key)[1],result,write)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step",choices=["commit",*TARGETS])
    args=parser.parse_args()
    if args.step=="commit":
        print("Policy",tag(policy(ROOT,True)))
    else:
        print(args.step,assess(ROOT,args.step)["holdout"])
