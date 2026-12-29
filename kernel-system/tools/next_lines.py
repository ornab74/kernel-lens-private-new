#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Freeze source proposals for a reviewed local build before adding its labels to history."""
import argparse
from pathlib import Path
import re

from learn import ledger
import line_transfer as model
from surface import ROOT,digest,read,save,tag


def filename(key):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{1,31}",key):
        raise ValueError("expected the name of a lab build")
    return Path("models")/key/"before-lines.json"


def project(root,entries,key,images,source=None,archive=None):
    """Only the previous revisions' verified indexes are opened here."""
    from line_panel import review
    keys=[row["build"] for row in entries]
    if not entries or key in keys:
        raise ValueError("require a nonempty training history ending before this build")
    filename(key)
    docs=review(root,entries)
    policy=read(root/model.POLICY)
    release,inputs,editions=model.bytes_context(root,keys+[key],source,archive)
    target=inputs[key]
    meta=read(root/"builds"/key/"build.json")
    # Decode only the current symbol table. The post-test replay must prove
    # agreement with the original index, using the same canonical digest.
    features,duplicates=model.from_binary(root,key,meta,images)
    if len(features)+duplicates!=meta["functions"]:
        raise ValueError("incomplete symbol table")
    history={}
    contexts=[]
    for i,item in enumerate(entries):
        prev=item["build"]
        older=read(root/"builds"/prev/"build.json")
        table=model.verified_index(root,item,older)
        seen,_=model.split(table)
        # Only retain histories for identities in the target. The choice rule
        # conditions on a single identity. Global weights use all older labels.
        truth,_,_=model.labels(table,seen,release,inputs[prev])
        filtered={identity:point for identity,point in truth.items() if identity in features}
        model.assimilate(history,seen,filtered,i)
        contexts.append(inputs[prev])
        del truth,seen,table,filtered
    before=docs[keys[-1]]["after"]
    guesses,signature=model.predict(features,history,contexts,target,editions,before["weights"])
    if set(guesses)!=set(history):
        raise ValueError("an identity with no prior location must be withheld")
    # Preserve the forecast for every entry whose proposed file was edited.
    # Unseen functions never acquire labels from the current source index.
    examples=[]
    for (part,name),p in sorted(guesses.items()):
        if any(v.path in target.changes for v in p.options):
            examples.append(dict(module=part,name=name,prior=keys[p.prior],last=list(p.last),
                                 nearest=list(p.nearest),learned=list(p.learned)))
    return dict(schema=1,build=key,prior=entries[-1]["hash"],policy=tag(policy),previous=tag(before),
                image=meta["image"],elf=meta["elf"],modules=tag(meta["modules"]),
                context=list(target),eligible=len(features),excluded_duplicate=duplicates,
                offered=len(guesses),weights=before["weights"],comparisons=before["total_comparisons"],
                predictions=signature,examples=examples)


def compare(frozen,record):
    """Match the stored prospective digest to a subsequent chronological replay."""
    if (frozen.get("schema")!=1 or not isinstance(frozen.get("examples"),list)
            or set(frozen)-{"schema","examples"}!=set(record)-{"mode","seen"}
            or any(record[k]!=v for k,v in frozen.items() if k not in ("schema","examples"))):
        raise ValueError("pre-registration source proposals differ from replay")


def verified(root,entry,projection):
    rel=filename(entry["build"])
    expected=entry["files"].get(str(rel))
    if expected is None:
        if (root/rel).exists():
            raise ValueError("source proposals were added after registration")
        return None
    if digest(root/rel)!=expected:
        raise ValueError("different stored source forecast")
    doc=read(root/rel)
    compare(doc,projection)
    return doc


def freeze(root,key,source,images):
    from line_panel import assemble,ready
    entries=ledger(root)
    if not (root/model.PLAN).exists() or not ready(root,entries):
        assemble(root,source,images)
    if key in read(root/model.PLAN)["evaluation"]:
        raise ValueError("use line_transfer.py for the original study")
    path=root/filename(key)
    if (root/model.HOME/key/"scored.json").exists():
        raise ValueError("this revision has already been scored")
    doc=project(root,entries,key,images,source)
    save(path,doc)
    print("Locked",key,doc["offered"],"line estimates from",len(entries),
          "earlier revisions before registration",doc["predictions"],flush=True)
    return doc


def verify_independent(root,entries,images,source=None,archive=None):
    for i,entry in enumerate(entries):
        key=entry["build"]
        rel=filename(key)
        if str(rel) in entry["files"]:
            old=read(root/rel)
            if old!=project(root,entries[:i],key,images,source,archive):
                raise ValueError("different independent symbol projection for "+key)
            print("Recomputed independent source forecast",key,old["offered"],flush=True)


def inspect(root,key,name):
    """Strictly a proposal for a local, already built experiment."""
    doc=read(root/filename(key))
    if doc["build"]!=key or doc["image"]!=read(root/"builds"/key/"build.json")["image"]:
        raise ValueError("different build")
    print("Proposals only. Verify with the compiler before using these locations.")
    rows=[r for r in doc["examples"] if not name or name==r["name"]]
    if not rows:
        print("No proposed match in the edited files.")
    for r in rows:
        part=r["module"] or "vmlinux"
        print(part,r["name"],"from",r["prior"],"proposed",*r["learned"],"last",*r["last"],
              "aligned",*r["nearest"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build")
    parser.add_argument("name",nargs="?")
    a=parser.parse_args()
    inspect(ROOT,a.build,a.name)
