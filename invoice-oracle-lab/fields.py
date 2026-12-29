"""Infer a conditional opacity map for a single invoice font and size.

Hypothesis language: each of 8,000 opacity values is constant or depends on
one of the six slots of the dollar amount. The learner keeps every fitting
slot. Missing slot values, disagreement or an unsupported hypothesis block
the prediction. It never reads the label or pixels of a test case.
"""
from dataclasses import dataclass
import numpy as np
from shared import DOMAINS, digits, amount_from

SIZE = 40*200


def design(totals):
    return np.array([digits(t) for t in totals],dtype=np.int16)


def fill_gaps(totals):
    """Least represented legal value in each position. Ties choose the smallest."""
    out=[]
    for values,legal in zip(design(totals).T,DOMAINS):
        freq=np.bincount(values,minlength=10)
        out.append(int(legal[freq[legal].argmin()]))
    return amount_from(out)


@dataclass
class FieldMap:
    known: np.ndarray
    valid: np.ndarray
    values: np.ndarray
    constant: np.ndarray

    @property
    def missing(self):
        return [(j+1,int(v)) for j,legal in enumerate(DOMAINS) for v in legal if not self.known[j,v]]

    @property
    def impossible(self):
        return int(np.sum(~self.valid.any(axis=0)))

    @property
    def ambiguous(self):
        return np.flatnonzero((self.valid.sum(axis=0)>1) & ~self.constant)

    def conflicts(self,total):
        ds=digits(total)
        if not self.known[np.arange(6),ds].all():
            raise ValueError("Unseen digit slot")
        options=self.values[np.arange(6),ds]
        low=np.where(self.valid,options,255).min(axis=0)
        high=np.where(self.valid,options,0).max(axis=0)
        return np.flatnonzero(low!=high)

    def infer(self,total):
        ds=digits(total)
        if not self.known[np.arange(6),ds].all():
            return None, "unseen digit in position"
        if self.impossible:
            return None, "incompatible pixel model"
        if len(self.conflicts(total)):
            return None, "disagreeing pixel models"
        options=self.values[np.arange(6),ds]
        single=np.where(self.valid,options,0).max(axis=0)
        return single.reshape(40,200), "supported"

    def explain(self,index):
        return [{"slot":int(j+1),"levels":{str(k):int(self.values[j,k,index]) for k in DOMAINS[j]
                if self.known[j,k]}} for j in np.flatnonzero(self.valid[:,index])]

    def separate(self,total):
        """Pick a one-digit change to distinguish the most ambiguous pixels."""
        if self.impossible or self.missing or not len(self.ambiguous):
            return None
        ds=list(digits(total))
        best,chosen=0,None
        for j in reversed(range(6)):
            for digit in DOMAINS[j]:
                if digit==ds[j]:
                    continue
                altered=ds.copy()
                altered[j]=int(digit)
                other=amount_from(altered)
                score=len(self.conflicts(other))
                if score>best:
                    best,chosen=score,other
        return chosen


def learn(totals,images):
    x=design(totals)
    if not len(totals) or images.dtype!=np.uint8 or images.shape!=(len(totals),40,200):
        raise ValueError("Expected an opacity plane per labeled training input")
    y=images.reshape(len(images),SIZE)
    valid=np.ones((6,SIZE),bool)
    known=np.zeros((6,10),bool)
    values=np.zeros((6,10,SIZE),np.uint8)
    for j,col in enumerate(x.T):
        for digit in np.unique(col):
            subset=y[col==digit]
            known[j,digit]=True
            values[j,digit]=subset[0]
            valid[j]&=(subset==subset[0]).all(axis=0)
    return FieldMap(known,valid,values,np.all(y==y[0],axis=0))
