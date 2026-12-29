# SPDX-License-Identifier: GPL-2.0-only
"""Predict a compiler entry line for a previously unlabelled (module, symbol).

A backoff model learns which position the compiler labels. File proposals
always come from the separately frozen lexical ranker. 'Other' captures
locations outside the three possible choices, including wrong files.
"""
from collections import defaultdict
from bisect import bisect_left
from dataclasses import dataclass

from neighbors import stem

CLASSES=("brace","statement","token","other")
CUTS=(4,8,12,16,24,32,48,64,96,128,192,256,512,1024)
POLICY=dict(classes=list(CLASSES),cuts=list(CUTS),equivalent_position_priority=list(CLASSES[:3]),
            smoothing=24,scale=1000000,offer=900000,minimum_support=40,
            hierarchy=["global","same lines and suffix","plus header and built-in",
                       "plus binding and size bin","plus architecture","plus spacing and short size"],
            confidence=[0,500000,750000,900000,950000,990000,999000],
            confidence_limit="Empirical estimates. Related functions and compiler changes can shift the error rate.")


@dataclass(frozen=True)
class Site:
    module:str
    name:str
    path:str
    token:int
    brace:int
    first:int
    size:int
    binding:str
    arch:str

    def __post_init__(self):
        if not (self.path and self.name and self.binding and self.size>0 and
                0<self.token<=self.brace<=self.first):
            raise ValueError("invalid source definition coordinates")

    def groups(self):
        suffix=2 if self.name.endswith(".cold") else int(stem(self.name)!=self.name)
        shape=(int(self.token==self.brace),int(self.brace==self.first),suffix)
        where=shape+(int(self.path.endswith(".h")),int(bool(self.module)))
        code=where+(self.binding,bisect_left(CUTS,self.size))
        platform=code+(self.arch,)
        detail=platform+(min(4,self.brace-self.token),min(4,self.first-self.brace),min(self.size,33))
        return ((),shape,where,code,platform,detail)

    def positions(self):
        return self.brace,self.first,self.token

    def truth(self,path,line):
        if line<=0 or not path:
            raise ValueError("no compiler label")
        if path==self.path:
            for i,p in enumerate(self.positions()):
                if line==p:
                    return i
        return 3


class Model:
    def __init__(self):
        self.hist=defaultdict(lambda:[0,0,0,0])

    def learn(self,site,path,line):
        outcome=site.truth(path,line)
        for group in site.groups():
            self.hist[group][outcome]+=1

    def project(self,site):
        return self.predict(site.groups(),site.positions())

    def predict(self,groups,positions):
        value,support=self.posterior(groups)
        # The unrepresentable class lowers confidence. It is not a line.
        # Two or three positions can share one line. Aggregate their mass
        # once and use the leftmost class name when scores tie.
        scores=[min(POLICY["scale"],sum(value[j] for j,p in enumerate(positions) if p==line))
                for line in positions]
        best=max(range(3),key=lambda i:scores[i])
        return dict(line=positions[best],kind=CLASSES[best],confidence=scores[best],
                    support=support,offer=(scores[best]>=POLICY["offer"] and support>=POLICY["minimum_support"]))

    def posterior(self,groups):
        p=[.25]*4
        support=0
        a=POLICY["smoothing"]
        for j,g in enumerate(groups):
            row=self.hist.get(g)
            if row is None:
                continue
            n=sum(row)
            if j==3:
                support=n
            p=[(count+a*x)/(n+a) for count,x in zip(row,p)]
        return [round(x*POLICY["scale"]) for x in p],support

    def dump(self):
        return [[list(group),*counts] for group,counts in sorted(self.hist.items())]

    def extend(self,delta):
        # Reconstruct every level from the most specific cells. No labels
        # produced by predict() may be used as training observations.
        block={}
        for group,*counts in delta:
            key=tuple(group)
            if (key in block or len(key) not in (0,3,5,7,8,11) or len(counts)!=4 or
                any(type(x)!=int or x<0 for x in counts) or sum(counts)==0):
                raise ValueError("invalid source-line training counts")
            block[key]=counts
        rebuilt=defaultdict(lambda:[0]*4)
        for g,row in block.items():
            if len(g)==11:
                for n in (0,3,5,7,8,11):
                    dest=rebuilt[g[:n]]
                    for i,v in enumerate(row):
                        dest[i]+=v
        if rebuilt!=block:
            raise ValueError("inconsistent source-line backoff levels")
        for k,row in block.items():
            group=self.hist[k]
            for i,v in enumerate(row):
                group[i]+=v

    @property
    def samples(self):
        return sum(self.hist.get((),()))


def tally():
    return dict(tested=0,assigned=0,file_correct=0,eligible=0,brace=0,token=0,statement=0,
                selected=0,gains=0,losses=0,offered=0,offered_exact=0,offered_file_errors=0,
                outside=0,confidence=[dict(lower=b,n=0,exact=0,score_sum=0) for b in POLICY["confidence"]])


def count(stats,site,estimate,path,line,proposed=None):
    stats["tested"]+=1
    if proposed:
        stats["assigned"]+=1
        stats["file_correct"]+=int(proposed==path)
    if site is None:
        return
    if proposed!=site.path:
        raise ValueError("inconsistent accepted file")
    stats["eligible"]+=1
    right=site.path==path
    for name,x in zip(CLASSES,site.positions()):
        stats[name]+=int(right and x==line)
    exact=right and estimate["line"]==line
    brace=right and site.brace==line
    stats["selected"]+=int(exact)
    stats["gains"]+=int(exact and not brace)
    stats["losses"]+=int(brace and not exact)
    stats["outside"]+=int(site.truth(path,line)==3)
    if estimate["offer"]:
        stats["offered"]+=1
        stats["offered_exact"]+=int(exact)
        stats["offered_file_errors"]+=int(not right)
    group=next(b for b in reversed(stats["confidence"]) if estimate["confidence"]>=b["lower"])
    group["n"]+=1
    group["exact"]+=int(exact)
    group["score_sum"]+=estimate["confidence"]
