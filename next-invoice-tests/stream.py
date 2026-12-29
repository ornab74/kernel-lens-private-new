"""A renewal scenario for the same synthetic invoice revision.

All eight old receipts expire on the next arrival. Replacement receipts for
this scenario are valid through the new review window. One full batch per
profile. Every batch permits 16 confirmations. No live tests or wall clock.
"""
from pathlib import Path
import argparse
import numpy as np
from threadpoolctl import threadpool_limits

from offline import (ranker, recover, previous, profiles, save_json, save_csv,
                     FIRST_SEED)
from optimizer import joint_one, satisfied, apply_plan

SLOTS=16
POLICIES=("myopic","size_first","reserved","original_waiting")


def top_indices(s):
    counts=np.bincount(s.branch[~s.local],minlength=len(s.known))
    unconfirmed=s.outstanding()
    ids=unconfirmed[np.argsort(-counts[unconfirmed],kind="stable")]
    return ids,counts


def run_window(s,registry,policy="reserved",slots=SLOTS,detail=False):
    """Choose one fresh suite per profile and no superfluous executions.

    The reserved strategy limits queries to a set of branches that maximizes
    terminal coverage. It replans their order using only observations to date.
    """
    if policy not in POLICIES or not isinstance(slots,int) or slots<0:
        raise ValueError("Invalid policy or slots")
    ids,size=top_indices(s)
    limit=len(s.evidence)*slots
    pool=np.zeros(len(s.known),bool)
    pool[ids[:limit]]=True
    upper=int(size[s.known>=0].sum()+size[pool].sum())
    prior=s.ready()
    # Priority variant: give previously supported reports zero planning
    # weight. Still track their renewal separately in the audit below.
    omit=(s.local | prior) if policy=="original_waiting" else s.local
    h=s.known.copy()
    new=np.zeros_like(s.evidence)  # no inherited credit after the expiry
    available=np.zeros(len(s.needs),bool)
    unknown_first=np.full(len(h),-1)
    unknown_first[h>=0]=0
    trail=[]
    names=profiles() if detail else None
    prob=np.full_like(s.prob,1./len(new)) if policy=="size_first" else s.prob
    for t in range(1,len(new)+1):
        # For a fixed plan to cover all profiles, the largest missing branches
        # maximize total verified cases after the final inventory budget.
        allowed=None if policy=="myopic" else pool
        pick=joint_one(s.branch,s.needs,omit,h,new,prob,slots,"launch",True,allowed)
        if len(pick.plan.actions)!=1:
            raise AssertionError("Expected one useful profile at each arrival")
        profile=pick.plan.actions[0][0]
        assert new[profile]==0
        new=apply_plan(new,pick.plan,"launch")
        requested=np.array(pick.lookups,dtype=int)
        assert (h[requested]<0).all()
        h[requested]=registry[requested]
        unknown_first[requested]=t
        # A projection contingent on the planned record arriving conclusive.
        # Measured comparisons in the held-out fixture are all conclusive.
        updated=satisfied(s.branch,s.needs,s.local,h,new)
        assert np.all(~available|updated)
        record=dict(step=t,profile=profile,gain=int((updated & ~available).sum()),
                    supported=int(updated.sum()),original_remainder_answered=int((updated & ~prior).sum()),
                    previous_reconfirmed=int((updated & prior).sum()),open=int((~updated).sum()),
                    inventory_checks=len(requested))
        if detail:
            record.update(names[profile],branch_ids=" ".join(map(str,requested)))
        available=updated
        trail.append(record)
    assert np.all(new==15)
    assert not (available&s.local).any()
    if policy!="myopic":
        assert int(available.sum())==upper
    missing=ids[h[ids]<0]
    needed=int(size[missing].sum())
    assert needed==int((~available & ~s.local).sum())
    assert not (prior&~available).any()
    final=dict(fully_known=int((~s.local).sum()),terminal_bound=upper,
               before_refresh=int(prior.sum()),restored_initial=int((available&prior).sum()),
               arrival1=trail[0]["supported"],arrival4=trail[3]["supported"],
               arrival8=trail[7]["supported"],arrival16=trail[15]["supported"],
               progress1=trail[0]["original_remainder_answered"],
               progress4=trail[3]["original_remainder_answered"],
               progress8=trail[7]["original_remainder_answered"],
               progress16=trail[15]["original_remainder_answered"],
               terminal=int(available.sum()),answered_of_original_waiting=int((available&~prior).sum()),
               inventory_blocked=needed,local=int(s.local.sum()),open=int((~available).sum()),
               inventory_needed=len(missing),queries=int((unknown_first>0).sum()),
               batches_after=int(np.ceil(len(missing)/slots)) if slots else None,
               area=sum(rec["supported"] for rec in trail))
    if detail:
        # Simulate remaining metadata confirmations only, assuming the new
        # receipts have not expired. All required comparisons are present.
        extra=[]
        for index,g in enumerate(missing):
            h[g]=registry[g]
            extra.append(dict(rank=index+1,branch_id=int(g),newly_supported=int(size[g]),
                              group_of_16=1+index//16))
        assert np.array_equal(satisfied(s.branch,s.needs,s.local,h,new),~s.local)
        return final,trail,extra
    return final


def main(folder,runs):
    if not 1<=runs<=64:
        raise ValueError("Invalid runs")
    folder.mkdir(parents=True,exist_ok=False)
    fitted=ranker()
    previous_rows=previous()
    totals=[]
    for i in range(runs):
        seed=FIRST_SEED+i
        s,registry=recover(seed,fitted,previous_rows[seed])
        for policy in POLICIES:
            if i==0:
                result,steps,extra=run_window(s,registry,policy,detail=True)
                save_csv(folder/(policy+"_steps.csv"),steps)
                if policy=="original_waiting":
                    save_csv(folder/"additional_lookups.csv",extra)
            else:
                result=run_window(s,registry,policy)
            totals.append(dict(seed=seed,policy=policy,**result))
        if (i+1)%16==0:
            print(i+1,"replays",flush=True)
    stats={}
    for policy in POLICIES:
        cases=[x for x in totals if x["policy"]==policy]
        stats[policy]={k:float(np.mean([r[k] for r in cases])) for k in cases[0]
                       if k not in ("seed","policy")}
        print(policy,stats[policy])
    save_csv(folder/"renewal.csv",totals)
    save_json(folder/"renewal.json",dict(mean=stats,first=totals[:len(POLICIES)]))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--runs",type=int,default=64)
    args=parser.parse_args()
    with threadpool_limits(limits=1):
        main(args.destination,args.runs)
