#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Learn source-file associations in revision order for this lab's own kernels.

Each test input has only the module, function name, binding, size and build
configuration. Paths and lines stay out of predict(). The browser always
uses confirmed debug mappings for navigation. These predictions are scored
separately to make mistakes, missing evidence and domain shifts visible.
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
from provenance import write_gz
from surface import ROOT, read, tag, digest, load_gz, save


def unique(rows):
    counts=Counter((r[5],r[0]) for r in rows)
    ids={(r[5],r[0]):(r[3],r[4]) for r in rows if counts[(r[5],r[0])]==1}
    targets={(r[5],r[0]):r[1] for r in rows if counts[(r[5],r[0])]==1 and r[1]}
    return ids,targets


def predict(memory,arch,config,size,binding):
    """Categorical nearest neighbours, with a unanimous vote in the closest cell."""
    if not memory:
        return None,"new",0
    top=-1
    paths=set()
    support=0
    for (a,c,n,b,p),count in memory.items():
        level=8*int(a==arch)+4*int(c==config)+2*int(n==size)+int(b==binding)
        if level>top:
            top=level
            paths.clear()
            support=0
        if level==top:
            paths.add(p)
            support+=count
    domain=("other_arch" if top<8 else "other_config" if top<12 else
            "same_shape" if top==15 else "same_config")
    if len(paths)!=1:
        return None,"conflict",support
    return next(iter(paths)),domain,support


def restore(root,row,meta,previous):
    """Restore one previous build from its registered labels without re-scoring it."""
    key=row["build"]
    path=root/"models/locations"/(key+".json.gz")
    report=read(root/"analysis/locations"/(key+".json"))
    delta=load_gz(path)
    parent=row["previous"]
    if (delta["ledger"]!=row["hash"] or delta["parent"]!=parent or delta["build"]!=key
            or delta["config"]!=meta["config"] or delta["arch"]!=meta.get("arch","x86_64")
            or report["ledger"]!=row["hash"] or report["build"]!=key or report["previous"]!=parent
            or report["index"]!=row["update"]["index"] or report["model_file"]!=digest(path)
            or report["model_delta"]!=tag(delta)):
        raise ValueError("different previous location update "+key)
    # Never take the model's own estimates as supervision. Reconstruct every
    # label from the actual verified index, then require the same stored delta.
    table=load_gz(root/"builds"/key/"index.json.gz")
    if tag(table)!=row["update"]["index"] or meta["image"]!=row["update"]["image"]:
        raise ValueError("different registered mapping "+key)
    current={}
    for name,file,_,size,binding,module in table["symbols"]:
        identity=(module,name)
        current[identity]=(size,binding,file) if file and identity not in current else None
    del table
    latest={i:v for i,v in current.items() if v is not None}
    del current
    changed={i:v for i,v in latest.items() if previous.get(i)!=v}
    removed=previous.keys()-latest.keys()
    if (len(delta["removed"])!=len(removed) or len(delta["changed"])!=len(changed)
            or report["training_rows"]!=len(latest)
            or report["dropped"]!=len(removed) or report["updated"]!=len(changed)):
        raise ValueError("incomplete previous location update "+key)
    for identity in delta["removed"]:
        if tuple(identity) not in removed:
            raise ValueError("unknown previous removal "+key)
        removed.remove(tuple(identity))
    for m,n,z,b,p in delta["changed"]:
        if changed.pop((m,n),None)!=(z,b,p):
            raise ValueError("different previous location label "+key)
    return report,latest


def learn(rows,root=ROOT,check=False,quiet=False,incremental=False):
    if incremental and check:
        raise ValueError("verification requires a full replay")
    # A distinct training sample is a resolved name that occurs only once
    # in this build and module. Count repetitions in a compact histogram.
    states=defaultdict(dict)
    previous={}
    parent=None
    summary=[]
    for row in rows:
        key=row["build"]
        meta=read(root/"builds"/key/"build.json")
        arch,cfg=meta.get("arch","x86_64"),meta["config"]
        if incremental and len(summary)<len(rows)-1:
            if row["previous"]!=parent:
                raise ValueError("different parent in the location model")
            cached,previous=restore(root,row,meta,previous)
            for i,(size,binding,path) in previous.items():
                entry=states[i]
                token=(arch,cfg,size,binding,path)
                entry[token]=entry.get(token,0)+1
            parent=row["hash"]
            summary.append(cached)
            continue
        labels=load_gz(root/"builds"/key/"index.json.gz")
        if (tag(labels)!=row["update"]["index"] or meta["image"]!=row["update"]["image"] or
                row["previous"]!=parent):
            raise ValueError("changed path learning inputs")
        samples=labels["symbols"]
        features,targets=unique(samples)
        duplicate=len(samples)-len(features)
        del labels,samples
        # Predictions for all unique names are made before the targets are
        # consulted. Sort explicitly so input order cannot supply a path clue.
        guesses={i:predict(states.get(i),arch,cfg,*features[i]) for i in sorted(features)}
        proof=tag([[*i,*features[i],*guesses[i]] for i in guesses])
        scores=defaultdict(Counter)
        misses=[]
        for identity,path in targets.items():
            estimate,group,support=guesses[identity]
            size,binding=features[identity]
            previous_row=previous.get(identity)
            bins=["all",group]
            if path in meta["changed"]:
                bins.append("edited")
            if previous_row and previous_row[0]!=size:
                bins.append("size_transition")
            if path in meta["changed"] and (not previous_row or previous_row[0]!=size):
                bins.append("edited_and_new_size")
            if estimate and estimate!=path:
                misses.append([*identity,estimate,path,group,support])
            for name in bins:
                s=scores[name]
                s["resolved"]+=1
                if estimate is not None:
                    s["guessed"]+=1
                    s["correct"]+=int(estimate==path)
                if previous_row:
                    s["last_guessed"]+=1
                    s["last_correct"]+=int(previous_row[-1]==path)
        table={}
        for name in ("all","same_shape","same_config","other_config","other_arch","new",
                     "conflict","edited","size_transition","edited_and_new_size"):
            c=scores[name]
            table[name]=dict(resolved=c["resolved"],guessed=c["guessed"],correct=c["correct"],
                             errors=c["guessed"]-c["correct"],abstained=c["resolved"]-c["guessed"],
                             previous=c["last_guessed"],previous_correct=c["last_correct"])
        # Add this build's verified labels only after scoring. The stored
        # delta lets a reader reconstruct the entire labelled revision.
        latest={i:(*features[i],path) for i,path in targets.items()}
        added=[[*i,*latest[i]] for i in sorted(latest) if previous.get(i)!=latest[i]]
        removed=[list(i) for i in sorted(set(previous)-set(latest))]
        delta=dict(parent=parent,ledger=row["hash"],build=key,arch=arch,config=cfg,
                   changed=added,removed=removed)
        path=root/"models/locations"/(key+".json.gz")
        if not check and not path.exists():
            path.parent.mkdir(parents=True,exist_ok=True)
            write_gz(path,delta)
        if load_gz(path)!=delta:
            raise ValueError("modified location update "+key)
        for i,(size,binding,file) in latest.items():
            entry=states[i]
            token=(arch,cfg,size,binding,file)
            entry[token]=entry.get(token,0)+1
        record=dict(build=key,ledger=row["hash"],previous=parent,index=meta["index_hash"],
                    predictions=proof,model_delta=tag(delta),model_file=digest(path),
                    rows=meta["functions"],duplicate_records=duplicate,
                    no_target=len(features)-len(targets),training_rows=len(targets),
                    identities_after=len(states),updated=len(added),dropped=len(removed),
                    scores=table,wrong_paths=sorted(misses))
        out=root/"analysis/locations"/(key+".json")
        if check:
            if record!=read(out):
                raise ValueError("different path learning scores "+key)
        else:
            save(out,record)
        summary.append(record)
        parent=row["hash"]
        previous=latest
        if not quiet:
            a=table["all"]
            e=table["edited"]
            print(key,"correct / predicted / eligible",a["correct"],a["guessed"],a["resolved"],
                  "edited",e["correct"],e["guessed"],e["resolved"],"errors",a["errors"],flush=True)
    return summary


if __name__=="__main__":
    from learn import ledger
    p=argparse.ArgumentParser()
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    learn(ledger(ROOT),check=args.check)
