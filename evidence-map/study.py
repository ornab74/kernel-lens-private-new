"""Evaluate learned candidate links under an equal confirmation budget."""
import argparse
import csv
import json
import platform
from pathlib import Path
import numpy as np
import scipy
import sklearn
from threadpoolctl import threadpool_limits
from learn import catalogue, fields, fit, prob_stats, KINDS
from queue_lab import (N, BRANCHES, KNOWN, FIRST_SEED, STEPS, BUDGET, make,
                       automatic, replay, comparison)
from links import fits

HERE = Path(__file__).resolve().parent
CONDITIONS = [("one",1,False),("four",4,False),("stale",1,True)]


def save_csv(path,rows):
    with path.open("w",newline="") as out:
        writer = csv.DictWriter(out,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def save_json(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n")


def interval(data):
    data = np.asarray(data)
    idx = np.random.default_rng(78).integers(0,len(data),(4000,len(data)))
    lo,hi = np.quantile(data[idx].mean(axis=1),[.025,.975])
    return dict(mean=float(data.mean()),low=float(lo),high=float(hi))


def summarize(rows):
    out={}
    for condition,_,_ in CONDITIONS:
        all_ = [r for r in rows if r['condition']==condition]
        group = {k:[r for r in all_ if r['policy']==k] for k in KINDS}
        data={}
        for k,h in group.items():
            assert [r["seed"] for r in h] == [r["seed"] for r in group["counts"]]
            scores = {f:float(np.mean([r[f] for r in h])) for f in h[0]
                      if f not in ('condition','policy','seed')}
            scores["unconfirmed_fraction_at95"] = (sum(r['unsupported'] for r in h)/
                     max(1,sum(r['proposed'] for r in h)))
            scores["supported_over_eligible"] = scores["supported"]/scores["eligible"]
            scores["paired_over_counts"] = interval([x["supported"]-y["supported"]
                                                    for x,y in zip(h,group["counts"])])
            scores["paired_over_trees"] = interval([x["supported"]-y["supported"]
                                                   for x,y in zip(h,group["trees"])])
            data[k]=scores
        out[condition]=data
    return out


def textmask(mask):
    return "".join(letter for i,letter in enumerate("ABCD") if mask&(1<<i))


def write_example(dest,q,p,profiles):
    """Operational map has no ground truth for unconfirmed branches."""
    result,trail,d = replay(q,p,details=True)
    receipts = [dict(receipt=j+1,profile=r.profile,tests=textmask(r.covers),
                     changed=textmask(r.changed),valid_until=r.expires,**profiles[r.profile])
                for j,r in enumerate(q.receipts)]
    save_json(dest/"first_queue.json",dict(summary=result,receipts=receipts,
                    trail=trail,review_requests=d["log"]))
    rows = []
    for i,g in enumerate(q.branch):
        j = int(d["parent"][i])
        confirmed = d['confirmed'][g]
        if q.local[i]:
            status="local record required"
        elif not any(q.needs[i] & r.covers == q.needs[i] for r in q.receipts):
            status="missing required test"
        elif confirmed<0:
            status="confirm profile"
        elif j<0:
            status="no complete record for profile"
        else:
            status="changed layout" if d["changed"][i] else "unchanged layout"
        rows.append(dict(case_id=i,branch_id=g,needs=textmask(q.needs[i]),
            local=int(q.local[i]),confirmed_profile=confirmed if confirmed>=0 else "",
            confirmed_at=d['confirmed_at'][g] if confirmed>=0 else "",
            receipt=j+1 if j>=0 else "",linked_at=d["linked_at"][i] if j>=0 else "",status=status))
    save_csv(dest/"first_queue_cases.csv",rows)
    assert sum(bool(r["receipt"]) for r in rows) == result["supported"]
    # A separate simulation-only truth file quantifies false suggestions.
    simulated = []
    for g in range(len(q.registry)):
        simulated.append(dict(branch_id=g,known_initially=int(q.confirmed[g]>=0),
                         predicted_profile=int(p[g].argmax()),score=float(p[g].max()),
                         actual_profile_for_evaluation=q.registry[g]))
    save_csv(dest/"first_queue_audit.csv",simulated)
    # Keep proposed values and accepted evidence in separate files. The
    # first is a planning estimate before any new inventory checks.
    soft = np.zeros((N,len(q.receipts)))
    status = np.zeros(soft.shape, dtype=np.int8)
    initial = q.confirmed[q.branch]
    final = d['confirmed'][q.branch]
    for j, r in enumerate(q.receipts):
        ok = fits(q.needs,q.local,r.covers)
        soft[:,j] = ok * np.where(initial>=0, initial==r.profile, p[q.branch,r.profile])
        status[ok & (final<0),j] = -1
        status[ok & (final==r.profile),j] = 1
    assert np.array_equal(status==1, d["parent"][:,None]==np.arange(len(q.receipts)))
    np.save(dest/"first_queue_planning.npy",soft,allow_pickle=False)
    np.save(dest/"first_queue_status.npy",status,allow_pickle=False)


def study(src,dest,runs):
    if runs<1:
        raise ValueError("Need at least one run")
    dest.mkdir(parents=True,exist_ok=False)
    x=fields(src)
    ranker=fit(x["fit"],x["cal"])
    # Only after fitting do we open the held-out checks.
    profiles = json.loads((src/"meta.json").read_text())["profiles"]
    keep = [r["split"]=="test" for r in profiles]
    tests=np.load(src/"compared.npy",allow_pickle=False)[keep]
    test_profiles = [r for r in profiles if r["split"]=="test"]
    ref = catalogue(x['test'])
    save_json(dest/"parameters.json",dict(
        versions=dict(python=platform.python_version(),numpy=np.__version__,
                      scipy=scipy.__version__,sklearn=sklearn.__version__),
        first_seed=FIRST_SEED,runs=runs,branches=BRANCHES,known=KNOWN,cases=N,
        receipt_count=STEPS,checks_per_receipt=BUDGET,temperatures=ranker.scales,
        fit_families=12,calibration_families=6,test_families=6))
    rows,flows=[],[]
    for idx in range(runs):
        seed=FIRST_SEED+idx
        q=make(seed,tests)
        missing = q.confirmed<0
        for condition,n,drift in CONDITIONS:
            history=q.history(x['test'],n,drift)
            preds=ranker.scores(history,ref,n)
            for k,p in preds.items():
                results,trail=replay(q,p)
                auto=automatic(q,p)
                assessment=prob_stats(p[missing],q.registry[missing])
                record = dict(seed=seed,condition=condition,policy=k)
                rows.append(dict(**record,**results,**auto,**assessment))
                flows.extend(dict(**record,**t) for t in trail)
                if idx==0 and condition=="one" and k=="metric":
                    write_example(dest,q,p,test_profiles)
        if (idx+1)%16==0:
            print(idx+1,"queues complete",flush=True)
    save_csv(dest/"replays.csv",rows)
    save_csv(dest/"by_receipt.csv",flows)
    out = summarize(rows)
    save_json(dest/"summary.json",out)
    for condition,vals in out.items():
        for k,s in vals.items():
            print(condition,k,{key:round(s[key],4) for key in
                ("top1","eligible","baseline","new_first","supported","proposed","unsupported","changed")})
        print(condition,"metric gain",vals["metric"]["paired_over_counts"])


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest",type=Path)
    p.add_argument("--runs",type=int,default=64)
    p.add_argument("--source",type=Path,default=HERE/"reference/observations")
    args = p.parse_args()
    with threadpool_limits(limits=1):
        study(args.source,args.dest,args.runs)
