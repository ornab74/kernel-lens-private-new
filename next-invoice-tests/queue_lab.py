"""A fixed workload of synthetic invoice review decisions.

There are 24 catalogue profiles in the evaluation partition. Eight bring
evidence during a staged replay of a single layout revision. Each appearance
is one step. No elapsed time per step is assumed.
"""
from dataclasses import dataclass
import numpy as np
from links import Receipt, decide, choose, counts_by_receipt, fits

N = 10_000
BRANCHES = 1000
KNOWN = 300
STEPS = 8
BUDGET = 16
FIRST_SEED = 22500
DRIFT_RATE = .20
COVERS = (7,7,7,7,1,1,3,3)
CLAIMS = [1,2,4,8,3,5,7,9,15]
P_CLAIMS = [.36,.09,.07,.08,.10,.09,.10,.07,.04]


@dataclass
class Queue:
    branch: np.ndarray
    needs: np.ndarray
    local: np.ndarray
    registry: np.ndarray
    confirmed: np.ndarray
    old: np.ndarray
    sample_ids: np.ndarray
    receipts: list

    def history(self, test, n, drift=False):
        if n not in (1,4):
            raise ValueError("Use one or four recorded inputs")
        profiles = self.old if drift else self.registry
        return test[profiles[:,None],12+self.sample_ids[:,:n]].mean(axis=1)


def make(seed, measurements):
    rng = np.random.default_rng(seed)
    k = len(measurements)
    assert k == 24 and measurements.shape[1] == 4
    size = rng.lognormal(0,.65,BRANCHES)
    branch = np.r_[np.arange(BRANCHES),rng.choice(BRANCHES,N-BRANCHES,p=size/size.sum())]
    rng.shuffle(branch)
    needs = rng.choice(CLAIMS, N, p=P_CLAIMS)
    local = np.zeros(N,bool)
    local[rng.choice(N,500,replace=False)] = True
    registry = rng.integers(k,size=BRANCHES)
    known = rng.choice(BRANCHES,KNOWN,replace=False)
    confirmed = np.full(BRANCHES,-1,int)
    confirmed[known] = registry[known]
    old = registry.copy()
    shifted = rng.choice(np.flatnonzero(confirmed<0),int((BRANCHES-KNOWN)*DRIFT_RATE),replace=False)
    old[shifted] = (registry[shifted]+rng.integers(1,k,size=len(shifted))) % k
    sample_ids = rng.random((BRANCHES,36)).argsort(axis=1)[:,:4]
    profiles = rng.choice(k,STEPS,replace=False)
    covers = rng.permutation(COVERS)
    changes = ((measurements!=0)*np.array([1,2,4,8])).sum(axis=1)
    receipts = [Receipt(int(p),int(m),int(m & changes[p]),j+1)
                for j,(p,m) in enumerate(zip(profiles,covers))]
    return Queue(branch,needs,local,registry,confirmed,old,sample_ids,receipts)


def comparison(q, manifests, tick=STEPS):
    return decide(q.branch,q.needs,q.local,manifests,q.receipts[:tick],tick)


def automatic(q,prob,threshold=.95):
    """Audit would-be links without modifying state. Never feed them to decide."""
    guess = prob.argmax(axis=1)
    confident = (q.confirmed<0) & (prob.max(axis=1)>=threshold)
    total = wrong = 0
    for r in q.receipts:
        candidates = (confident & (guess==r.profile))[q.branch] & fits(q.needs,q.local,r.covers)
        total += int(candidates.sum())
        wrong += int(np.sum(candidates & (q.registry[q.branch]!=r.profile)))
    return dict(proposed=total, unsupported=wrong)


def replay(q,prob,budget=BUDGET,details=False):
    """A launch, then a batch of meaningful confirmations per receipt.

    q.registry is hidden from the scheduler. It is consulted only on selected
    groups and for end-of-replay evaluation. q.old is never a manifest.
    """
    known = q.confirmed.copy()
    confirmed_at = np.where(known>=0,0,-1)
    linked_at = np.full(len(q.needs),-1)
    trail,log = [],[]
    for tick in range(1,STEPS+1):
        active = q.receipts[:tick]
        count = counts_by_receipt(q.branch,q.needs,q.local,len(known),active,tick)
        lookup,estimate = choose(prob,known,count,active,budget)
        prior = int(np.sum(comparison(q,known,tick)[0]>=0))
        known[lookup] = q.registry[lookup]
        confirmed_at[lookup] = tick
        parent,changed = comparison(q,known,tick)
        linked_at[(parent>=0)&(linked_at<0)] = tick
        after = int(np.sum(parent>=0))
        trail.append({"tick":tick,"records":len(active),"checks":len(lookup),
                      "before_checks":prior,"supported":after,"new_from_checks":after-prior,
                      "layout_changed":int(changed.sum())})
        if details:
            log.append({"tick":tick,"profile":active[-1].profile,"tests":active[-1].covers,
                        "branches":lookup.tolist(),"scores":estimate.tolist()})
    truth,verdicts = comparison(q,q.registry)
    assert np.all((parent<0) | (parent==truth))
    assert np.all((parent<0) | (changed==verdicts))
    assert not np.any((parent>=0)&q.local)
    assert (confirmed_at>0).sum() == sum(row['checks'] for row in trail)
    eligible = int((truth>=0).sum())
    baseline = int((comparison(q,q.confirmed)[0]>=0).sum())
    stats = dict(eligible=eligible,baseline=baseline,supported=trail[-1]['supported'],
                 added=trail[-1]['supported']-baseline,waiting=N-trail[-1]['supported'],
                 first=trail[0]['supported'],new_first=trail[0]['new_from_checks'],
                 changed=trail[-1]['layout_changed'],checks=sum(row['checks'] for row in trail),
                 area=sum(row['supported'] for row in trail))
    if details:
        return stats,trail,dict(log=log,confirmed=known,confirmed_at=confirmed_at,
                                linked_at=linked_at,parent=parent,changed=changed)
    return stats,trail
