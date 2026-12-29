#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Predict source files for this lab's registered Linux builds with debug labels hidden.

This is a source-assisted replay. It needs the exact source tree and a build's
Kbuild inputs, not just its symbol table. No proposal supplies a navigation link.
"""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import hashlib
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import re
import sys

import numpy as np

from provenance import ROOT, canon, digest, load_gz, write_gz
from surface import read, save, tag
from learn import ledger
from neighbors import stem

FEATURES=("intercept","definition","define","top_level","typed_prefix",
          "single_reference_file","only_definition","other_definition","direct_input",
          "header","module","module_directory","module_stem","module_subdirectory",
          "symbol_file_token","local_binding","compiler_clone","tiny","large","overlap",
          "duplicate_definition","definition_in_header","local_definition","sole_body_in_module_dir")
SCALE=1000000
POLICY=dict(schema=1,features=list(FEATURES),ridge=5.0,iterations=25,scale=SCALE,
            minimum=round(math.log(19)*SCALE),gap=round(math.log(4)*SCALE),
            limit=64,window=3)
FIELDS=["module","name","verified","line","candidate","token_line","proposed","candidates",
        "flags","score","runner_up","unique_body"]
COMMENT=re.compile(rb'''/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*' ''',re.S|re.X)
FUNC=re.compile(rb'\b([A-Za-z_]\w*)[ \t\r\n]*\(')
# Bound the look-ahead and avoid evaluating C. Macros, attributes and inline
# headers remain sources of false proposals. These are input signals only.
BODY=re.compile(rb'[^{}();]*(?:\([^{}();]*\)[^{}();]*)*\)\s*(?:[a-zA-Z_]\w*\s*)?\{')
DEF=re.compile(rb'^\s*\#\s*define\s*$')
SKIP={b"if",b"for",b"while",b"sizeof",b"typeof",b"switch",b"return",b"do",b"defined",
      b"__attribute__",b"__typeof__",b"likely",b"unlikely",b"char",b"int",b"void",
      b"auto",b"double",b"long",b"float",b"const",b"short",b"struct",b"union",b"unsigned",b"signed"}


def lexical(raw,details=None):
    """Choose one representative token per (identifier, source file) without DWARF."""
    rows={}
    clean=COMMENT.sub(lambda m:b" "*len(m[0]),raw)
    ends=[m.start() for m in re.finditer(b"\n",raw)]
    for found in FUNC.finditer(clean):
        token=found[1]
        if token in SKIP:
            continue
        i=found.start()
        j=found.end()
        line=bisect_right(ends,i)
        prefix=clean[ends[line-1]+1 if line else 0:i]
        macro=bool(DEF.fullmatch(prefix))
        top=not prefix[:1].isspace()
        typed=bool(prefix.strip()) and not macro and not any(x in prefix for x in (b"=",b"(",b"#",b";",b","))
        matched=BODY.match(clean,j,j+2048)
        body=bool(matched)
        bits=8*body+4*macro+2*top+typed
        name=sys.intern(token.decode("ascii"))
        if name not in rows or rows[name][0]<bits:
            rows[name]=(bits,line+1)
            if details is not None and matched:
                brace=bisect_right(ends,matched.end()-1)+1
                first=re.compile(rb"\S").search(clean,matched.end())
                statement=bisect_right(ends,first.start())+1 if first else brace
                details[name]=(brace,statement)
    return rows


def sources(root,key,meta,table,graph):
    # Only source inputs named by Kbuild can generate candidates. In particular,
    # never use the DWARF-derived set of indexed filenames as a vocabulary.
    direct=set(table["compiled"].values())
    if direct!=set(graph["sources"]):
        raise ValueError("different Kbuild source manifest")
    paths={p for p in graph["paths"] if p.endswith((".h",".c"))}
    return direct,paths


class Inputs:
    def __init__(self,root,src,archive,rows,lines=False):
        self.root=root
        self.src=src
        self.release=load_gz(root/"config/release.json.gz")["files"]
        self.raw={}
        self.versions={}
        self.lines={} if lines else None
        self.files={}
        self.inverted=defaultdict(dict)
        self.graphs={}
        if not src:
            # Prefetch bytes only. prepare() separately restricts the active set
            # to this build's recorded inputs before the first candidate lookup.
            from verify import stream
            wanted=set()
            for item in rows:
                graph=self.graph(item["build"])
                wanted.update(p for p in graph["paths"] if p.endswith((".c",".h")))
            self.raw=stream(archive or root/"linux-6.12.123.tar.gz",wanted)

    def graph(self,key):
        path=self.root/"dependencies"
        m=read(path/(key+".json"))
        sha=m["graph"]
        if sha not in self.graphs:
            g=load_gz(path/(sha+".json.gz"))
            if tag(g)!=sha:
                raise ValueError("different Kbuild graph")
            self.graphs[sha]=dict(sources=g["sources"],paths=g["paths"])
        return self.graphs[sha]

    def prepare(self,key,meta,table):
        record=read(self.root/"dependencies"/(key+".json"))
        if record["image"]!=meta["image"] or record["index"]!=meta["index_hash"]:
            raise ValueError("different image for Kbuild graph")
        direct,paths=sources(self.root,key,meta,table,self.graph(key))
        for p in sorted(paths):
            path=sys.intern(p)
            sha=meta["delta"][path] if path in meta["changed"] else self.release[path][1]
            if self.versions.get(path)==sha:
                continue
            if path in meta["changed"]:
                raw=(self.root/"builds"/key/"source"/path).read_bytes()
            else:
                raw=(self.src/path).read_bytes() if self.src else self.raw[path]
            if hashlib.sha256(raw).hexdigest()!=sha:
                raise ValueError("unexpected source bytes for "+path)
            for name in self.files.get(path,()):
                del self.inverted[name][path]
            if self.lines is not None:
                self.lines[path]={}
                found=lexical(raw,self.lines[path])
            else:
                found=lexical(raw)
            self.files[path]=list(found)
            for name,details in found.items():
                self.inverted[name][path]=details
            self.versions[path]=sha
        self.direct,self.active=direct,paths
        return tag({p:self.versions[p] for p in paths})


@lru_cache(maxsize=80000)
def parts(p):
    directory,_,filename=p.rpartition("/")
    return directory,filename.rsplit(".",1)[0].replace("-","_").lower()


@lru_cache(maxsize=80000)
def words(p):
    return frozenset(w for w in re.split(r"[_\W]+",parts(p)[1]) if len(w)>2)


def choices(index,identity,size,binding):
    module,name=identity
    token=stem(name)
    found=index.inverted.get(token,{})
    rows=[(p,b,line) for p,(b,line) in found.items() if p in index.active]
    if len(rows)>POLICY["limit"]:
        return [],len(rows)
    if not rows:
        return [],0
    bodies=sum(bool(bits&8) for _,bits,_ in rows)
    folder,base=parts(module)
    names=frozenset(token.lower().split("_"))
    result=[]
    for path,bits,line in rows:
        parent,file=parts(path)
        body=bool(bits&8)
        header=path.endswith(".h")
        nearby=bool(module) and parent==folder
        matches=body and bodies==1
        values=(True,body,bool(bits&4),bool(bits&2),bool(bits&1),len(rows)==1,matches,
                bodies>int(body),path in index.direct,header,bool(module),nearby,
                bool(module) and base==file,bool(folder) and parent.startswith(folder+"/"),
                bool(file) and ("_"+file+"_") in ("_"+token.lower()+"_"),binding=="l",token!=name,
                size<=24,size>=512,bool(names.intersection(words(path))),body and bodies>1,
                body and header,body and binding=="l",matches and nearby)
        packed=sum(1<<i for i,x in enumerate(values) if x)
        result.append((path,line,packed))
    return sorted(result),len(rows)


@lru_cache(maxsize=65536)
def vector(mask):
    return tuple(int(bool(mask&(1<<j))) for j in range(len(FEATURES)))


def learn(groups):
    """Fit ridge logistic regression using exact frequency-compressed training rows."""
    states=sorted(groups)
    if not states:
        return None
    x=np.array([vector(z) for z in states],dtype=float)
    target,total=np.array([groups[z] for z in states],dtype=float).T
    if (target<0).any() or (total<target).any():
        raise ValueError("invalid training frequencies")
    penalty=np.eye(x.shape[1])*POLICY["ridge"]
    w=np.zeros(x.shape[1],float)
    for _ in range(POLICY["iterations"]):
        p=1/(1+np.exp(-np.clip(x@w,-35,35)))
        grad=x.T@(target-total*p)-penalty@w
        curvature=(x.T*(total*p*(1-p)))@x+penalty
        step=np.linalg.solve(curvature,grad)
        w+=step
        if abs(step).max()<1e-9:
            break
    if not np.isfinite(w).all():
        raise ValueError("non-finite coefficients")
    return [round(float(v)*SCALE) for v in w]


class Ranker:
    def __init__(self,weights):
        self.weights=weights
        self.levels={}

    def level(self,mask):
        if mask not in self.levels:
            self.levels[mask]=sum(w for w,active in zip(self.weights,vector(mask)) if active)
        return self.levels[mask]

    def predict(self,options):
        if not self.weights or not options:
            return None,None,None,False
        ranked=sorted(((self.level(x[2]),x) for x in options),key=lambda r:(-r[0],r[1]))
        high,best=ranked[0]
        second=ranked[1][0] if len(ranked)>1 else None
        keep=high>=POLICY["minimum"] and (second is None or high-second>=POLICY["gap"])
        return best,high,second,keep

CATEGORIES=("all","new","new_modules","new_built_in","new_files","edited","returning")
COUNTS=("tested","reachable","overflow","offered","correct","errors","abstained",
        "exact","near","single_body","single_correct","gained","lost","raw_top")


def score(stats,options,count,proposed,path,line,best,naive):
    ok=bool(proposed and best[0]==path)
    naive_ok=naive==path
    stats.update(dict(tested=1,reachable=int(any(p==path for p,_,_ in options)),
        overflow=int(count>POLICY["limit"]),offered=int(proposed),correct=int(ok),
        errors=int(proposed and not ok),abstained=int(not proposed),
        exact=int(ok and best[1]==line),near=int(ok and abs(best[1]-line)<=POLICY["window"]),
        single_body=int(bool(naive)),single_correct=int(naive_ok),
        gained=int(ok and not naive_ok),lost=int(naive_ok and not ok),
        raw_top=int(bool(best and best[0]==path))))


def describe(row):
    r=dict(zip(FIELDS,row))
    select=r.get("flags",0)
    r["signals"]=[n for n,b in zip(FEATURES,vector(select)) if b and n!="intercept"]
    return r


class History:
    def __init__(self):
        self.groups=defaultdict(lambda:[0,0])
        self.observations=set()
        self.identities=set()
        self.modules=set()
        self.files=set()
        self.prior=None
        self.weights=None

    def step(self,key,item,index,rows,meta,signature):
        freq=Counter((r[5],r[0]) for r in rows)
        features={(r[5],r[0]):(r[3],r[4]) for r in rows if freq[r[5],r[0]]==1}
        truth={(r[5],r[0]):(r[1],r[2]) for r in rows if r[1] and freq[r[5],r[0]]==1}
        duplicate=len(rows)-len(features)
        ranker=Ranker(self.weights)
        metrics={k:Counter({v:0 for v in COUNTS}) for k in CATEGORIES}
        pending=defaultdict(lambda:[0,0])
        proof=hashlib.sha256()
        recorded=[]
        examples=defaultdict(list)
        add=set()
        for identity in sorted(features):
            module,name=identity
            size,binding=features[identity]
            candidates,n=choices(index,identity,size,binding)
            best,top,second,put=ranker.predict(candidates)
            # Neither feature generation nor the frozen ranker sees this symbol's
            # DWARF target. The table is read only after the decision is sealed.
            proof.update(canon([identity,size,binding,candidates,n,best,top,second,put]))
            if identity not in truth:
                continue
            path,line=truth[identity]
            naive=next((p for p,_,mask in candidates if mask&(1<<6)),None)
            unseen=identity not in self.identities
            fresh=unseen and self.weights is not None
            if self.weights is not None:
                groups=["all","new" if unseen else "returning"]
                if unseen:
                    if module and module not in self.modules:
                        groups.append("new_modules")
                    if not module:
                        groups.append("new_built_in")
                    if path not in self.files:
                        groups.append("new_files")
                if path in meta["changed"]:
                    groups.append("edited")
                for k in groups:
                    score(metrics[k],candidates,n,put,path,line,best,naive)
            if fresh:
                info=[module,name,path,line,*(best[:2] if best else [None,None]),put,n,
                      best[2] if best else 0,top,second,naive]
                recorded.append(info)
                reason="withheld" if not put else "correct" if best[0]==path else "wrong"
                bucket=examples[reason]
                # Fixed sample by identity, independent of the predicted score.
                token=hashlib.sha256(canon(identity)).hexdigest()
                if len(bucket)<4 or token<bucket[-1][0]:
                    bucket.append((token,info))
                    bucket.sort()
                    del bucket[4:]
            if candidates:
                # Repeated observations with exactly the same input features,
                # configuration, code size, binding and label count once.
                context=hashlib.sha256(canon([identity,size,binding,meta["config"],
                    index.versions.get(path),candidates,path,line])).digest()
                if context not in self.observations:
                    add.add(context)
                    for candidate,_,bits in candidates:
                        pending[bits][0]+=int(candidate==path)
                        pending[bits][1]+=1
        # No label from this revision has changed the fit used above.
        before=len(self.observations)
        self.observations.update(add)
        self.identities.update(truth)
        self.modules.update(i[0] for i in truth if i[0])
        self.files.update(p for p,_ in truth.values())
        for bits,(positive,total) in pending.items():
            self.groups[bits][0]+=positive
            self.groups[bits][1]+=total
        training=[[bits,*v] for bits,v in sorted(self.groups.items())]
        fitted=learn(self.groups)
        doc=dict(build=key,ledger=item["hash"],input_files=signature,policy=tag(POLICY),
                 predecessor=self.prior,weights_used=self.weights,weights_after=fitted,
                 candidates_before=before,added=len(add),distinct=len(self.observations),
                 labels=len(truth),duplicates=duplicate,unmapped=len(features)-len(truth),
                 active=len(index.active),predictions=proof.hexdigest(),scores=metrics,
                 training=training,results=tag(recorded),
                 examples={r:[x for _,x in bucket] for r,bucket in examples.items()})
        self.prior=tag(doc)
        self.weights=fitted
        return doc,recorded


def validate(root,entries):
    previous=None
    prior=None
    docs=[]
    folder=root/"models/localizer"
    if read(folder/"policy.json")!=POLICY:
        raise ValueError("changed source ranking policy")
    for item in entries:
        n=item["build"]
        doc=read(folder/(n+".json"))
        sample=load_gz(root/"analysis/localizer"/(n+".json.gz"))
        if (doc["build"]!=n or doc["ledger"]!=item["hash"] or doc["policy"]!=tag(POLICY)
          or doc["predecessor"]!=previous or doc["weights_used"]!=prior
          or doc["results"]!=tag(sample) or len(sample)!=doc["scores"]["new"]["tested"]
          or doc["distinct"]!=doc["candidates_before"]+doc["added"]):
            raise ValueError("inconsistent learned source history "+n)
        counts={mask:[p,t] for mask,p,t in doc["training"]}
        if learn(counts)!=doc["weights_after"]:
            raise ValueError("different source ranker fit")
        prior=doc["weights_after"]
        previous=tag(doc)
        docs.append(doc)
    return docs


def run(entries,src=None,archive=None,root=ROOT,check=False):
    state=History()
    model=root/"models/localizer"
    results=root/"analysis/localizer"
    if not check:
        save(model/"policy.json",POLICY)
        results.mkdir(exist_ok=True,parents=True)
    index=Inputs(root,src,archive,entries)
    for item in entries:
        n=item["build"]
        b=root/"builds"/n
        m=read(b/"build.json")
        table=load_gz(b/"index.json.gz")
        if (m["image"]!=item["update"]["image"] or tag(table)!=item["update"]["index"]
          or m["index_hash"]!=item["update"]["index"] or m["changed"]!=item["update"]["changed"]):
            raise ValueError("unregistered binary index")
        signature=index.prepare(n,m,table)
        doc,examples=state.step(n,item,index,table["symbols"],m,signature)
        d=model/(n+".json")
        e=results/(n+".json.gz")
        if not check:
            save(d,doc)
            if not e.exists():
                write_gz(e,examples)
        if read(d)!=doc or load_gz(e)!=examples:
            raise ValueError("changed source ranking replay "+n)
        r=doc["scores"]["new"]
        print(n,doc["active"],"inputs,",len(examples),"new names,",r["correct"],"correct,",
              r["errors"],"wrong,",r["abstained"],"withheld, trained on",doc["distinct"],flush=True)
        del table,examples
    return validate(root,entries)


def table(docs):
    for doc in docs:
        for subset,counts in doc["scores"].items():
            yield dict(build=doc["build"],subset=subset,prior=doc["candidates_before"],
                       added=doc["added"],**counts)


def query(entries,build,name,root=ROOT):
    docs=validate(root,entries)
    if build not in [d["build"] for d in docs]:
        raise ValueError("choose a registered build")
    sample=load_gz(root/"analysis/localizer"/(build+".json.gz"))
    return [describe(r) for r in sample if r[1]==name]


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ex=ap.add_mutually_exclusive_group()
    ex.add_argument("--source",type=Path)
    ex.add_argument("--archive",type=Path)
    ex.add_argument("--lookup",nargs=2,metavar=("BUILD","NAME"))
    ap.add_argument("--check",action="store_true")
    opts=ap.parse_args()
    rows=ledger(ROOT)
    if opts.lookup:
        print(json.dumps(query(rows,*opts.lookup),indent=2))
    else:
        run(rows,opts.source,opts.archive,check=opts.check)
