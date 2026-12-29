"""Continue all 64 earlier invoice queues with execution-aware planning.

Uses measured data already held in this offline study. No renderer, network
client, live software under review or production decision is involved.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import math
import numpy as np
from threadpoolctl import threadpool_limits

from offline import (previous, ranker, recover, lookup_order, fetch, profiles,
                     held_out, save_csv, save_json, FIRST_SEED, read, OBS)
from optimizer import (MODES, INCLUDED, letters, optimize, score_plan, apply_plan,
                       joint_one, first_budget, satisfied)

TYPES=(("inventory","fresh",False),("single","fresh",True),
       ("suite","launch",True),("extend_single","extend",True))


def caption(h):
    profile=profiles()[h]
    return f'{profile["family"]} {profile["px"]} px'


def targets(plan,existing,mode):
    parts=[]
    for h,t in plan.actions:
        run=t^int(existing[h]) if mode=="extend" else t
        parts.append(f'{caption(h)} [{letters(run)}]')
    return ' | '.join(parts)


def decision(s,registry,limit,mode,test,prob=None):
    if prob is None:
        prob=s.prob
    # The choice is made before any call to fetch and without test outcomes.
    pick=joint_one(s.branch,s.needs,s.local,s.known,s.evidence,prob,limit,mode,test)
    known=fetch(s,registry,pick.lookups)
    old=s.ready()
    now=s.ready(known)
    plan=pick.plan
    active=apply_plan(s.evidence,plan,mode)
    new=satisfied(s.branch,s.needs,s.local,known,active)
    assert np.all(~old|now) and np.all(~now|new)
    gain=int((new & ~now).sum())
    assert gain==score_plan(s.histogram(known),s.evidence,plan,mode)
    rec=dict(lookups=len(pick.lookups),scope=targets(plan,s.evidence,mode),
             forecast=round(pick.forecast,6),already_confirmed=int(plan.value),
             existing=int((now&~old).sum()),from_test=gain,
             additional=int(new.sum()-old.sum()),open_after=int((~new).sum()))
    return rec, dict(choices=list(pick.lookups),parent=plan.actions,first=old,
                     after_inventory=now,after_action=new,manifest=known)


def run_case(seed,row,fitted,folder,first=False):
    s,registry=recover(seed,fitted,row)
    order,est=lookup_order(s)
    prior=s.ready()
    info={}
    details={}
    for label,mode,test in TYPES:
        ans,details[label]=decision(s,registry,16,mode,test)
        uniform,_=decision(s,registry,16,mode,test,np.ones_like(s.prob)/24)
        if first:
            info[label]=dict(**ans,branches=details[label]["choices"])
        details[label]["record"]=ans
        details[label]["uniform"]=uniform
    # Fixed-budget plans are chosen from confirmed or estimated counts only.
    known_hist=s.histogram()
    soft_hist=s.histogram(forecast=True)
    known_curves={m:optimize(known_hist,s.evidence,m) for m in MODES}
    soft_curve=optimize(soft_hist,s.evidence)
    # Full inventory scenario. Only now reveal all relevant remaining branches.
    known=fetch(s,registry,order)
    base=s.ready(known)
    hist=s.histogram(known)
    assert np.all((known[s.branch]>=0)|s.local)
    rem=~base & ~s.local
    assert int(base.sum())==int(row['eligible'])
    curves={m:optimize(hist,s.evidence,m) for m in MODES}
    blocked=int(s.local.sum())
    additional=int(rem.sum())
    assert int((~prior).sum())==int((base&~prior).sum())+additional+blocked
    out=dict(seed=seed,open=int((~prior).sum()),inventory_lookups=len(order),
             recoverable=int((base & ~prior).sum()),shared_remaining=additional,local=blocked,
             independent_comparisons=sum(int(x).bit_count() for x in s.needs[rem]),
             available_comparisons=sum(int(m).bit_count() for m in s.evidence),
             profiles_needing_all_four=int((hist[:,15]>0).sum()))
    for mode in MODES:
        end=curves[mode][-1]
        assert end.value==additional
        out[mode+"_min"]=end.cost
        out[mode+"_first"]=int(curves[mode][1].value)
        out[mode+"_first_now"]=int(known_curves[mode][1].value)
        for t in (50,75,90,95):
            out[mode+f"_at{t}"]=first_budget(curves[mode],math.ceil(t*additional/100)).cost
    for b in (1,4,8,16,32):
        out[f"dp_{b}"]=int(curves['fresh'][b].value)
        out[f"forecast_choice_{b}"]=int(score_plan(hist,s.evidence,soft_curve[b],"fresh"))
        out[f"known_choice_{b}"]=int(score_plan(hist,s.evidence,known_curves["fresh"][b],"fresh"))
    for label,d in details.items():
        out[f"{label}_actual"]=d["record"]["additional"]
        out[f"{label}_expected"]=d["record"]["forecast"]
        out[f"{label}_uniform"]=d["uniform"]["additional"]
    # Audit the full-coverage lower bound separately from the optimizer.
    # A nonempty set of required amounts outside current scope implies a job.
    # A fresh replacement must preserve the old scope, plus all missing amounts.
    union=np.array([np.bitwise_or.reduce(np.flatnonzero(c),initial=0) for c in hist])
    missing=(union&~s.evidence)
    strict_lb=sum(int(u|e).bit_count() for u,e,m in zip(union,s.evidence,missing) if m)
    assert strict_lb==out['fresh_min']
    assert sum(int(m).bit_count() for m in missing)==out["extend_min"]
    assert int((missing!=0).sum())==out["launch_min"]
    if first:
        export(folder,s,registry,order,est,known,hist,base,prior,rem,details,info,
               curves,known_curves,soft_curve,out)
    return out


def export(folder,s,registry,order,est,known,hist,base,prior,rem,details,info,
           curves,known_curves,soft_curve,out):
    # Log an alternative grid of exact budget points, not one irreversible sequence.
    frontier=[]
    stages=[("as_saved",known_curves),("confirmed",curves)]
    for name,lookup in stages:
        for mode in MODES:
            restored=int(base.sum()-prior.sum()) if name=="confirmed" else 0
            for budget,p in enumerate(lookup[mode]):
                frontier.append(dict(inventory=name,policy=mode,budget=budget,spent=p.cost,
                        groups=len(p.actions),restored_by_inventory=restored,from_tests=int(p.value),
                        new_total=restored+int(p.value),open_after=out['open']-restored-int(p.value),
                        separate_optimum=targets(p,s.evidence,mode)))
    save_csv(folder/"budget_frontier.csv",frontier)
    partial=[]
    for n in (0,16,32,64,128,256,len(order)):
        k=fetch(s,registry,order[:n])
        h=s.histogram(k)
        available=int(s.ready(k).sum()-prior.sum())
        for mode in MODES:
            curve=optimize(h,s.evidence,mode)
            partial.append(dict(lookups=n,restored=available,policy=mode,
                     best_single_unit=targets(curve[1],s.evidence,mode),
                     one_unit_gain=int(curve[1].value),reachable_with_more_tests=int(curve[-1].value)))
    save_csv(folder/"inventory_path.csv",partial)
    # Full-batch schedule. Each profile is independent, so sorting the gains
    # gives one nested plan which is optimal under EVERY launch budget.
    profile_list=profiles()
    launch=[]
    for h,t in curves["launch"][-1].actions:
        mask=int(s.evidence[h])
        gain=int((rem & (known[s.branch]==h)).sum())
        launch.append(dict(profile=h,**profile_list[h],available=letters(mask),fresh=letters(t),
                     if_extendible=letters(t^mask),cases_needing_all_four=int(hist[h,15]),gain=gain))
    launch.sort(key=lambda r:(-r['gain'],r['profile']))
    seq={r['profile']:idx for idx,r in enumerate(launch,1)}
    running=0
    for j,a in enumerate(launch,1):
        running+=a['gain']
        assert running==curves['launch'][j].value
        a.update(rank=j,cumulative_test_gain=running,open_after=out["open"]-out["recoverable"]-running)
    save_csv(folder/"suite_order.csv",[dict(rank=a['rank'],**{k:v for k,v in a.items() if k!='rank'})
                                        for a in launch])
    # Audit outcomes only after every plan and budget point has been chosen.
    counts=held_out()
    diffs=((counts>0)*np.array([1,2,4,8])).sum(axis=1)
    promoted=[]
    totals={}
    for label in ("inventory","single","suite"):
        d=details[label]
        mask=d['after_action'] & ~prior
        assert np.all(d["manifest"][s.branch[mask]]==registry[s.branch[mask]])
        totals[label]=int(np.count_nonzero(mask & ((diffs[registry[s.branch]] & s.needs)!=0)))
    for i in np.flatnonzero(~prior):
        h=known[s.branch[i]]
        label="local evidence" if s.local[i] else ("reuse" if base[i] else "shared test")
        def next_step(key):
            d=details[key]
            if d["after_inventory"][i]: return "existing"
            if d["after_action"][i]: return "test"
            return ""
        promoted.append(dict(case_id=int(i),branch_id=int(s.branch[i]),needs=letters(s.needs[i]),
            path=label,confirmed_profile_after_lookup=int(h) if h>=0 and not s.local[i] else '',
            suite_rank=seq[h] if rem[i] else '',inventory16=next_step("inventory"),
            single16=next_step("single"),suite16=next_step("suite"),
            audit_layout_only="" if s.local[i] else ("changed" if diffs[h]&s.needs[i] else "same")))
    save_csv(folder/"remaining_cases.csv",promoted)
    # If records expire they contribute no coverage to a new snapshot.
    ex=np.zeros_like(s.evidence)
    info["expired_sensitivity"]=dict(coverage_before_retesting=0,
        to_reestablish_every_shareable_case=int(optimize(hist,ex)[-1].value),
        fresh_comparisons=int(optimize(hist,ex)[-1].cost),
        launches=int(optimize(hist,ex,"launch")[-1].cost))
    info["alternatives"]={}
    for mode in MODES:
        info['alternatives'][mode]={}
        for name,plans in stages:
            p=plans[mode][1]
            info["alternatives"][mode][name]=dict(comparison=targets(p,s.evidence,mode),gain=int(p.value))
    info['first_forecast_all_lookups']=dict(decision=targets(soft_curve[1],s.evidence,"fresh"),
          forecast=soft_curve[1].value,after_lookup=score_plan(hist,s.evidence,soft_curve[1],"fresh"))
    info['audit_layout_changed']=totals
    info['amounts']=read(OBS/"meta.json")["held_out_amounts"]
    info['entry']=out
    save_json(folder/"example.json",info)


def evaluate(dest,runs):
    if not 1<=runs<=64:
        raise ValueError("Choose 1 to 64 archived queues")
    dest.mkdir(parents=True,exist_ok=False)
    before=previous()
    fitted=ranker()
    rows=[]
    for i in range(runs):
        seed=FIRST_SEED+i
        rows.append(run_case(seed,before[seed],fitted,dest,first=(i==0)))
        if (i+1)%16==0:
            print(i+1,"prior queues reproduced",flush=True)
    save_csv(dest/"paired_queues.csv",rows)
    means={k:float(np.mean([r[k] for r in rows])) for k in rows[0] if k!="seed"}
    summary=dict(queues=runs,means=means,minimums={k:float(min(r[k] for r in rows)) for k in
                  ["fresh_min","extend_min","launch_min","profiles_needing_all_four"]})
    save_json(dest/"summary.json",summary)
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--runs",type=int,default=64)
    args=parser.parse_args()
    with threadpool_limits(limits=1):
        evaluate(args.destination,args.runs)
