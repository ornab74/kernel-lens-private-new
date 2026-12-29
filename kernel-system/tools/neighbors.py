#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Predict first-seen function locations in this project's own linked kernels.

Only a confirmed prior association can vote. Neighbor sequences are formed
from ELF symbol tables without names of source files, line numbers or DWARF.
This is a replay of version history and never changes the displayed source.
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
import subprocess
from learn import ledger
from pathbook import unique, predict
from provenance import write_gz
from surface import ROOT, tag, read, load_gz, digest, save

SPAN=8
CLONE=re.compile(r"(?:\.(?:(?:part|isra|constprop|clone)\.\d+|cold(?:\.\d+)?))+$")


def stem(name):
    return CLONE.sub("",name)


def sections(elf,expected,cache):
    if digest(elf)!=expected:
        raise ValueError("different debug or module file")
    if expected in cache:
        return cache[expected]
    table=defaultdict(list)
    data=subprocess.check_output(["objdump","-tw",elf],text=True,errors="replace")
    for line in data.splitlines():
        row=line.split()
        if len(row)!=6 or row[2]!="F" or row[3]=="*UND*":
            continue
        address,b,_,section,size,name=row
        if name.startswith("__pfx_") or not int(size,16):
            continue
        table[section].append((int(address,16),name,int(size,16),b))
    blocks=[]
    for section,items in sorted(table.items()):
        # Equal-address functions supply no ordering evidence.
        mult=Counter(item[0] for item in items)
        seq=[(name,size,b,mult[a]==1) for a,name,size,b in sorted(items)]
        blocks.append(seq)
    # Reuse only byte-identical module lists inside this verification pass.
    if elf.suffix==".ko":
        cache[expected]=blocks
    return blocks


def capture(root,key,images,meta,features,cache):
    order=[]
    ranks={i:j for j,i in enumerate(sorted(features))}
    files=[("",images/key,meta["elf"])]
    for mod,rec in sorted(meta["modules"].items()):
        files.append((mod,root/"builds"/key/"modules"/mod,rec["sha256"]))
    used=set()
    for mod,file,sha in files:
        for block in sections(file,sha,cache):
            seq=[]
            for name,size,b,ordered in block:
                sym=mod,name
                if sym not in ranks:
                    seq.append(-1)
                    continue
                if features[sym]!=(size,b) or sym in used:
                    raise ValueError("symbol identity differs")
                used.add(sym)
                # Negative values below -1 represent ties. They can be tested
                # by clone name but never act as an ordering reference.
                seq.append(ranks[sym] if ordered else -2-ranks[sym])
            if seq:
                order.append(seq)
    if set(features)!=used:
        raise ValueError("missing ELF identities for "+key)
    return order


def propose(features,order,memory,families,arch,config,span=SPAN):
    identities=sorted(features)
    anchors={}
    candidates=set()
    for i,ident in enumerate(identities):
        known=memory.get(ident)
        if not known:
            candidates.add(i)
        else:
            path,_,_=predict(known,arch,config,*features[ident])
            if path:
                anchors[i]=path
    result={}
    seen=set()
    for seq in order:
        segment=set()
        for offset,token in enumerate(seq):
            if token==-1:
                continue
            i=token if token>=0 else -2-token
            if i<0 or i>=len(identities) or i in seen:
                raise ValueError("invalid symbol sequence")
            seen.add(i)
            mod,name=identities[i]
            segment.add(mod)
            if len(segment)>1:
                raise ValueError("a segment cannot cross modules")
            if i not in candidates:
                continue
            def neighbor(direction):
                if token<0:
                    return None
                for dist in range(1,span+1):
                    loc=offset+direction*dist
                    if loc<0 or loc>=len(seq):
                        break
                    j=seq[loc]
                    if j in anchors:
                        return j
                return None
            left,right=neighbor(-1),neighbor(1)
            linked=anchors[left] if left is not None and right is not None and anchors[left]==anchors[right] else None
            prior=families.get((mod,stem(name)),set())
            family=next(iter(prior)) if len(prior)==1 else None
            if len(prior)>1 or (family and linked and family!=linked):
                choice,kind=None,"conflict"
            elif family and linked:
                choice,kind=family,"both"
            elif family:
                choice,kind=family,"family"
            elif linked:
                choice,kind=linked,"neighbors"
            else:
                choice,kind=None,"no agreement"
            result[i]=[choice,kind,left,right,linked,family]
    if len(seen)!=len(features) or set(result)!=candidates:
        raise ValueError("incomplete prediction set")
    return result


def evaluate(entries,root=ROOT,images=None,check=False,recapture=False):
    from reliability import Filter
    selector=Filter(read(root/"config/location-policy.json"))
    memory=defaultdict(dict)
    families=defaultdict(set)
    previous=None
    cache={}
    reports=[]
    for entry in entries:
        key=entry["build"]
        meta=read(root/"builds"/key/"build.json")
        source=load_gz(root/"builds"/key/"index.json.gz")
        if (tag(source)!=entry["update"]["index"] or meta["image"]!=entry["update"]["image"]
                or entry["previous"]!=previous):
            raise ValueError("inconsistent version order")
        features,targets=unique(source["symbols"])
        del source
        identities=sorted(features)
        binary=root/"models/neighbors"/(key+".json.gz")
        frozen=load_gz(binary) if binary.is_file() else None
        if recapture or not frozen:
            if images is None:
                raise ValueError("matching debug files required for initial capture")
            order=capture(root,key,images,meta,features,cache)
        else:
            order=frozen["order"]
        arch=meta.get("arch","x86_64")
        answers=propose(features,order,memory,families,arch,meta["config"])
        doc=dict(build=key,ledger=entry["hash"],parent=previous,elf=meta["elf"],
                 identities=tag(identities),window=SPAN,order=order,
                 answers=[[i,*answers[i]] for i in sorted(answers)])
        # Freeze order and all guesses before consulting any current file labels.
        if not frozen and not check:
            binary.parent.mkdir(exist_ok=True,parents=True)
            write_gz(binary,doc)
        if (frozen or load_gz(binary))!=doc:
            raise ValueError("altered prediction record "+key)
        buckets=defaultdict(Counter)
        examples={}
        for i in sorted(answers):
            ident=identities[i]
            true=targets.get(ident)
            if not true:
                continue
            choice,method,left,right,linked,family=answers[i]
            cases=[("combined",choice),("family alone",family),("neighbors alone",linked),
                   ("modules" if ident[0] else "built-in",choice),(method,choice)]
            for sub,guess in cases:
                cell=buckets[sub]
                cell["tested"]+=1
                cell["offered"]+=int(bool(guess))
                cell["correct"]+=int(guess==true)
            if choice or method=="conflict":
                group="conflict" if not choice else "correct" if choice==true else "wrong"
                if len(examples.setdefault(group,[]))<6:
                    examples[group].append(dict(module=ident[0],name=ident[1],guess=choice,source=true,
                            method=method,left=identities[left][1] if left is not None else "",
                            right=identities[right][1] if right is not None else ""))
        for title in ("combined","family alone","neighbors alone","conflict"):
            c=buckets[title]
            c.update(tested=0,offered=0,correct=0)
        totals={name:dict(**cell,errors=cell["offered"]-cell["correct"],
                          abstained=cell["tested"]-cell["offered"]) for name,cell in sorted(buckets.items())}
        original=read(root/"analysis/locations"/(key+".json"))
        if original["scores"]["new"]["resolved"]!=totals["combined"]["tested"]:
            raise ValueError("different first-seen cohort")
        report=dict(build=key,ledger=entry["hash"],previous=previous,window=SPAN,
                    frozen=digest(binary),new=len(answers),scores=totals,examples=examples)
        path=root/"analysis/neighbors"/(key+".json")
        if check:
            if report!=read(path):
                raise ValueError("different neighbor scores")
        else:
            save(path,report)
        reports.append(report)
        selective=selector.evaluate(entry,arch,identities,answers,targets)
        selector.audit(root,key,selective,check)
        if (selective["errors"]+selective["wrong_withheld"]!=totals["combined"]["errors"]
                or selective["correct"]+selective["correct_withheld"]!=totals["combined"]["correct"]):
            raise ValueError("location counts fail to reconcile")
        # Only verified labels update the dictionary. Predictions never teach it.
        for ident,p in targets.items():
            size,binding=features[ident]
            shape=(arch,meta["config"],size,binding,p)
            state=memory[ident]
            state[shape]=state.get(shape,0)+1
            families[ident[0],stem(ident[1])].add(p)
        previous=entry["hash"]
        print("New identities",key,totals["combined"],flush=True)
    return reports


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--images",type=Path,help="folder of matching debug ELF files")
    p.add_argument("--check",action="store_true")
    p.add_argument("--recapture",action="store_true")
    a=p.parse_args()
    evaluate(ledger(ROOT),images=a.images,check=a.check,recapture=a.recapture)
