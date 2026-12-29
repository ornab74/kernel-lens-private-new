#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Learn when module membership and nearby source matches support a file prediction.

Only score the lab's own indexed builds. Every displayed location requires a
matching verified debug entry. The held-out unit for the pilot is a whole
module, so no symbol from that module may enter the pilot fit.
"""
import argparse
from bisect import bisect_left
from collections import Counter,defaultdict
import hashlib
import math
from pathlib import Path

import components_map
from localizer import Inputs
from neighbors import stem
from pathbook import unique
from provenance import ROOT,load_gz,write_gz,digest
from surface import read,save,tag
from learn import ledger

KEYS=("armstack","broadbase","broadstack")
POLICY=dict(schema=1,keys=list(KEYS),span=8,pilot_modulo=5,minimum_examples=100,
            minimum_score=0.98,z=1.96,line_minimum=30,lower_offset=-3,upper_offset=5)
FIELDS=["module","name","verified","line","unrestricted","scoped","supplement",
        "rule","accepted","token","brace","estimated"]
BINS=("tested","unrestricted","unrestricted_errors","scoped","scoped_errors","offered",
      "correct","errors","withheld","extra","extra_right","token_exact","brace_exact","line_exact",
      "line_covered","line_near","line_gains","line_losses")
BASE=Path("models/module-fit")
RESULTS=Path("analysis/module-fit")


def holdout(module):
    return int(hashlib.sha256(module.encode()).hexdigest(),16)%POLICY["pilot_modulo"]==0


def score(correct,total):
    """Conservative support score. Correlation prevents a coverage guarantee."""
    if not total:
        return 0.0
    p=correct/total
    z=POLICY["z"]
    return (p+z*z/(2*total)-z*math.sqrt((p*(1-p)+z*z/(4*total))/total))/(1+z*z/total)


def allow(positive,total):
    return total>=POLICY["minimum_examples"] and score(positive,total)>=POLICY["minimum_score"]


def label(keys):
    return "|".join(str(int(k)) if isinstance(k,bool) else str(k) for k in keys)


def ordered_neighbors(order,anchors):
    pairs={}
    for block in order:
        pos=[i for i,x in enumerate(block) if x>=0 and x in anchors]
        for j,k in enumerate(block):
            if k<0 or k in anchors:
                continue
            b=bisect_left(pos,j)
            if not b or b==len(pos):
                continue
            x,y=pos[b-1],pos[b]
            if j-x<=POLICY["span"] and y-j<=POLICY["span"] and anchors[block[x]]==anchors[block[y]]:
                pairs[k]=anchors[block[x]]
    return pairs


def line_keys(size,binding,clone,header,token,brace,first):
    bucket=sum(size>=n for n in (16,32,64,128,512))
    basic=[clone,header,min(4,brace-token),min(4,first-brace)]
    return [label(c) for c in (basic+[bucket,binding],basic+[bucket],basic,[clone,header],["all"])]


def mode(counts):
    return min(counts,key=lambda x:(-counts[x],abs(int(x)),int(x)))


def learn(candidates,labels,selected):
    evidence=defaultdict(Counter)
    offsets=defaultdict(Counter)
    for identity,r in candidates.items():
        if identity not in labels or not selected(identity[0]):
            continue
        path,line=labels[identity]
        if r["alt"]:
            group=evidence[r["rule"]]
            group["total"]+=1
            group["correct"]+=int(r["alt"]==path)
        if r["anchor"] and r["anchor"]==path:
            delta=line-r["brace"]
            delta=delta if POLICY["lower_offset"]<=delta<=POLICY["upper_offset"] else 99
            for k in r["line_keys"]:
                offsets[k][str(delta)]+=1
    supplement={k:dict(total=c["total"],correct=c["correct"],enabled=allow(c["correct"],c["total"]))
                for k,c in sorted(evidence.items())}
    lines={k:dict(total=sum(c.values()),counts=dict(c),shift=int(mode(c))) for k,c in sorted(offsets.items())}
    return dict(supplement=supplement,lines=lines)


def apply(rulebank,r):
    """A supplemental guess can never overwrite a direct source match."""
    if r["anchor"]:
        for k in r["line_keys"]:
            entry=rulebank["lines"].get(k)
            if entry and entry["total"]>=POLICY["line_minimum"] and entry["shift"]!=99:
                return r["anchor"],max(1,r["brace"]+entry["shift"])
        return r["anchor"],r["brace"]
    allowed=r["alt"] and rulebank["supplement"].get(r["rule"],{}).get("enabled")
    return (r["alt"] if allowed else None),None


def related(ids,sources,path,graph):
    if path in sources:
        return True
    if not path.endswith(".h") or path not in graph["paths"]:
        return False
    uses=graph["readers"][graph["paths"][path]]
    for u in ids:
        i=bisect_left(uses,u)
        if i<len(uses) and uses[i]==u:
            return True
    return False


def candidates(features,index,links,graph,order):
    # Inputs contain no DWARF targets and no source labels of earlier guesses.
    refs={components_map.norm(p):i for i,p in enumerate(graph["objects"])}
    active={}
    for module,entries in links.items():
        files={path for obj,path in entries if path}
        ids=[refs[obj] for obj,path in entries if path]
        active[module]=files,ids,len(ids)<len(entries)
    identities=sorted(features)
    anchors={}
    proposed={}
    save_for_later=[]
    for i,identity in enumerate(identities):
        module,name=identity
        if not module:
            continue
        files,ids,incomplete=active[module]
        size,binding=features[identity]
        token=stem(name)
        matches={path:v for path,v in index.inverted.get(token,{}).items() if path in index.active}
        full=[p for p,(bits,_) in matches.items() if bits&8]
        scoped=[p for p in full if related(ids,files,p,graph)]
        anchor=scoped[0] if len(scoped)==1 else None
        row=dict(unrestricted=full[0] if len(full)==1 and len(matches)<=64 else None,
                 anchor=anchor,token=None,brace=None,line_keys=[],alt=None,rule=None)
        if anchor:
            anchors[i]=anchor
            location=matches[anchor][1]
            brace,first=index.lines[anchor][token]
            row.update(token=location,brace=brace,
                       line_keys=line_keys(size,binding,name!=token,anchor.endswith(".h"),location,brace,first))
        else:
            save_for_later.append((i,identity,files,incomplete,scoped,set(matches)&files,binding,name!=token))
        proposed[identity]=row
    neighbors=ordered_neighbors(order,anchors)
    for i,identity,files,incomplete,scoped,matched,binding,clone in save_for_later:
        # Do not invent membership for generated objects with no source
        # pointer. Never propagate a proposed match into another proposal.
        if incomplete:
            continue
        pair=neighbors.get(i)
        if pair in files and (not scoped or pair in scoped):
            path=pair
            source="two-sided"
        elif len(files)==1 and not scoped:
            path=next(iter(files))
            source="single"
        elif len(matched)==1 and not scoped:
            path=next(iter(matched))
            source="reference"
        else:
            continue
        proposed[identity].update(alt=path,rule=label([source,path in matched,len(files)==1,
                                                         binding=="l",clone,bool(scoped)]))
    return proposed


def evaluate(possibilities,labels,rulebank,selected,new_modules):
    metrics={name:Counter({k:0 for k in BINS}) for name in ("all","unseen_modules","previous_modules")}
    results=[]
    decisions=[]
    by_module={}
    for i,r in sorted(possibilities.items()):
        module,name=i
        if not selected(module):
            continue
        suggestion,guess=apply(rulebank,r)
        decisions.append([module,name,r["anchor"],r["alt"],r["rule"],suggestion,guess])
        if i not in labels:
            continue
        path,line=labels[i]
        unrestricted,anchor=r["unrestricted"],r["anchor"]
        right=suggestion==path
        accepted=bool(suggestion)
        extra=accepted and not anchor
        token=bool(anchor and right and r["token"]==line)
        brace=bool(anchor and right and r["brace"]==line)
        exact=bool(anchor and right and guess==line)
        num=dict(tested=1,unrestricted=int(bool(unrestricted)),
                 unrestricted_errors=int(bool(unrestricted and unrestricted!=path)),
                 scoped=int(bool(anchor)),scoped_errors=int(bool(anchor and anchor!=path)),
                 offered=int(accepted),correct=int(right),errors=int(accepted and not right),
                 withheld=int(not accepted),extra=int(extra),extra_right=int(extra and right),
                 token_exact=int(token),brace_exact=int(brace),line_exact=int(exact),
                 line_covered=int(guess is not None),line_near=int(bool(anchor and right and abs(guess-line)<=3)),
                 line_gains=int(exact and not brace),line_losses=int(brace and not exact))
        metrics["all"].update(num)
        metrics["unseen_modules" if module in new_modules else "previous_modules"].update(num)
        by_module.setdefault(module,Counter()).update(num)
        results.append([module,name,path,line,unrestricted,anchor,r["alt"],r["rule"],suggestion,
                        r["token"],r["brace"],guess])
    return dict(scores=metrics,modules=len(by_module),fresh_modules=len(new_modules&set(by_module)),
                forecasts=tag(decisions),verified=tag(results)),results

def entries_for(records):
    return [item for item in records if item["build"] in KEYS]


def protocol(root):
    code=["module_fit.py","components_map.py","localizer.py"]
    return dict(policy=POLICY,code={n:digest(root/"tools"/n) for n in code})


def review(root,records):
    previous=None
    bank=None
    summaries=[]
    if read(root/BASE/"policy.json")!=protocol(root):
        raise ValueError("different module model policy")
    for item in entries_for(records):
        key=item["build"]
        m=read(root/BASE/(key+".json"))
        r=load_gz(root/RESULTS/(key+".json.gz"))
        if (m["ledger"]!=item["hash"] or m["key"]!=key or m["previous"]!=previous or
            m["inputs"]!=digest(components_map.path(root,key)) or m["policy"]!=tag(protocol(root)) or
            (previous and m["fit"]!=bank) or tag(r)!=m["verified"] or len(r)!=m["scores"]["all"]["tested"]):
            raise ValueError("different module model evidence "+key)
        bank=m["released"]
        previous=tag(m)
        summaries.append(m)
    return summaries


def run(records,source=None,archive=None,root=ROOT,check=False):
    entries=entries_for(records)
    keys=[r["build"] for r in entries]
    if keys!=list(KEYS[:len(keys)]) or not entries:
        raise ValueError("expected Arm64 reference followed by wide configurations")
    if not check:
        save(root/BASE/"policy.json",protocol(root))
        (root/RESULTS).mkdir(exist_ok=True,parents=True)
    if read(root/BASE/"policy.json")!=protocol(root):
        raise ValueError("different source model")
    index=Inputs(root,source,archive,entries,lines=True)
    past=set()
    previous=None
    fit=None
    for row in records:
        key=row["build"]
        folder=root/"builds"/key
        meta=read(folder/"build.json")
        current=set(meta["modules"])
        if key not in KEYS:
            past|=current
            continue
        table=load_gz(folder/"index.json.gz")
        if tag(table)!=row["update"]["index"] or meta["image"]!=row["update"]["image"]:
            raise ValueError("different symbol data")
        components,links=components_map.verify(root,key,table)
        graph=load_gz(root/"dependencies"/(components["graph"]+".json.gz"))
        if tag(graph)!=components["graph"]:
            raise ValueError("different Kbuild membership")
        signature=index.prepare(key,meta,table)
        features,_=unique(table["symbols"])
        ordered=load_gz(root/"models/neighbors"/(key+".json.gz"))
        if (ordered["ledger"]!=row["hash"] or ordered["elf"]!=meta["elf"] or
            ordered["identities"]!=tag(sorted(features))):
            raise ValueError("different binary order")
        proposal=candidates(features,index,links,graph,ordered["order"])
        proof=tag([[*k,v] for k,v in sorted(proposal.items())])
        labels={(m,n):(p,ln) for n,p,ln,_,_,m in table["symbols"] if m and p and (m,n) in features}
        all_modules=lambda _:True
        if not fit:
            training=lambda m:not holdout(m)
            fit=learn(proposal,labels,training)
            target=holdout
            cohort="Arm64 pilot holdout"
            novel=set()  # The pilot split is whole-module. These builds already appeared in the journal.
        else:
            target=all_modules
            cohort="New wide modules" if key=="broadbase" else "Repeat modules after edits"
            novel=current-past
        result,details=evaluate(proposal,labels,fit,target,novel)
        released=learn(proposal,labels,all_modules)
        model=dict(key=key,cohort=cohort,policy=tag(protocol(root)),ledger=row["hash"],previous=previous,
                   inputs=digest(components_map.path(root,key)),code_files=signature,
                   objects=sum(len(v) for v in links.values()),
                   unlinked=sum(p is None for entries in links.values() for _,p in entries),
                   modules_in_build=len(current),identities=len(proposal),resolved=len(labels),
                   design=proof,fit=fit,released=released,**result)
        artifact=root/BASE/(key+".json")
        archive_path=root/RESULTS/(key+".json.gz")
        if not check:
            save(artifact,model)
            if not archive_path.exists():
                write_gz(archive_path,details)
        if read(artifact)!=model or load_gz(archive_path)!=details:
            raise ValueError("inconsistent module replay "+key)
        print(key,cohort,result["scores"]["unseen_modules" if key=="broadbase" else "all"],flush=True)
        past|=current
        fit=released
        previous=tag(model)
        del table,graph,features,labels,ordered,proposal,details,links,components
    return review(root,records)


def table(docs):
    for m in docs:
        for name,stats in m["scores"].items():
            if name!="all" and m["key"]=="armstack":
                continue
            yield dict(build=m["key"],cohort=m["cohort"],subset=name,
                       objects=m["objects"],unresolved_objects=m["unlinked"],
                       modules=m["modules"],new_modules=m["fresh_modules"],**stats)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group()
    group.add_argument("--source",type=Path)
    group.add_argument("--archive",type=Path)
    p.add_argument("--check",action="store_true")
    a=p.parse_args()
    run(ledger(ROOT),a.source,a.archive,check=a.check)
