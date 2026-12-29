#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Choose one of several old entry locations using only earlier verified labels."""
from collections import Counter, namedtuple
from difflib import SequenceMatcher
from itertools import groupby
import numpy as np

REG=4.
TERMS=("last","last_mapped","nearest","nearest_mapped","version","version_mapped",
       "same_arch","same_config","same_size","same_binding","same_source","arch_shape",
       "exact_shape_source","moved_block","anchored","unaligned_literal","raw_votes","mapped_votes")
Observation=namedtuple("Observation","at size binding path line")
Context=namedtuple("Context","key arch config changes")
Prediction=namedtuple("Prediction","last nearest learned options matrix prior version_changed cross_arch")
Point=namedtuple("Point","path line")


def matching_lines(before,after):
    """Only identical lines in aligned blocks. Deliberately retain ambiguous text as a feature."""
    a=before.split(b"\n")
    b=after.split(b"\n")
    hits={}
    ca,cb=Counter(a),Counter(b)
    for s,t,n in SequenceMatcher(None,a,b,autojunk=False).get_matching_blocks():
        for k in range(n):
            line=a[s+k]
            anchored=bool(line.strip()) and ((ca[line]==1 and cb[line]==1) or n>=5)
            hits[s+k+1]=(t+k+1,anchored)
    return hits


class Versions:
    """Missing overrides denote the verified release edition of that path."""
    def __init__(self,read_bytes):
        self.read=read_bytes
        self.tables={}

    def move(self,p,old,new):
        if old==new:
            return p,True
        k=(p.path,old,new)
        if k not in self.tables:
            self.tables[k]=matching_lines(self.read(p.path,old),self.read(p.path,new))
        row=self.tables[k].get(p.line)
        return (Point(p.path,row[0]),row[1]) if row else (None,False)


def ideal(context,prior,size,binding,row):
    # Each component dominates the less significant comparisons combined.
    return (int(context.arch==prior.arch)*8+int(context.config==prior.config)*4+
            int(row.size==size)*2+int(row.binding==binding))


def proposals(history,contexts,target,size,binding,editions):
    """Previous labels belong to a single (module, name). No current labels accepted."""
    if not history:
        return None
    if size<=0 or not binding:
        raise ValueError("missing symbol shape")
    last=history[-1]
    old=Point(last.path,last.line)
    switched=contexts[last.at].changes.get(last.path)!=target.changes.get(last.path)
    # If all previous labels and editions agree there is no choice to learn.
    if (not switched and all(r.path==old.path and r.line==old.line
            and contexts[r.at].changes.get(r.path)==target.changes.get(r.path) for r in history)):
        cross=all(contexts[r.at].arch!=target.arch for r in history)
        return Prediction(old,old,old,(old,),(),last.at,False,cross)
    nearest=version=None
    best=best_version=-1
    cross=True
    for r in history:
        ctx=contexts[r.at]
        q=ideal(target,ctx,size,binding,r)
        if q>=8:
            cross=False
        if q>=best:
            nearest,best=r,q
        if ctx.changes.get(r.path)==target.changes.get(r.path) and q>=best_version:
            version,best_version=r,q
    options={}
    aligned=[]
    for slot,r in enumerate((last,nearest,version)):
        if r is None:
            continue
        earlier=contexts[r.at]
        loc=Point(r.path,r.line)
        a=earlier.changes.get(r.path)
        b=target.changes.get(r.path)
        shifted,anchor=editions.move(loc,a,b)
        fallback=shifted or loc
        aligned.append(fallback)
        ma=earlier.arch==target.arch
        mc=earlier.config==target.config
        ms=r.size==size
        mb=r.binding==binding
        same=a==b
        for j,point in enumerate((loc,shifted)):
            if not point:
                continue
            v=options.setdefault(point,[0]*len(TERMS))
            v[slot*2+j]=1
            facts=(ma,mc,ms,mb,same,ma and ms and mb,mc and ms and mb and same,
                   j and loc!=shifted,j and anchor,not j and shifted is None)
            for k,fact in enumerate(facts,6):
                if fact:
                    v[k]=1
            v[-2+j]+=1
    # The architecture-first, text-aligned reference wins exact model ties.
    primary=aligned[1]
    points=tuple(sorted(options,key=lambda p:(p!=primary,p)))
    matrix=tuple(tuple(options[p]) for p in points) if len(points)>1 else ()
    return Prediction(old,primary,primary,points,matrix,last.at,switched,cross)


def choose(proposal,weights):
    if proposal is None or not proposal.matrix:
        return proposal
    def score(row):
        return sum(x*y for x,y in zip(row,weights,strict=True))
    rank=max(range(len(proposal.matrix)),key=lambda i:score(proposal.matrix[i]))
    return proposal._replace(learned=proposal.options[rank])


def feedback(counts,proposal,truth):
    """Conditional choice is learnable only if alternatives differ and one is correct."""
    if proposal and proposal.matrix and truth in proposal.options:
        counts[proposal.matrix,proposal.options.index(truth)]+=1


def batches(counts):
    for n,items in groupby(sorted(counts.items(),key=lambda e:(len(e[0][0]),e[0])),
                           key=lambda e:len(e[0][0])):
        block=list(items)
        if (not 2<=n<=6 or any(len(r)!=len(TERMS) for ((x,_),_) in block for r in x)
            or any(c<=0 or not 0<=y<n for ((_,y),c) in block)):
            raise ValueError("invalid training comparisons")
        x=np.asarray([x for ((x,_),_) in block],dtype=float)
        y=np.asarray([y for ((_,y),_) in block],dtype=int)
        c=np.asarray([c for _,c in block],dtype=float)
        if not np.isfinite(x).all() or not np.isfinite(c).all():
            raise ValueError("invalid training values")
        yield x,y,c


def loss(groups,w,derivative=False):
    if not np.isfinite(w).all():
        raise ValueError("invalid weights")
    f=REG*(w@w)/2
    g=w*REG
    h=np.eye(len(TERMS))*REG
    for x,t,c in groups:
        z=x@w
        z-=np.max(z,axis=1)[:,None]
        v=np.exp(z)
        denom=v.sum(axis=1)
        ix=np.arange(len(t))
        f+=c@(np.log(denom)-z[ix,t])
        if derivative:
            p=v/denom[:,None]
            mean=np.einsum("ij,ijk->ik",p,x)
            g+=c@(mean-x[ix,t])
            centered=x-mean[:,None,:]
            f2=centered.reshape(-1,len(w))
            h+=f2.T@((p*c[:,None]).reshape(-1,1)*f2)
    return (f,g,h) if derivative else f


def train(counts):
    groups=list(batches(counts))
    w=np.zeros(len(TERMS))
    for _ in range(50):
        obj,g,h=loss(groups,w,True)
        step=np.linalg.solve(h,g)
        if np.max(np.abs(step))<1e-8:
            break
        scale=1.
        while loss(groups,w-scale*step)>obj-.0001*scale*(g@step)+1e-10:
            scale*=.5
            if scale<2**-24:
                raise ValueError("line model failed to descend")
        w-=step*scale
    if not np.isfinite(w).all() or np.max(np.abs(np.linalg.solve(h,g)))>1e-6:
        raise ValueError("line model failed to converge")
    return [round(float(q),8) for q in w]
