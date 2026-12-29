#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Select and execute one training job before the conventional calibration boots."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from provenance import ROOT,digest,load_gz,reference_build
from surface import Surface,tag,read,save,trial,rfloat,amount,compare_runtime
from guest_boot import boot
from learn import ledger

# Only donors with exactly the same source edits are considered. Split by the
# presence of the compiler treatment. All responses are already public here.
BANK={"broadopt":["tuned","adapted","plainopt"],
      "armplusstack":["stack","armstack","broadstack"],
      "rvstack":["stack","armstack","broadstack","armplusstack"]}
TOOL="tools/one_test.py"


def paths(root,key):
    if key not in BANK:
        raise ValueError("unknown one-job comparison")
    folder=root/"models"/key/"one-test"
    return folder/"design.json",folder/"forecast.json",root/"results"/key/"one-test.json"


def source_signature(meta):
    files=sorted(meta["changed"])
    if not files:
        raise ValueError("no changed files")
    return {p:meta["delta"][p] for p in files}


def sizes(rows,names):
    """Keep the unique built-in body in the traced release file, if present."""
    seen={}
    for name,path,_,size,_,module in rows:
        if module or name not in names or not path or path!=names[name]:
            continue
        seen[name]=None if name in seen else size
    return {k:v for k,v in seen.items() if v is not None}


def footprints(root,names,key):
    folder=root/"builds"/key
    meta=read(folder/"build.json")
    table=load_gz(folder/"index.json.gz")
    if tag(table)!=meta["index_hash"]:
        raise ValueError("different linked index for "+key)
    return meta,sizes(table["symbols"],names)


def similarity(left,right,names,hits):
    """Overlap of before/after size pairs for functions observed in the target reference."""
    a,b=left
    c,d=right
    ref=np.array([k in a and k in b for k in names],dtype=float)
    common=np.array([k in a and k in b and c.get(k)==a[k] and d.get(k)==b[k] for k in names],dtype=float)
    mass=np.sqrt(hits)
    denom=mass@ref
    if np.any(denom<=0):
        raise ValueError("no comparable signatures")
    return (mass@common)/denom


def pool(y,match):
    """Kernel regression on observed code footprints, and a covariance of donor disagreements."""
    if y.shape!=match.shape or y.ndim!=2 or y.shape[1]<2 or not np.isfinite(y).all():
        raise ValueError("invalid donor observations")
    if not np.isfinite(match).all() or np.any(match<0) or np.any(match>1+1e-10):
        raise ValueError("invalid agreement")
    unscaled=np.exp(5*(match-match.max(axis=1,keepdims=True)))
    w=unscaled/unscaled.sum(axis=1,keepdims=True)
    mean=np.sum(w*y,axis=1)
    r=np.sqrt(w)*(y-mean[:,None])
    return w,mean,r@r.T


def pick(cov,sim,noise,cost,train):
    # Ignore the selected job's own variance. A useful job informs other jobs.
    n=len(cost)
    if (cov.shape!=(n,n) or sim.shape!=cov.shape or
            not np.isfinite(cost).all() or not np.isfinite(noise).all() or
            not np.isfinite(cov).all() or not np.isfinite(sim).all() or
            np.any(cost<=0) or np.any(noise<=0) or not train):
        raise ValueError("invalid active selection")
    w=cov*(.25+.75*sim)
    v=np.maximum(w.diagonal(),0.)
    denom=v+2*noise**2
    value=np.maximum((w**2).sum(axis=0)-v**2,0.)/denom
    score=value/cost
    j=max(sorted(train),key=lambda i:score[i])
    return j,score,w[:,j]/denom[j],2*np.sqrt(denom[j])


def rounded(a):
    return [rfloat(float(v)) for v in a]


def design(s,key):
    root=s.root
    if key not in BANK or reference_build(key)!=s.reference:
        raise ValueError("wrong reference")
    earlier={}
    for e in ledger(root):
        if e["build"]==key:
            break
        earlier[e["build"]]=e
    if s.reference not in earlier:
        raise ValueError("unregistered baseline")
    loc=load_gz(root/"results"/s.reference/"fields.json.gz")["loc"]
    files={k:loc[k][0] for k in s.names if k in loc}
    signatures={}
    def obtain(k):
        if k not in signatures:
            m,n=footprints(root,files,k)
            if k!=key and (earlier[k]["update"]["index"]!=m["index_hash"] or
                           earlier[k]["update"]["image"]!=m["image"]):
                raise ValueError("unregistered footprint")
            signatures[k]=m,n
        return signatures[k]
    baseline,a=obtain(s.reference)
    target,b=obtain(key)
    y,overlap={},{}
    for donor in BANK[key]:
        row=earlier[donor]
        _,c=obtain(row["update"]["parent"])
        candidate,d=obtain(donor)
        if source_signature(target)!=source_signature(candidate):
            raise ValueError("earlier patch differs")
        data=read(root/"models"/donor/"released.json")
        if (tag(data)!=row["update"]["model"] or data["order"]!=s.ids or
                data["targets"]!=s.ids or len(data["labels"])!=len(s.ids)):
            raise ValueError("wrong donor response")
        y[donor]=data["labels"]
        overlap[donor]=similarity((a,b),(c,d),s.names,s.hits)
    observations=np.array(list(y.values())).T
    match=np.column_stack(list(overlap.values()))
    weights,pred,cov=pool(observations,match)
    j,scores,gain,cap=pick(cov,s.sim,s.noise,s.cost,s.train.tolist())
    return dict(schema=1,build=key,reference=s.reference,inputs=s.input_hash,
                order=s.ids,selected=s.ids[j],ledger={k:earlier[k]["hash"] for k in BANK[key]},
                binary={k:v[0]["index_hash"] for k,v in signatures.items()},
                source=source_signature(target),image=target["image"],base_image=baseline["image"],
                program=digest(root/TOOL),donors=BANK[key],labels=y,
                overlap={k:rounded(v) for k,v in overlap.items()},
                weights={k:rounded(weights[:,i]) for i,k in enumerate(BANK[key])},
                selection=rounded(scores),gain=rounded(gain),limit=rfloat(cap),
                mean=rounded(pred),equal=rounded(observations.mean(axis=1)),
                scope="Forecast the same jobs on unseen builds. The primary error is mean absolute error on the ten reserved jobs in percentage points.")


def prediction(plan,observation):
    j=plan["order"].index(plan["selected"])
    value=float(observation-plan["mean"][j])
    influence=min(plan["limit"],max(-plan["limit"],value))
    return dict(observed=rfloat(observation),residual=rfloat(value),
                applied=rfloat(influence),clipped=abs(value)>plan["limit"],
                predicted=rounded(np.array(plan["mean"])+influence*np.array(plan["gain"])))


def observed(s,key,plan,runtime=None):
    name=plan["selected"]
    if name not in {s.ids[i] for i in s.train}:
        raise ValueError("selected job is outside the training set")
    def execute(build,role):
        folder=key+"/one-"+role
        out=s.root/"logs"/folder
        if runtime is not None and not (out/"trial.json").is_file():
            boot(s.root/"builds"/build/s.image,runtime,out,"measure","noop,"+name,timeout=6000)
        t=trial(s.root,build,folder,require_full=False)
        if list(t["cases"])!=["noop",name]:
            raise ValueError("one job plus its control required")
        return t
    with ThreadPoolExecutor(2) as pair:
        a,b=[f.result() for f in (pair.submit(execute,s.reference,"base"),pair.submit(execute,key,"change"))]
    compare_runtime(s.baseline[0],a,partial=True)
    compare_runtime(a,b)
    counts=[{k:int(t["cases"][name][k]) for k in ("kernel","user")} for t in (a,b)]
    pct=100*(1-counts[1]["kernel"]/counts[0]["kernel"])
    return dict(plan=tag(plan),trials=[tag(a),tag(b)],counts=counts,**prediction(plan,pct))


def check_or_save(path,data,writing):
    if writing:
        save(path,data)
    if read(path)!=data:
        raise ValueError("changed experiment "+str(path))


def probe(key,runtime,root=ROOT):
    a,b,_=paths(root,key)
    folder=root/"logs"/key
    if not b.exists() and ((root/"models"/key/"early.json").exists() or
        (root/"results"/key/"outcomes.json").exists() or any(folder.glob("p*-*"))):
        raise ValueError("candidate observations before the one-test forecast")
    if not a.exists() and any(folder.glob("one-*")):
        raise ValueError("candidate observations before the design")
    s=Surface(root,reference_build(key))
    plan=design(s,key)
    check_or_save(a,plan,True)
    print(key,"selected before measurement",plan["selected"],tag(plan),flush=True)
    locked=observed(s,key,plan,runtime)
    check_or_save(b,locked,True)
    print(key,"forecast locked",tag(locked),flush=True)


def summarize(ids,reserved,case,actual,models,standard=()):
    used={case,*standard}
    if not used.issubset(ids) or not set(reserved)<set(ids) or used.intersection(reserved) or not reserved:
        raise ValueError("reserved jobs must be disjoint")
    def evaluate(names):
        i=[ids.index(k) for k in names]
        rows={}
        for method,pred in models.items():
            errors=np.abs(np.asarray(pred)[i]-np.asarray(actual)[i])
            rows[method]=dict(mae_pp=rfloat(np.mean(errors)),max_pp=rfloat(np.max(errors)))
        return dict(n=len(i),scores=rows)
    return dict(holdout=evaluate(reserved),unselected=evaluate([k for k in ids if k not in used]))


def requested_order(ids,selected):
    if not selected or len(set(selected))!=len(selected) or not set(selected)<=set(ids):
        raise ValueError("invalid conventional job selection")
    return ["noop",*[name for name in ids if name in selected]]


def evaluate(root,key,outcomes,write=False,replay=True):
    a,b,dst=paths(root,key)
    s=Surface(root,reference_build(key))
    plan,forecast=read(a),read(b)
    if replay:
        check_or_save(a,design(s,key),False)
        check_or_save(b,observed(s,key,plan),False)
    if (forecast["plan"]!=tag(plan) or plan["order"]!=s.ids or plan["build"]!=key or
            not outcomes["paired"] or outcomes["build"]!=key or outcomes["repeats"]!=7):
        raise ValueError("trial and one-job plan mismatch")
    earlier=read(root/"models"/key/"early.json")
    prior=read(root/"models"/key/"forecast.json")
    models=dict(one=forecast["predicted"],before=plan["mean"],equal=plan["equal"],
                teacher=[prior["cases"][k]["predicted_pp"] for k in s.ids],
                standard=[earlier["cases"][k]["predicted_pp"] for k in s.ids],
                zero=[0.]*len(s.ids))
    actual=[outcomes["workloads"][k]["change_pp"] for k in s.ids]
    cases={k:dict(actual=actual[i],**{m:v[i] for m,v in models.items()}) for i,k in enumerate(s.ids)}
    hold=[s.ids[i] for i in s.test]
    summary=summarize(s.ids,hold,plan["selected"],actual,models,earlier["targets"])
    control=[trial(root,build,key+"/probe-"+role,require_full=False)
             for build,role in [(s.reference,"base"),(key,"change")]]
    for t in control:
        if list(t["cases"])!=requested_order(s.ids,earlier["targets"]):
            raise ValueError("wrong conventional probe order")
    conventional=sum(int(amount(t,earlier["targets"],k).sum()) for t in control for k in ("kernel","user"))
    events=sum(sum(row.values()) for row in forecast["counts"])
    doc=dict(plan=tag(plan),forecast=tag(forecast),build=key,conventional=earlier["targets"],
             reference=s.reference,selected=plan["selected"],donors=plan["donors"],holdout_ids=hold,
             conventional_events=conventional,events=events,observed=forecast["observed"],
             clipped=forecast["clipped"],cases=cases,outcomes=tag(outcomes),**summary)
    for method,group in [("teacher","forecast"),("standard","early")]:
        if abs(doc["holdout"]["scores"][method]["mae_pp"]-outcomes[group]["mae_pp"])>1e-6:
            raise ValueError("different transfer errors")
    check_or_save(dst,doc,write)
    return doc


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("key",choices=BANK)
    ap.add_argument("runtime",type=Path,nargs="?")
    args=ap.parse_args()
    if args.runtime is not None:
        probe(args.key,args.runtime)
    else:
        result=evaluate(ROOT,args.key,read(ROOT/"results"/args.key/"outcomes.json"))
        print(result["build"],result["holdout"])
