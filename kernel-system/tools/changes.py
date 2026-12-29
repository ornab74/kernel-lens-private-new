#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Infer performance features directly from matched compiler and workload records."""
from collections import Counter
from pathlib import Path
import argparse
import json
import numpy as np
from surface import ROOT, Surface, load_gz, save, read, tag, digest, rfloat
from learn import identity, ledger, score


def compare(root, key, ref="base"):
    base, current = [identity(root,k) for k in [ref,key]]
    if (current.get("arch","x86_64")!=base.get("arch","x86_64")
        or current["config"]!=base["config"]):
        raise ValueError("different architecture or kernel configuration")
    def table(n):
        rows=load_gz(root/"builds"/n/"index.json.gz")["symbols"]
        result={}
        for name,path,line,size,binding,module in rows:
            if module or not path:
                continue
            namekey=(name,path)
            result[namekey]=(line,size) if namekey not in result else None
        return result
    fst,snd=table(ref),table(key)
    scope=set(current["changed"])
    headers=sorted(p for p in scope if p.endswith(".h"))
    # A header can affect the compiler output of many translation units.
    # Mark only files with a recorded input edge in the actual Kbuild graph.
    consumers={}
    if headers:
        from deps import verify
        _,g=verify(root,key)
        for path in headers:
            for i in g["readers"][g["paths"][path]]:
                consumers.setdefault(g["sources"][i],[]).append(path)
    edits=[]
    ambiguous=0
    for k in sorted(fst.keys()|snd.keys()):
        if (k in fst and not fst[k]) or (k in snd and not snd[k]):
            ambiguous+=1
            continue
        l1,s1=fst.get(k,(None,None))
        l2,s2=snd.get(k,(None,None))
        if s1==s2:
            continue
        name,path=k
        kind="added" if s1 is None else "absent" if s2 is None else "resized"
        edits.append(dict(name=name,path=path,before=s1,after=s2,old_line=l1,new_line=l2,
                          kind=kind,changed_source=path in scope))
        if path in consumers:
            edits[-1]["header_dependency"]=consumers[path]
    return dict(build=key,baseline=ref,before=base["image"],after=current["image"],
                size_diff=current["text_bytes"]-base["text_bytes"],
                files=sorted(scope), summary=dict(Counter(e["kind"] for e in edits)),
                ambiguous=ambiguous, entries=edits)


def infer(s, comparison, limit=4):
    # Use only the two compiler indexes and original TRAINING traces. No
    # outcome, performance measurement or execution of the changed build.
    if not 1<=limit<=8:
        raise ValueError("feature budget")
    profile=load_gz(s.root/"results"/s.reference/"fields.json.gz")
    training=[s.ids[i] for i in s.train]
    after=[]
    mixed=(s.root/"results"/comparison["build"]/"compiler.json").is_file() if comparison.get("build") else False
    for e in comparison["entries"]:
        name=e["name"]
        if comparison["files"] and not mixed and not (e["changed_source"] or e.get("header_dependency")):
            continue
        if (not e["before"] or not profile["loc"].get(name)
                or profile["loc"][name][0] != e["path"]):
            continue
        hits=sum(profile["counts"][job].get(name,0) for job in training)
        if hits:
            after.append(dict(symbol=name,training_calls=hits,file=e["path"],kind=e["kind"]))
    after.sort(key=lambda d:(-d["training_calls"],d["symbol"]))
    return dict(budget=limit,original_inputs=s.input_hash,compilation=tag(comparison),
                training=training,eligible=len(after),selected=after[:limit],
                features=[[x["symbol"]] for x in after[:limit]])


def review(n, s):
    c=compare(s.root,n,s.reference)
    item=infer(s,c)
    measured=read(s.root/"results"/n/"outcomes.json")
    if item["features"]:
        s.actions["automatic"]={"features":item["features"]}
        labels=np.asarray([measured["workloads"][name]["change_pp"] for name in s.ids])
        fit=s.fit(["automatic"],s.train,labels[s.train],measured["repeats"])
        item.update(model=fit, retrospect=score(s,fit,labels),
                    design=s.design("automatic")["selected"])
    dest=s.root/"analysis"/n
    save(dest/"binary.json",c)
    save(dest/"anchors.json",item)
    print(n,c["summary"],"automatic",item["features"],
          "retrospective MAE",item.get("retrospect",{}).get("mae_pp"),flush=True)
    return c,item


def all_changes(root=ROOT):
    entries=ledger(root)
    surfaces={}
    summary=[]
    for item in entries:
        if item["update"]["role"] in ("baseline","coverage","module"):
            continue
        ref=item["update"]["parent"]
        build=item["build"]
        if ref=="plainbase":
            c=compare(root,build,ref)
            a=dict(compilation=tag(c),selected=[],features=[],reason="Function-entry profiling is disabled in this control")
            save(root/"analysis"/build/"binary.json",c)
            save(root/"analysis"/build/"anchors.json",a)
        else:
            if ref not in surfaces:
                surfaces[ref]=Surface(root,ref)
            c,a=review(build,surfaces[ref])
        summary.append(dict(build=build,ledger=item["hash"],comparison=tag(c),anchors=tag(a)))
    out=root/"analysis"/"checkpoints"/(entries[-1]["hash"]+".json")
    save(out,dict(ledger=entries[-1]["hash"],records=summary))
    return summary


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,default=ROOT)
    all_changes(parser.parse_args().root)
