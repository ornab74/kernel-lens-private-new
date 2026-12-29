"""Recover the previous invoice queues without executing either renderer.

The earlier experimental measurements are read as a retrospective audit only.
Current inventory is simulated by the same seeded register as in study 3.
"""
from pathlib import Path
from dataclasses import dataclass
import csv
import json
import numpy as np

from queue_lab import FIRST_SEED, STEPS, make, replay
from learn import fields, catalogue, fit
from optimizer import current_masks, demand, satisfied, letters

HERE = Path(__file__).resolve().parent
DATA = HERE/"inputs"
OLD = DATA/"previous"
OBS = DATA/"observations"


def read(path):
    return json.loads(Path(path).read_text())


def csv_rows(path):
    with Path(path).open(newline="") as f:
        return list(csv.DictReader(f))


def save_csv(path,rows):
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def save_json(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n")


def profiles():
    return [dict(family=p["family"],px=p["px"]) for p in read(OBS/"meta.json")["profiles"]
            if p["split"]=="test"]


def held_out():
    """Withheld comparison results, never used by the optimizer."""
    which=[p["split"]=="test" for p in read(OBS/"meta.json")["profiles"]]
    return np.load(OBS/"compared.npy",allow_pickle=False)[which]


def previous():
    return {int(r["seed"]):r for r in csv_rows(OLD/"replays.csv")
            if r["condition"]=="one" and r["policy"]=="metric"}


def ranker():
    x=fields(OBS)
    return fit(x["fit"],x["cal"]),x["test"],catalogue(x["test"])


@dataclass
class Snapshot:
    # The only data required to plan before lookups. No true profile or future outcome.
    branch: np.ndarray
    needs: np.ndarray
    local: np.ndarray
    known: np.ndarray
    evidence: np.ndarray
    prob: np.ndarray

    def ready(self, known=None):
        return satisfied(self.branch,self.needs,self.local,
                         self.known if known is None else known,self.evidence)

    def histogram(self, known=None, forecast=False):
        return demand(self.branch,self.needs,self.local,self.known if known is None else known,
                      self.prob if forecast else None)

    def outstanding(self):
        return np.flatnonzero((self.known<0)&
              (np.bincount(self.branch[~self.local],minlength=len(self.known))>0))


def check_first(q,s):
    first=read(OLD/"first_queue.json")
    rows=csv_rows(OLD/"first_queue_cases.csv")
    assert len(rows)==len(q.branch)
    assert [(r.profile,letters(r.covers)) for r in q.receipts]==[
        (r["profile"],r["tests"]) for r in first["receipts"]]
    ok=s.ready()
    for i,r in enumerate(rows):
        assert int(r["case_id"])==i and int(r["branch_id"])==q.branch[i]
        assert int(r["local"])==q.local[i] and r["needs"]==letters(q.needs[i])
        assert int(r["confirmed_profile"] or -1)==s.known[q.branch[i]]
        assert bool(r["receipt"])==ok[i]


def recover(seed, fitted, refrow):
    # Substitute zeros for ALL layout verdicts. The prior lookup algorithm
    # did not use verdicts for selection, only profile and completed scope.
    # The synthetic environment alone supplies the hidden registry.
    q=make(seed,np.zeros((24,4),int))
    model,test,ref=fitted
    prob=model.metric_only(q.history(test,1),ref,1)
    stats,_,d=replay(q,prob,details=True)
    for key in ("waiting","supported","baseline","eligible","checks"):
        assert stats[key]==int(refrow[key]),(seed,key)
    s=Snapshot(q.branch,q.needs,q.local,d["confirmed"],current_masks(q.receipts),prob)
    assert int(s.ready().sum())==int(refrow['supported'])
    if seed==FIRST_SEED:
        check_first(q,s)
    return s, q.registry


def lookup_order(s):
    """All missing nonlocal profiles, sorted for expected existing-record gain.

    Score only the eight currently usable records. Break ties by branch ID.
    All lookups are independent of any *new* test verdict.
    """
    unconfirmed=s.outstanding()
    n=len(s.known)
    income=np.zeros(n)
    for h,m in enumerate(s.evidence):
        if not m: continue
        ok=(~s.local)&((s.needs&m)==s.needs)
        income+=np.bincount(s.branch[ok],minlength=n)*s.prob[:,h]
    return unconfirmed[np.argsort(-income[unconfirmed],kind="stable")],income


def fetch(s,registry,indices):
    """Simulation boundary. Reveal only the branches actually requested."""
    k=s.known.copy()
    ids=np.asarray(indices,int)
    if not np.isin(ids,s.outstanding()).all() or len(np.unique(ids))!=len(ids):
        raise ValueError("Invalid, unnecessary or repeated lookup")
    k[ids]=registry[ids]
    return k
