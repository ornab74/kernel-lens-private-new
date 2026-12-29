"""Exact finite planning for the four ordinary invoice comparisons A–D.

No renderer is invoked. A profile is a fixed font family and pixel size.
A complete receipt must cover every requested amount at one profile. No
recommendation or predicted match is itself a verified receipt.
"""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np

NAMES = "ABCD"
BITS = np.arange(16,dtype=int)
# row r is satisfied by column s exactly when r is a nonempty subset of s.
INCLUDED = ((BITS[:,None] & BITS[None,:])==BITS[:,None]) & (BITS[:,None]>0)
MODES = ("fresh","extend","launch")


def letters(mask):
    return "".join(c for i,c in enumerate(NAMES) if int(mask) & (1 << i))


def current_masks(records, tick=8, size=24):
    """Only one active record per profile. Ignore expired/untrusted records."""
    out = np.zeros(size,int)
    seen = set()
    for r in records:
        if r.issued>tick:
            continue
        if r.profile in seen:
            raise ValueError("Duplicate profile requires reconciliation")
        seen.add(r.profile)
        if r.valid(tick):
            out[r.profile]=r.covers
    return out


def demand(branch, needs, local, confirmed, scores=None, size=24):
    """Counts by profile and required subset, without looking up hidden IDs.

    An absent manifest contributes no confirmed demand. If the caller passes
    scores, it contributes expected planning demand over profiles instead.
    A local-only case cannot use these central comparisons.
    """
    branch, needs, local, confirmed = map(np.asarray,(branch,needs,local,confirmed))
    if (branch.ndim!=1 or branch.shape!=needs.shape or local.shape!=needs.shape
            or confirmed.ndim!=1 or not all(np.issubdtype(x.dtype,np.integer)
                                    for x in (branch,needs,confirmed))
            or not np.isin(local,[0,1]).all() or np.any((branch<0)|(branch>=len(confirmed)))
            or np.any((needs<1)|(needs>15)) or np.any((confirmed< -1)|(confirmed>=size))):
        raise ValueError("Invalid synthetic scope or masks")
    active=~local.astype(bool)
    hist=np.zeros((len(confirmed),16),int)
    np.add.at(hist,(branch[active],needs[active]),1)
    known=confirmed>=0
    rows=np.zeros((size,16),int)
    np.add.at(rows,confirmed[known],hist[known])
    if scores is not None:
        p=np.asarray(scores,float)
        if (p.shape!=(len(hist),size) or not np.all((p>=0)&(p<=1))
                or not np.allclose(p.sum(axis=1),1.)):
            raise ValueError("Each branch must have a distribution over invoice profiles")
        return rows+p[~known].T@hist[~known]
    return rows


@dataclass(frozen=True)
class Plan:
    value: float
    cost: int
    actions: tuple   # (profile, resulting mask), excluding unchanged profiles


def charge(old,target,mode):
    """A target is a full resulting mask, never a partial duplicate record."""
    old, target = int(old),int(target)
    if not (mode in MODES and 0<=old<=15 and 0<=target<=15 and (target&old)==old):
        raise ValueError("Bad policy or non-monotone scope")
    if old==target:
        return 0
    if mode=="launch":
        return 1
    if mode=="fresh":
        return target.bit_count()
    return (target ^ old).bit_count()


def prefer(a,b):
    """Higher value, then fewer units, then fewer changed profiles."""
    if b is None:
        return True
    if abs(a.value-b.value)>1e-9:
        return a.value>b.value
    return (a.cost,len(a.actions),a.actions)<(b.cost,len(b.actions),b.actions)


def optimize(hist,existing,mode="fresh"):
    """Maximum complete NEW cases at every budget, via multiple-choice DP.

    Within each profile choose at most one replacement suite. No old scope is
    lost. For each spend, keep only its best value. A final prefix maximum
    converts exact-spend bins into at-most budgets. Plans for adjacent budgets
    are independent optima and need not be nested.
    """
    hist,existing=np.asarray(hist),np.asarray(existing)
    if (existing.ndim!=1 or hist.shape!=(len(existing),16)
            or not np.issubdtype(existing.dtype,np.integer)
            or not np.isin(existing,BITS).all() or not (np.isfinite(hist)&(hist>=0)).all()
            or np.any(hist[:,0]!=0) or mode not in MODES):
        raise ValueError("Invalid profile demand or starting records")
    values=hist@INCLUDED
    states={0:Plan(0.,0,())}
    cap=0
    for h,e in enumerate(existing):
        e=int(e)
        cap+=charge(e,15,mode)
        best={}
        for t in range(16):
            if (t&e)!=e or (mode=="launch" and t!=e and t!=15):
                continue
            price=charge(e,t,mode)
            gain=float(values[h,t]-values[h,e])
            if gain<=1e-9:
                continue
            if price not in best or best[price][1]<gain:
                best[price]=(t,gain)
        new=states.copy() # doing nothing remains an option
        for price,(t,gain) in best.items():
            for k,plan in states.items():
                a=Plan(plan.value+gain,k+price,plan.actions+((h,t),))
                if prefer(a,new.get(k+price)):
                    new[k+price]=a
        states=new
    ans=[]
    prev=states[0]
    for b in range(cap+1):
        if b in states and prefer(states[b],prev):
            prev=states[b]
        ans.append(prev)
    return ans


def apply_plan(existing,plan,mode):
    """The intended scope, conditional on all selected results being valid."""
    out=np.array(existing,dtype=int,copy=True)
    seen=set()
    spent=0
    for h,t in plan.actions:
        if not 0<=h<len(out) or h in seen or out[h]==t:
            raise ValueError("Malformed invoice plan")
        spent+=charge(out[h],t,mode)
        out[h]=t
        seen.add(h)
    if spent!=plan.cost:
        raise ValueError("Cost mismatch")
    return out


def score_plan(hist,existing,plan,mode):
    end=apply_plan(existing,plan,mode)
    vals=hist@INCLUDED
    h=np.arange(len(hist))
    return float(np.sum(vals[h,end]-vals[h,existing]))


def satisfied(branch,needs,local,confirmed,active):
    prof=confirmed[branch]
    cover=active[np.maximum(prof,0)]
    return (~local & (prof>=0) & (needs>0) & ((needs&cover)==needs))


def first_budget(curve, target):
    if target<0:
        raise ValueError("Negative target")
    return next((p for p in curve if p.value+1e-9>=target),None)


@dataclass(frozen=True)
class Joint:
    plan: Plan           # count among already confirmed branches
    lookups: tuple       # selected branch IDs
    forecast: float      # predicted total gain, including the inventory checks


def joint_one(branch,needs,local,confirmed,existing,prob,lookups,mode="fresh",test=True,allowed=None):
    """Optimize ONE optional comparison or ONE whole launch and k lookups.

    Enumerate every allowed action including no new execution. For each
    action, branch confirmations have disjoint gains. The top k nonnegative
    expected values therefore maximize the estimated one-step objective.
    The inventory order is computed before any hidden ID is revealed.
    """
    size=len(existing)
    if (not isinstance(lookups,(int,np.integer)) or lookups<0 or mode not in MODES):
        raise ValueError("Invalid budget or mode")
    # triggers validation on all inputs, including probabilities
    demand(branch,needs,local,confirmed,prob,size)
    known=demand(branch,needs,local,confirmed,None,size)@INCLUDED
    count=np.zeros((len(confirmed),16),int)
    np.add.at(count,(branch[~local],needs[~local]),1)
    mask=(confirmed<0)&(count.sum(axis=1)>0)
    if allowed is not None:
        allowed=np.asarray(allowed)
        if allowed.shape!=mask.shape or allowed.dtype!=bool:
            raise ValueError("The lookup eligibility flag must be Boolean per branch")
        mask &= allowed
    scope=count@INCLUDED
    benefit=(prob*scope[:,existing]).sum(axis=1)
    best=None
    options=[(None,None)]
    if test:
        for h,e in enumerate(existing):
            for t in range(1,16):
                if (t&e)!=e or (mode=="launch" and t!=15):
                    continue
                if charge(e,t,mode)==1:
                    options.append((h,t))
    for h,t in options:
        if h is None:
            plan=Plan(0.,0,())
            value=benefit
        else:
            old=existing[h]
            plan=Plan(float(known[h,t]-known[h,old]),1,((h,t),))
            value=benefit+prob[:,h]*(scope[:,t]-scope[:,old])
        usable=np.flatnonzero(mask)
        order=usable[np.argsort(-value[usable],kind="stable")[:lookups]]
        total=float(plan.value+value[order].sum())
        if best is None or total>best.forecast+1e-9:
            best=Joint(plan,tuple(map(int,order)),total)
    return best
