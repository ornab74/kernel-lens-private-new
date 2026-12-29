#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Forecast source entry lines for the lab's own builds and score only against verified indexes."""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re
import sys
from learn import ledger
from line_model import (Context, Observation, Point, Versions, REG, TERMS, proposals, choose,
                        train, feedback)
from neighbors import sections
from provenance import ROOT, canon, digest, load_gz, write_gz
from surface import read, save, tag

HOME=Path("models/line-transfer")
DETAIL=Path("analysis/line-transfer")
PLAN=HOME/"plan.json"
POLICY=HOME/"policy.json"
PROGRAMS=("tools/line_model.py","tools/line_transfer.py","tools/neighbors.py")
METHODS=("last","nearest","learned")
GROUPS=("all","new","returning","built_in","module","architecture","edited",
        "transition","choice","missed_all")
FIELDS=("module","name","prior","from","to","choice","last","nearest","learned","truth")
EXAMPLES=32


def put(path,document,write,packed=False):
    if write and not path.exists():
        path.parent.mkdir(exist_ok=True,parents=True)
        (write_gz if packed else save)(path,document)
    if tag((load_gz if packed else read)(path))!=tag(document):
        raise ValueError("different record "+str(path))


def rule(root,plan):
    return dict(plan=tag(plan),scripts={k:digest(root/k) for k in PROGRAMS},
                terms=list(TERMS),regularization=REG,methods=list(METHODS),groups=list(GROUPS),
                design="Unique named function per module, positive size, defined and not a prefix label",
                target="Exact file and entry line in the verified Linux release or a reviewed edit",
                exclusions="Unknown and generated locations supply no labels. Duplicate identities are excluded.",
                tie="Architecture-first candidate after text alignment, then lexical file and line",
                fields=list(FIELDS),other_examples=EXAMPLES)


def checked_keys(root,plan,records):
    n=plan["first"]
    if len(records)<n or records[n-1]["hash"]!=plan["head"] or [r["build"] for r in records[:n]]!=plan["history"]:
        raise ValueError("different training prefix")
    recorded=[r["build"] for r in records]
    later=[k for k in recorded if k in plan["evaluation"]]
    if later!=plan["evaluation"][:len(later)]:
        raise ValueError("evaluation builds out of order")
    return recorded


def bytes_context(root,keys,source,archive):
    release=load_gz(root/"config/release.json.gz")["files"]
    versions={}
    inputs={}
    for key in keys:
        if not re.fullmatch(r"[a-z][a-z0-9_-]*",key):
            raise ValueError("expected a build key")
        folder=root/"builds"/key
        meta=read(folder/"build.json")
        changes={}
        for path in meta["changed"]:
            if path not in release or path.startswith("/") or ".." in Path(path).parts:
                raise ValueError("unknown revision input")
            version=meta["delta"][path]
            data=(folder/"source"/path).read_bytes()
            if hashlib.sha256(data).hexdigest()!=version or version==release[path][1]:
                raise ValueError("different source edit "+path)
            versions[path,version]=data
            changes[path]=version
        if set(changes)!={p for p in meta["delta"] if not p.startswith("@build/")}:
            raise ValueError("incomplete change list")
        inputs[key]=Context(key,meta.get("arch","x86_64"),meta["config"],changes)
    needed={p for p,_ in versions}
    if source:
        base={p:(source/p).read_bytes() for p in needed}
    else:
        from verify import stream
        base=stream(archive or root/"linux-6.12.123.tar.gz",needed)
    for p,v in base.items():
        if hashlib.sha256(v).hexdigest()!=release[p][1]:
            raise ValueError("expected the release edition of "+p)
        versions[p,None]=v
    edition=Versions(lambda path,h:versions[path,h])
    return release,inputs,edition


def symbols(rows):
    # No debug attributes are part of the input. The sort order discards layout.
    items={}
    n=0
    for mod,name,size,binding in rows:
        n+=1
        key=mod,name
        if size<=0 or not binding:
            raise ValueError("invalid function")
        items[key]=None if key in items else (size,binding)
    unique={k:v for k,v in items.items() if v is not None}
    return unique,n-len(unique)


def from_binary(root,key,meta,images):
    folder=root/"builds"/key
    if digest(folder/meta.get("boot_file","bzImage"))!=meta["image"]:
        raise ValueError("changed boot artifact")
    files=[("",images/key,meta["elf"])]
    files.extend((p,folder/"modules"/p,v["sha256"]) for p,v in sorted(meta["modules"].items()))
    # sections reads the symbol table. Neither addresses nor ordering survive symbols().
    return symbols((mod,name,size,binding) for mod,path,h in files
                   for section in sections(path,h,{}) for name,size,binding,_ in section)


def verified_index(root,entry,meta):
    table=load_gz(root/"builds"/entry["build"]/"index.json.gz")
    if not (entry["update"]["image"]==meta["image"] and
            entry["update"]["index"]==meta["index_hash"]==tag(table)):
        raise ValueError("unrecognized mapping table")
    return table


def split(table):
    return symbols((m,n,z,b) for n,_,_,z,b,m in table["symbols"])


def labels(table,features,release,context):
    targets={}
    missing=generated=0
    for name,path,line,_,_,mod in table["symbols"]:
        key=mod,name
        if key not in features:
            continue
        if not path or line<=0:
            missing+=1
        elif path.startswith("@build/"):
            generated+=1
        else:
            if path not in release or table["sources"].get(path)!=context.changes.get(path,release[path][1]):
                raise ValueError("unexpected source hash "+path)
            targets[key]=Point(sys.intern(path),line)
    if len(targets)+missing+generated!=len(features):
        raise ValueError("population mismatch")
    return targets,missing,generated


def location_row(identifier,p,truth,contexts,target):
    if not p:
        return [*identifier,None,None,None,0,None,None,None,list(truth)]
    context=contexts[p.prior]
    path=p.last.path
    return [*identifier,context.key,context.changes.get(path),target.changes.get(path),
            len(p.options),list(p.last),list(p.nearest),list(p.learned),list(truth)]


def predict(features,history,contexts,target,editions,weights):
    """The only feature arguments here are from the current symbol table and source inputs."""
    guessed={}
    token=hashlib.sha256()
    chunk=[]
    for name in sorted(features):
        size,binding=features[name]
        p=choose(proposals(history.get(name),contexts,target,size,binding,editions),weights)
        if p:
            guessed[name]=p
        chunk.append([*name,size,binding,p])
        if len(chunk)==1024:
            token.update(canon(chunk))
            chunk.clear()
    if chunk:
        token.update(canon(chunk))
    return guessed,token.hexdigest()


def evaluate(features,guessed,targets,contexts,target,focus):
    feedback_rows=Counter()
    scores={k:Counter() for k in GROUPS}
    records=[]
    extras=[]
    for name,truth in targets.items():
        p=guessed.get(name)
        groups=["all","built_in" if not name[0] else "module"]
        edited=truth.path in target.changes
        if edited:
            groups.append("edited")
        if p is None:
            groups.append("new")
            for key in groups:
                scores[key]["tested"]+=1
            if truth.path in focus:
                records.append(location_row(name,None,truth,contexts,target))
            continue
        groups.append("returning")
        if p.cross_arch:
            groups.append("architecture")
        if p.version_changed:
            groups.append("transition")
        if p.matrix:
            groups.append("choice")
        if truth not in p.options:
            groups.append("missed_all")
        feedback(feedback_rows,p,truth)
        markers=["tested","offered"]
        for method in METHODS:
            v=getattr(p,method)
            if v==truth:
                markers.append(method)
            elif v.path==truth.path:
                markers.append(method+"_line")
            else:
                markers.append(method+"_file")
        for key in groups:
            scores[key].update(markers)
        if truth.path in focus or p.last.path in focus:
            records.append(location_row(name,p,truth,contexts,target))
        elif len(extras)<EXAMPLES and p.matrix and p.nearest!=p.learned:
            extras.append(location_row(name,p,truth,contexts,target))
    out={}
    for key,s in scores.items():
        out[key]=dict(tested=s["tested"],offered=s["offered"],abstained=s["tested"]-s["offered"])
        for method in METHODS:
            out[key][method]=dict(exact=s[method],wrong_line=s[method+"_line"],wrong_file=s[method+"_file"])
            if sum(out[key][method].values())!=s["offered"]:
                raise ValueError("incorrect error accounting")
    if out["returning"]["tested"]+out["new"]["tested"]!=len(targets):
        raise ValueError("incorrect cohort size")
    examples=sorted(records+extras,key=lambda r:(r[0],r[1]))
    return out,feedback_rows,examples


def encode_counts(counts):
    return [[[list(v) for v in x],t,n] for (x,t),n in sorted(counts.items())]


def decode_counts(rows):
    return Counter({(tuple(tuple(v) for v in x),t):n for x,t,n in rows})


def assimilate(history,features,truth,idx):
    for key,value in truth.items():
        history.setdefault(key,[]).append(Observation(idx,*features[key],*value))


def walk(root=ROOT,records=None,source=None,archive=None,images=None,next_key=None,
         check=False,recompute=False,retro=False):
    if records is None:
        records=ledger(root)
    plan=read(root/PLAN)
    previous_keys=checked_keys(root,plan,records)
    if next_key is not None:
        pending=[k for k in plan["evaluation"] if k not in previous_keys]
        if not pending or pending[0]!=next_key or not images or check or retro:
            raise ValueError("select the next unregistered study build with its debug image")
    policy=rule(root,plan)
    put(root/POLICY,policy,not check)
    keys=previous_keys+([next_key] if next_key else [])
    release,inputs,editions=bytes_context(root,keys,source,archive)
    focus={p for k in plan["history"] for p in inputs[k].changes}
    state={}
    contexts=[]
    counts=Counter()
    after=None
    prior=None
    docs={}
    for index,key in enumerate(keys):
        subject=inputs[key]
        focus.update(subject.changes)
        final=key==next_key
        entry=None if final else records[index]
        unlock=root/HOME/key/"forecast.json"
        results=root/HOME/key/"scored.json"
        details=root/DETAIL/(key+".json.gz")
        meta=read(root/"builds"/key/"build.json")
        warm=key not in plan["evaluation"]
        if not final and not warm and not unlock.is_file() and not retro:
            raise ValueError("no forecast recorded before registration of "+key)
        if final and results.exists():
            raise ValueError("cannot forecast a scored build")
        cached=not final and not check and not recompute and results.is_file()
        use_image=images is not None and not warm and not cached
        table=None
        if use_image:
            features,dup=from_binary(root,key,meta,images)
        else:
            table=verified_index(root,entry,meta)
            features,dup=split(table)
        if len(features)+dup!=meta["functions"]:
            raise ValueError("incomplete symbol table")
        if not cached:
            mode="history" if warm else ("replay" if retro and not unlock.is_file() else
                                         read(unlock)["mode"] if unlock.is_file() else "before registration")
            if mode not in ("history","before registration","replay") or (mode=="history")!=warm:
                raise ValueError("unexpected forecast status")
            weights=train(counts)
            guesses,signature=predict(features,state,contexts,subject,editions,weights)
            frozen=dict(build=key,prior=prior,policy=tag(policy),previous=after,mode=mode,
                        image=meta["image"],elf=meta["elf"],modules=tag(meta["modules"]),
                        context=list(subject),eligible=len(features),excluded_duplicate=dup,
                        offered=len(guesses),seen=len(state),weights=weights,
                        comparisons=sum(counts.values()),predictions=signature)
            put(unlock,frozen,not check)
            print("Projected",key,len(guesses),"/",len(features),"unique identities",signature,flush=True)
            if final:
                return frozen
            if table is None:
                table=verified_index(root,entry,meta)
                observed,dropped=split(table)
                if dropped!=dup or observed!=features:
                    raise ValueError("independent symbol table and verification index differ")
                del observed
        truth,missing,generated=labels(table,features,release,subject)
        del table
        if cached:
            frozen=read(unlock)
            doc=read(results)
            if (frozen["prior"]!=prior or frozen["previous"]!=after or frozen["policy"]!=tag(policy)
                or doc["ledger"]!=entry["hash"] or doc["forecast"]!=tag(frozen) or
                doc["details"]!=digest(details) or doc["context"]!=list(subject) or
                doc["tested"]!=len(truth) or doc["build"]!=key or doc["image"]!=meta["image"]):
                raise ValueError("different saved history "+key)
            counts.update(decode_counts(load_gz(details)["feedback"]))
            if doc["weights"]!=train(counts):
                raise ValueError("different cumulative model")
        else:
            scores,delta,examples=evaluate(features,guesses,truth,contexts,subject,focus)
            del guesses
            counts.update(delta)
            pack=dict(build=key,examples=examples,feedback=encode_counts(delta))
            put(details,pack,not check,True)
            doc=dict(build=key,ledger=entry["hash"],image=meta["image"],context=list(subject),
                     forecast=tag(frozen),details=digest(details),cohorts=scores,
                     tested=len(truth),generated=generated,unresolved=missing,
                     new_comparisons=sum(delta.values()),total_comparisons=sum(counts.values()),
                     weights=train(counts))
            put(results,doc,not check)
            v=scores["returning"]
            print("Scored",key,v["tested"],"returning",*(v[m]["exact"] for m in METHODS),
                  "updated on",sum(delta.values()),flush=True)
        assimilate(state,features,truth,index)
        del features,truth
        contexts.append(subject)
        docs[key]=doc
        prior=entry["hash"]
        after=tag(doc)
    return docs


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    src=ap.add_mutually_exclusive_group()
    src.add_argument("--source",type=Path)
    src.add_argument("--archive",type=Path)
    ap.add_argument("--images",type=Path)
    ap.add_argument("--next",dest="next_key")
    ap.add_argument("--check",action="store_true")
    ap.add_argument("--recompute",action="store_true")
    ap.add_argument("--retro",action="store_true",help="label any missing evaluation forecasts as retrospective")
    args=ap.parse_args()
    if args.retro and (args.check or args.next_key):
        ap.error("retrospective replay is a separate operation")
    walk(**vars(args))
