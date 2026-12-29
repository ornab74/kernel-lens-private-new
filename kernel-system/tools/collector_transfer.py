#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Evaluate one exporter's predicted cost in two reporting contexts on identical guest inputs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import numpy as np

import formatter_transfer as earlier
from formatter_fit import fit,rates,rounded
from collector_model import model,projection,errors
from exporter import NAMES,TITLES
from fields import fields
from run import boot
from surface import ROOT,Surface,read,save,load_gz,tag,digest,trial,amount,compare_runtime,rfloat

DIR=Path("models/collector-transfer")
POLICY=DIR/"policy.json"
WARM=DIR/"references.json"
PRIOR=DIR/"design.json"
LOCK=DIR/"forecast.json"
AFTER=DIR/"updated.json"
RESULT=Path("results/collector-transfer.json")
LOG="collector-transfer"
ARMS={"isolated":("digits","pairwrite"),"combined":("stack","reportpair")}
KEYS=tuple(k for pair in ARMS.values() for k in pair)
REFERENCES=KEYS[::2]
ORDER=[k+"/"+j for k in ARMS for j in NAMES]
# A four-run Williams square, then three reversals. The order is submission
# order. No test assumes that concurrent guests exit in that order.
SEQUENCE=[[KEYS[(i+j)%4] for j in (0,1,3,2)] for i in range(4)]
SEQUENCE+=[s[::-1] for s in SEQUENCE[:3]]
PROGRAMS=("tools/collector_transfer.py","tools/collector_model.py","tools/formatter_fit.py",
          "tools/run.py","tools/fields.py","guest/export.py")


def rule(root):
    return dict(programs={p:digest(root/p) for p in PROGRAMS},
                study=tag(read(root/earlier.POLICY)),runtime=digest(root/"config/exporter-runtime.json"),
                references={k:read(root/"builds"/k/"build.json")["image"] for k in REFERENCES},
                pairs={k:list(v) for k,v in ARMS.items()},order=ORDER,sequence=SEQUENCE,
                jobs=dict(zip(NAMES,TITLES)),
                action="Replace only the single-digit edit with the paired store. Keep the same kernel configuration.",
                input="One trace and three cost samples for each reference. No earlier scrape outcomes for the new edits.",
                selection="Use the refit on 60 standard observations. Maximize predicted reduction in other cells per measured instruction.",
                primary="Mean absolute error in percentage points over the five other scrape and context combinations.",
                secondary="Mean absolute error on the four combinations for different collection modes from the selected one.",
                comparisons=["zero change","25 original observations","60 observations","one paired job","one job with sign guard"],
                guard="Omit each standard workload in both contexts. Apply the smallest supported correction and skip direction conflicts.",
                effect="Seven matched groups for all four builds. Negative percentages mean fewer instructions.")


def put(root,path,doc,writing=False):
    if writing:
        save(root/path,doc)
    if read(root/path)!=doc:
        raise ValueError("different collector study record "+str(path))
    return doc


def get(root,key,name,runtime=None,mode="measure",job=None):
    folder=LOG+"/"+name
    dest=root/"logs"/folder
    selection="all" if job is None else "noop,"+job
    if runtime and not (dest/"trial.json").exists():
        boot(root/"builds"/key/"bzImage",runtime,dest,mode,selection=selection,
             suite="exporter",timeout=7200)
    t=trial(root,key,folder,mode,require_full=job is None)
    if t.get("suite")!="exporter" or list(t["cases"])!=["noop",*([job] if job else NAMES)]:
        raise ValueError("wrong exporter selection")
    return t


def references(root,runtime,workers,policy):
    original=trial(root,"base","exporter/r1")
    profile=trial(root,"base","exporter/profile","profile")
    result={}
    for key in REFERENCES:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            prof=pool.submit(get,root,key,"profile-"+key,runtime,"profile")
            trials=[pool.submit(get,root,key,f"sample-{key}-{j}",runtime) for j in range(1,4)]
            trace=prof.result()
            rows=[r.result() for r in trials]
        compare_runtime(profile,trace)
        for t in rows:
            compare_runtime(original,t)
        names=amount(rows[0],NAMES)
        costs=np.stack([amount(t,NAMES)+amount(t,NAMES,"user") for t in rows])
        kernel=np.stack([amount(t,NAMES) for t in rows])
        ref=np.median(kernel,axis=0)
        if len(names)!=3 or np.any(ref<=0):
            raise ValueError("incomplete reference costs")
        mad=np.median(np.abs(100*(kernel/ref-1)),axis=0)
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            fields(root/"builds"/key,root/"logs"/LOG/("profile-"+key),folder)
            traces=load_gz(folder/"fields.json.gz")
            x=rates(traces,NAMES,ref)
        result[key]=dict(profile=tag(trace),runs=[tag(t) for t in rows],fields=tag(traces),
                         design=[rounded(q) for q in x],kernel=rounded(ref),cost=rounded(np.median(costs,axis=0)),
                         noise=rounded(np.maximum(.20,1.4826*mad)))
        print("Checked collector reference",key,result[key]["design"],flush=True)
    return dict(policy=tag(policy),observed=result)


def training(root):
    s=Surface(root)
    design=read(root/earlier.PRIOR)
    trial_data=read(root/earlier.RESULT)
    after=read(root/earlier.AFTER)
    if (design["policy"]!=tag(read(root/earlier.POLICY)) or design["inputs"]!=s.input_hash or
            trial_data["locked"]!=tag(read(root/earlier.LOCK)) or
            earlier.refit(s,design,trial_data)!=after or after["count"]!=60):
        raise ValueError("the 60 earlier observations do not reproduce the earlier fit")
    current={key:read(root/"builds"/key/"build.json") for key in KEYS}
    if ({v["config"] for v in current.values()}!={current["stack"]["config"]} or any(
          m["image"]!=design["images"][k] or digest(root/"builds"/k/"bzImage")!=m["image"]
          for k,m in current.items())):
        raise ValueError("different training and transfer binaries")
    x=design["training"]+design["target"]
    y=design["observations"]+[trial_data["jobs"][k]["kernel"]["combined"]["cost_pct"] for k in s.ids]
    noise=np.concatenate((s.noise[s.train]*np.sqrt(2/3),s.noise*np.sqrt(2/7)))
    jobs=design["split"]["train"]+s.ids
    return x,y,noise,jobs,design,after


def design_study(root,controls):
    x,y,noise,jobs,design,after=training(root)
    def columns(field):
        return np.asarray([v for k in REFERENCES for v in controls["observed"][k][field]],dtype=float)
    z=columns("design")
    rates_noise=columns("noise")
    costs=columns("cost")
    predictor=model(x,y,noise,jobs,z,rates_noise,costs/np.median(costs),ORDER)
    if predictor["coefficients"]!=after["coefficients"] or predictor["covariance"]!=after["covariance"]:
        raise ValueError("different fitted standard model")
    return dict(prior=tag(after),reference=tag(controls),model=predictor,inputs=z.tolist(),
                noise=rates_noise.tolist(),cost=costs.tolist(),images={k:design["images"][k] for k in KEYS},
                early=rounded(z@np.asarray(design["model"]["folds"][0]["coefficients"])))


def observe(root,design,runtime):
    pred=design["model"]
    context,job=pred["job"].split("/")
    keys=ARMS[context]
    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b=pool.map(lambda key:get(root,key,"probe-"+key,runtime,job=job),keys)
    compare_runtime(trial(root,"base","exporter/r1"),a,partial=True)
    compare_runtime(a,b)
    cost=sum(t["cases"][job][f] for t in (a,b) for f in ("kernel","user"))
    v=rfloat(100*(b["cases"][job]["kernel"]/a["cases"][job]["kernel"]-1))
    return dict(design=tag(design),selected=pred["job"],probe_events=cost,trials=[tag(a),tag(b)],
                prediction=projection(pred,design["early"],v))


def comparison(blocks,keys):
    # Preserve original counts for direct checks by comparisons.match.
    from comparisons import compare
    a,b=[[r[k] for r in blocks] for k in keys]
    def estimate(names):
        value=compare(a,b,names)
        v,w=value["kernel"],value["total"]
        return dict(change_pp=-v["cost_pct"],combined_pp=-w["cost_pct"],lower=v["lower"],
                    before=v["before"],after=v["after"],details=value)
    return dict(all=estimate(NAMES),cases={k:dict(title=t,**estimate([k])) for k,t in zip(NAMES,TITLES,strict=True)},
                left=[tag(t) for t in a],right=[tag(t) for t in b])


def evaluate(root,design,lock,runtime,workers):
    original=trial(root,"base","exporter/r1")
    blocks=[]
    for i,order in enumerate(SEQUENCE,1):
        def run(key):
            return get(root,key,f"block-{i:02d}-{key}",runtime)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            block=dict(zip(order,pool.map(run,order),strict=True))
        for t in block.values():
            compare_runtime(original,t)
        blocks.append(block)
        print("Checked four exporter guests",i,flush=True)
    docs={c:comparison(blocks,keys) for c,keys in ARMS.items()}
    truth=[-docs[c]["cases"][name]["change_pp"] for c in ARMS for name in NAMES]
    err=errors(ORDER,lock["selected"],truth,lock["prediction"])
    events=sum(int(t["cases"][n][f]) for b in blocks for t in b.values()
               for n in NAMES for f in ("kernel","user"))
    if len({tag(t) for b in blocks for t in b.values()})!=4*len(SEQUENCE):
        raise ValueError("duplicated collector trial")
    return dict(lock=tag(lock),measurements=docs,observed=truth,total_events=events,
                score=err,design=tag(design))


def refit(root,design,result):
    x,y,noise,_,_,_=training(root)
    w,cov=fit(x+design["inputs"],y+result["observed"],
              np.concatenate((noise,np.asarray(design["noise"])*np.sqrt(2/7))))
    return dict(result=tag(result),previous=design["prior"],observations=len(x)+len(result["observed"]),
                coefficients=rounded(w),covariance=[rounded(r) for r in cov])


def study(phase,runtime=None,workers=2,root=ROOT):
    if phase not in ("plan","references","probe","confirm","verify") or workers<1:
        raise ValueError("unknown collector phase or concurrency")
    folder=root/"logs"/LOG
    if phase=="plan" and not (root/POLICY).is_file() and folder.exists():
        raise ValueError("set the policy before the experiment")
    policy=put(root,POLICY,rule(root),phase=="plan")
    print("Collector policy",tag(policy),flush=True)
    if phase=="plan":
        return policy
    if phase=="references" and not (root/WARM).is_file() and (
            list(folder.glob("probe-*")) or list(folder.glob("block-*"))):
        raise ValueError("reference profiles must precede probe and comparison")
    controls=put(root,WARM,references(root,runtime if phase=="references" else None,workers,policy),
                 phase=="references")
    if phase=="references":
        return controls
    if not (root/PRIOR).is_file() and (phase!="probe" or list(folder.glob("probe-*"))):
        raise ValueError("choose the probe before collecting it")
    design=put(root,PRIOR,design_study(root,controls),phase=="probe")
    print("Selected",design["model"]["job"],tag(design),flush=True)
    if not (root/LOCK).is_file() and (phase!="probe" or list(folder.glob("block-*"))):
        raise ValueError("record predictions before final groups")
    lock=put(root,LOCK,observe(root,design,runtime if phase=="probe" else None),phase=="probe")
    print("Frozen scrape forecasts",tag(lock),flush=True)
    if phase=="probe":
        return lock
    result=put(root,RESULT,evaluate(root,design,lock,runtime if phase=="confirm" else None,workers),
               phase=="confirm")
    after=put(root,AFTER,refit(root,design,result),phase=="confirm")
    print("Collector scores",result["score"]["mae_pp"],"refit",after["observations"],flush=True)
    return result


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("phase",choices=("plan","references","probe","confirm","verify"))
    ap.add_argument("--runtime",type=Path)
    ap.add_argument("-j",type=int,default=2)
    args=ap.parse_args()
    if args.phase not in ("plan","verify") and not args.runtime:
        ap.error("supply the Node Exporter guest runtime")
    study(args.phase,args.runtime,args.j)
