#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prioritize review of *proposed* file assignments. Only debug entries label them."""
import argparse
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
import hashlib
from pathlib import Path

import numpy as np

import components_map
import localizer
from learn import ledger
from provenance import ROOT, canon, digest, load_gz, write_gz
from surface import read, save, tag

HOME = Path("models/review")
SAMPLES = Path("analysis/review")
S = localizer.SCALE
FEATURES = [*localizer.FEATURES, "score_centered", "close_runner",
            "different_body", "many_candidates"]
POLICY = dict(version=1, budgets=[1, 5], primary="combined", ridge=2.0, iterations=25,
              scale=S, features=FEATURES, offset="negative source score",
              split="plainopt", order=["combined", "learned", "inputs", "score"],
              tie="SHA-256 of module and symbol", cohort="first-seen accepted proposals",
              exclusion="complete module component list without that input")


def protocol(root):
    return dict(settings=POLICY, code={f:digest(root/"tools"/f) for f in
                ("review_order.py","components_map.py","localizer.py")})


@dataclass(frozen=True)
class Proposal:
    row: int
    module: str
    name: str
    path: str
    feature: tuple
    excluded: bool


def project(i, row, outside):
    """Explicit label-free view. Never expose recorded file or debug line to the ranker."""
    m,n,_,_,path,_,put,count,mask,score,runner,sole = row
    if not put:
        return None
    if not path or score is None or count < 1:
        raise ValueError("incomplete accepted proposal")
    features = (mask, score, int(runner is not None and score-runner < 4*S),
                int(bool(sole) and sole!=path), int(count>=8))
    return Proposal(i,m,n,path,features,outside(m,path))


def exclusions(root, key, names):
    """Consider a contradiction only when all module constituents are accounted for."""
    if not names or not components_map.path(root,key).is_file():
        return lambda m,path: False
    meta,links=components_map.verify(root,key)
    graph=load_gz(root/"dependencies"/(meta["graph"]+".json.gz"))
    if tag(graph)!=meta["graph"]:
        raise ValueError("different module dependency index")
    refs={components_map.norm(p):i for i,p in enumerate(graph["objects"])}
    complete={}
    for module in names:
        pairs=links[module]
        if pairs and all(path and obj in refs for obj,path in pairs):
            complete[module]=({path for _,path in pairs},[refs[obj] for obj,_ in pairs])
    def outside(module,path):
        if module not in complete:
            return False
        direct,objects=complete[module]
        if path in direct:
            return False
        if path in graph["paths"]:
            readers=graph["readers"][graph["paths"][path]]
            for obj in objects:
                k=bisect_left(readers,obj)
                if k<len(readers) and readers[k]==obj:
                    return False
        return True
    return outside


def x(key):
    flags,score,close,different,many=key
    return (*localizer.vector(flags),(score/S-8)/4,close,different,many)


def fit(stats):
    """Ridge logistic error model around the original ranker's negative logit."""
    order=sorted(stats)
    if not any(stats[f][0] for f in order):
        return [0]*len(FEATURES)
    matrix=np.array([x(f) for f in order],dtype=float)
    offset=np.array([-f[1]/S for f in order])
    failed,total=np.array([stats[f] for f in order],dtype=float).T
    w=np.zeros(len(FEATURES))
    penalty=POLICY["ridge"]*np.eye(len(w))
    for _ in range(POLICY["iterations"]):
        p=1/(1+np.exp(-np.clip(offset+matrix@w,-40,40)))
        g=matrix.T@(total*p-failed)+penalty@w
        h=(matrix.T*(total*p*(1-p)))@matrix+penalty
        step=np.linalg.solve(h,g)
        w-=step
        if np.max(np.abs(step))<1e-10:
            break
    if not np.all(np.isfinite(w)):
        raise ValueError("nonfinite priority weights")
    return [round(float(v)*S) for v in w]


def freeze(proposals,weights):
    # Ties use the named identity, never the order or value of a label.
    ties={r.row:hashlib.sha256(canon([r.module,r.name])).digest() for r in proposals}
    risks={key:round(sum(a*b for a,b in zip(x(key),weights)))-key[1]
           for key in {r.feature for r in proposals}}
    def rank(r,mode):
        preceding=mode in ("combined","inputs") and r.excluded
        score=risks[r.feature] if mode in ("combined","learned") else -r.feature[1]
        return -int(preceding),-score,ties[r.row]
    return {mode:[r.row for r in sorted(proposals,key=lambda v:rank(v,mode))]
            for mode in POLICY["order"]}


def evaluate(proposals,orders,rows,stats):
    # This is the first access to the answers. No predicted file is used as a label.
    by={r.row:r for r in proposals}
    wrong={i for i,r in by.items() if r.path!=rows[i][2]}
    n=len(by)
    scores={}
    for mode,ids in orders.items():
        if len(ids)!=n or set(ids)!=set(by):
            raise ValueError("invalid review order")
        scores[mode]={}
        for percentage in POLICY["budgets"]:
            budget=n*percentage//100
            chosen=ids[:budget]
            captured=sum(i in wrong for i in chosen)
            scores[mode][str(percentage)]=dict(checked=budget,caught=captured,
                missed=len(wrong)-captured,correct_checked=budget-captured,
                files=len({by[i].path for i in chosen}),
                uniform_mean=round(len(wrong)*budget/n,6) if n else 0)
    primary=orders[POLICY["primary"]]
    positions={k:i+1 for i,k in enumerate(primary)}
    def show(i):
        r=by[i]
        return dict(rank=positions[i],name=r.name,module=r.module,proposed=r.path,
                    verified=rows[i][2],line=rows[i][3],wrong=i in wrong,
                    score=r.feature[1]/S,excluded=r.excluded)
    sample=dict(first=[show(i) for i in primary[:3]],
                caught=[show(i) for i in primary[:n//100] if i in wrong][:3],
                missed=[show(i) for i in primary[n//100:] if i in wrong][:3])
    for i,r in by.items():
        group=stats.setdefault(r.feature,[0,0])
        group[0]+=int(i in wrong)
        group[1]+=1
    selected=primary[:n//100]
    grouped=Counter(by[k].path for k in selected)
    path=grouped.most_common(1)[0][0] if grouped else None
    file_group=(dict(path=path,queued=grouped[path],
                     wrong=sum(by[k].path==path and k in wrong for k in selected))
                if path else None)
    return dict(offers=n,errors=len(wrong),excluded=sum(r.excluded for r in proposals),
                results=scores,samples=sample,first_group=file_group)


def run(entries,root=ROOT,check=False):
    model=root/HOME
    def verify(file,expected):
        if not check:
            save(file,expected)
        if read(file)!=expected:
            raise ValueError("different review record "+str(file))
    config=protocol(root)
    verify(model/"policy.json",config)
    rankers=localizer.validate(root,entries)
    stats={}
    previous=None
    weights=fit(stats)
    phase="design"
    sequence=[]
    for entry,ranker in zip(entries,rankers,strict=True):
        k=entry["build"]
        raw=load_gz(root/("analysis/localizer/"+k+".json.gz"))
        if tag(raw)!=ranker["results"]:
            raise ValueError("source proposal log changed")
        outside=exclusions(root,k,{r[0] for r in raw if r[0] and r[6]})
        offered=[p for i,r in enumerate(raw) if (p:=project(i,r,outside)) is not None]
        del outside
        # Seal every position for every comparator before unmasking any of this build.
        orders=freeze(offered,weights)
        file=root/SAMPLES/(k+".json.gz")
        if not check and not file.exists():
            file.parent.mkdir(parents=True,exist_ok=True)
            write_gz(file,orders)
        if load_gz(file)!=orders:
            raise ValueError("different frozen review order "+k)
        prior=sum(n for _,n in stats.values())
        failures=sum(f for f,_ in stats.values())
        result=evaluate(offered,orders,raw,stats)
        if (result["errors"]!=ranker["scores"]["new"]["errors"] or
                result["offers"]!=ranker["scores"]["new"]["offered"]):
            raise ValueError("different first appearance cohort")
        after=fit(stats) if offered else weights
        doc=dict(key=k,phase=phase,previous=previous,policy=tag(config),
                 ledger=entry["hash"],ranker=tag(ranker),inputs=tag([vars(p) for p in offered]),
                 prior=prior,prior_errors=failures,used=weights,after=after,
                 forecasts=tag(orders),training=tag([list(f)+stats[f] for f in sorted(stats)]),
                 **result)
        verify(model/(k+".json"),doc)
        sequence.append(doc)
        previous=tag(doc)
        weights=after
        if k==POLICY["split"]:
            # In the original experiment the wider index did not yet exist at this point.
            verify(model/"pre-wide.json",dict(policy=config,previous=previous,through=entry["hash"],
                   coefficients=weights,training=doc["training"],observations=prior+len(offered),
                   errors=failures+result["errors"]))
            phase="transfer"
    return sequence


def summary(root,entries):
    model=root/HOME
    if read(model/"policy.json")!=protocol(root):
        raise ValueError("different review protocol")
    returned=[]
    prev=None
    for row in entries:
        key=row["build"]
        doc=read(model/(key+".json"))
        if (doc["ledger"]!=row["hash"] or doc["previous"]!=prev or doc["key"]!=key or
            doc["ranker"]!=tag(read(root/"models/localizer"/(key+".json"))) or
            doc["policy"]!=tag(protocol(root))):
            raise ValueError("different review chain "+key)
        prev=tag(doc)
        returned.append(doc)
    return returned


def table(records):
    for r in records:
        for mode in POLICY["order"]:
            for budget,item in r["results"][mode].items():
                yield dict(build=r["key"],phase=r["phase"],earlier=r["prior"],
                           earlier_errors=r["prior_errors"],offered=r["offers"],errors=r["errors"],
                           rule=mode,budget_pct=int(budget),**item)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    for doc in run(ledger(ROOT),check=args.check):
        n=doc["results"]["combined"]["1"]
        if doc["offers"]:
            print(doc["key"],doc["offers"],"accepted,",n["caught"],"of",doc["errors"],
                  "wrong files in",n["checked"],"reviews")
