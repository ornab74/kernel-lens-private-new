#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Persist the training state of the source-assisted file ranker after each build.

All decisions and model fitting use the original localizer. A restored name
or file only affects novelty and deduplication. It can never become a source
candidate unless it is present in the incoming build's own compiler inputs.
"""
import argparse
from collections import ChainMap
from pathlib import Path
from time import process_time

from learn import ledger
import localizer as rank
from provenance import ROOT, digest, load_gz, write_gz
from surface import read, save, tag

HOME=Path("models/rank-state")
MODEL=Path("models/localizer")
RESULTS=Path("analysis/localizer")


def collect(state,seen,versions,catalog):
    """Only new example identities and changed source digests consume space."""
    changes=dict(observations=sorted(x.hex() for x in state.observations-seen.observations),
                 identities=[list(p) for p in sorted(state.identities-seen.identities)],
                 files=sorted(state.files-seen.files),
                 versions={p:sha for p,sha in versions.items() if catalog.get(p)!=sha})
    seen.observations.update(state.observations)
    seen.identities.update(state.identities)
    seen.files.update(state.files)
    catalog.update(changes["versions"])
    return changes


def restore(state,catalog,doc,changes):
    """Reconstruct the fitted ranker using previously verified training counts."""
    observations={bytes.fromhex(x) for x in changes["observations"]}
    identities={tuple(p) for p in changes["identities"]}
    files=set(changes["files"])
    if (len(changes["observations"])!=len(observations) or any(len(o)!=32 for o in observations)
        or len(changes["identities"])!=len(identities) or any(len(p)!=2 for p in identities)
        or len(files)!=len(changes["files"]) or state.files & files or state.identities & identities
        or state.observations & observations or len(state.observations)!=doc["candidates_before"]
        or len(observations)!=doc["added"] or doc["predecessor"]!=state.prior
        or doc["weights_used"]!=state.weights):
        raise ValueError("inconsistent additions to source training state")
    if any(catalog.get(p)==sha or len(sha)!=64 for p,sha in changes["versions"].items()):
        raise ValueError("invalid change to source versions")
    counts={bits:[positive,total] for bits,positive,total in doc["training"]}
    if (rank.learn(counts)!=doc["weights_after"] or len(counts)!=len(doc["training"]) or
        any(k not in counts or counts[k][0]<p or counts[k][1]-counts[k][0]<n-p
            for k,(p,n) in state.groups.items())):
        raise ValueError("inconsistent source model counts")
    state.groups.update(counts)
    state.identities.update(identities)
    state.modules.update(module for module,_ in identities if module)
    state.files.update(files)
    state.observations.update(observations)
    state.weights=doc["weights_after"]
    state.prior=tag(doc)
    catalog.update(changes["versions"])


def policy(root):
    return dict(version=1,model=tag(rank.POLICY),release=digest(root/"config/release.json.gz"),
                code={k:digest(root/"tools"/k) for k in ("localizer.py","neighbors.py")})


def header(root,item,doc,changes,previous,protocol):
    key=item["build"]
    return dict(build=key,ledger=item["hash"],previous=previous,protocol=tag(protocol),
                model=tag(doc),delta=tag(changes),compiler=digest(root/"dependencies"/(key+".json")),
                names=len(changes["identities"]),files=len(changes["files"]),
                observations=len(changes["observations"]),versions=len(changes["versions"]))


def existing(root,entries,protocol):
    if read(root/HOME/"policy.json")!=protocol:
        raise ValueError("different incremental source model")
    earlier=rank.validate(root,entries)
    state=rank.History()
    prior=None
    catalog={}
    for item,doc in zip(entries,earlier,strict=True):
        k=item["build"]
        changes=load_gz(root/HOME/(k+".json.gz"))
        head=header(root,item,doc,changes,prior,protocol)
        if read(root/HOME/(k+".json"))!=head:
            raise ValueError("source ranker snapshot differs for "+k)
        restore(state,catalog,doc,changes)
        prior=tag(head)
    return state,catalog,prior


def apply(state,index,catalog,item,table,meta):
    key=item["build"]
    signature=index.prepare(key,meta,table)
    # A source path might have been seen earlier but be absent in this build.
    # Preserve its historical version only for deduplicating the training
    # examples. Keep prepare()'s live lexical cache independent of history.
    loaded=index.versions
    index.versions=ChainMap(loaded,catalog)
    try:
        return state.step(key,item,index,table["symbols"],meta,signature)
    finally:
        index.versions=loaded


def store_block(path,data,check):
    if not check and not path.exists():
        write_gz(path,data)
    if load_gz(path)!=data:
        raise ValueError("source ranker data changed in "+str(path))


def store_doc(path,doc,check):
    if not check:
        save(path,doc)
    if read(path)!=doc:
        raise ValueError("source ranker replay changed in "+str(path))


def advance(entries,source=None,archive=None,root=ROOT,check=False,full=False):
    start=process_time()
    protocol=policy(root)
    folder=root/HOME
    if not check:
        (root/RESULTS).mkdir(exist_ok=True,parents=True)
    store_doc(root/MODEL/"policy.json",rank.POLICY,check)
    store_doc(folder/"policy.json",protocol,check)
    n=0
    if not full and not check:
        for item in entries:
            if not (folder/(item["build"]+".json")).is_file():
                break
            n+=1
    state,catalog,prior=existing(root,entries[:n],protocol)
    print("Restored",n,"of",len(entries),"builds in",round(process_time()-start,3),"CPU s",flush=True)
    seen=rank.History()
    seen.observations.update(state.observations)
    seen.identities.update(state.identities)
    seen.files.update(state.files)
    index=rank.Inputs(root,source,archive,entries[n:]) if n<len(entries) else None
    for item in entries[n:]:
        key=item["build"]
        subject=root/"builds"/key
        meta=read(subject/"build.json")
        table=load_gz(subject/"index.json.gz")
        if (meta["image"]!=item["update"]["image"] or tag(table)!=item["update"]["index"]
            or meta["index_hash"]!=item["update"]["index"] or meta["changed"]!=item["update"]["changed"]):
            raise ValueError("unregistered binary index "+key)
        doc,examples=apply(state,index,catalog,item,table,meta)
        del table
        store_doc(root/MODEL/(key+".json"),doc,check)
        store_block(root/RESULTS/(key+".json.gz"),examples,check)
        changes=collect(state,seen,index.versions,catalog)
        head=header(root,item,doc,changes,prior,protocol)
        store_block(folder/(key+".json.gz"),changes,check)
        store_doc(folder/(key+".json"),head,check)
        prior=tag(head)
        print(key,"new identities",head["names"],"distinct examples added",head["observations"],
              "cumulative CPU seconds",round(process_time()-start,3),flush=True)
        del changes,examples
    return rank.validate(root,entries)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    opt=p.add_mutually_exclusive_group()
    opt.add_argument("--source",type=Path)
    opt.add_argument("--archive",type=Path)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--check",action="store_true",help="replay all labels and check all snapshots")
    mode.add_argument("--full",action="store_true",help="replay all labels and add any missing snapshots")
    p.add_argument("--review",action="store_true",help="also update or check the assignment review order")
    args=p.parse_args()
    records=ledger(ROOT)
    advance(records,args.source,args.archive,check=args.check,full=args.full)
    if args.review:
        import review_order
        review_order.run(records,check=args.check)
        print("Checked review records through",records[-1]["build"],flush=True)
