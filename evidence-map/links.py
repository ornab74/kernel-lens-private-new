"""The only part of the invoice replay that can accept an evidence link.

A report asks for a complete comparison on a nonempty set of amounts.
Every shared record is for ONE known font and size with a named test scope.
This example assumes a trusted registry and a trustworthy test runner.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

# The build pair, library environment, comparator and review policy are fixed.
# Time counts result arrivals. Validity is exclusive of the expiry instant.
SCOPE = ("original144", "revision112", "fixture-runtime", "alpha-equality-v1", "policy-1")


@dataclass(frozen=True)
class Receipt:
    profile: int
    covers: int
    changed: int
    issued: int
    expires: int = 9
    trusted: bool = True
    disputed: bool = False
    scope: tuple = SCOPE

    def valid(self, tick):
        return (self.trusted and not self.disputed and self.scope==SCOPE
                and self.issued <= tick < self.expires and 0 <= self.profile < 24
                and 0 < self.covers < 16 and self.changed >= 0
                and (self.changed & ~self.covers)==0)


def fits(needs, local, covers):
    """Directional inclusion. A case with a local-only condition stays open."""
    return (~np.asarray(local,dtype=bool) & (needs>0) & (needs<16)
            & ((needs & covers)==needs))


def decide(branch, needs, local, confirmed, receipts, tick):
    """Recompute the positive entries of A from currently valid records only.

    -1 means no complete verified link. It never means cleared. The caller
    passes current manifests only, representing missing or expired ones by -1.
    Multiple partially covering records are not combined in this fixture.
    """
    if len({r.profile for r in receipts}) != len(receipts):
        raise ValueError("Conflicting or repeated profile, reconcile before reuse")
    manifest = confirmed[branch]
    parent = np.full(len(branch),-1,int)
    changed = np.zeros(len(branch),bool)
    for j,rec in enumerate(receipts):
        if not rec.valid(tick):
            continue
        use = (manifest==rec.profile) & fits(needs,local,rec.covers)
        parent[use] = j
        changed[use] = ((needs[use] & rec.changed)!=0)
    return parent,changed


def counts_by_receipt(branch, needs, local, groups, receipts, tick):
    """Only facts already received are eligible for the lookup queue."""
    counts = np.zeros((groups,len(receipts)))
    for j,r in enumerate(receipts):
        if r.valid(tick):
            ok = fits(needs, local, r.covers)
            counts[:,j] = np.bincount(branch[ok],minlength=groups)
    return counts


def choose(prob, confirmed, counts, receipts, budget):
    """An inventory request confirms a branch for all its cases.

    Profile columns are mutually exclusive. Adding expected gains is valid
    here because a case can use at most one of these records. The same rule
    is not valid for two records covering the same case at the same time.
    """
    if len({r.profile for r in receipts}) != len(receipts):
        raise ValueError("Repeated profile would overcount a branch")
    if not (np.isfinite(prob).all() and np.all(prob >= 0) and np.allclose(prob.sum(axis=1),1)):
        raise ValueError("Need a probability distribution per branch")
    if budget<0 or int(budget)!=budget:
        raise ValueError("Expected nonnegative integer budget")
    if counts.shape != (len(confirmed),len(receipts)) or prob.shape[0]!=len(confirmed):
        raise ValueError("Mismatched shape")
    if not (np.all(np.isfinite(counts)) and np.all(counts>=0)):
        raise ValueError("Invalid case counts")
    candidates = np.array([r.profile for r in receipts],int)
    if len(candidates) == 0:
        return np.array([],int),np.array([],float)
    if np.any((candidates<0)|(candidates>=prob.shape[1])):
        raise ValueError("Profile absent from catalogue")
    scores = (prob[:,candidates]*counts).sum(axis=1)
    # Allow an inventory lookup when softmax rounds an available score to zero.
    # It never makes an already confirmed or a structurally ineligible row a candidate.
    scores = np.where((confirmed<0) & (counts.sum(axis=1)>0),scores,-1.)
    order = np.argsort(-scores,kind="stable")
    take = order[scores[order]>=0][:int(budget)]
    return take,scores[take]
