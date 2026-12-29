#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Choose compiler units from training evidence, and stage a follow-up build."""
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
import argparse
import json
import os
import subprocess
import tempfile
from build import patch_files
from provenance import ROOT, digest, load_gz
from surface import read, save, tag
from run import cases

SPEC = "config/compiler-policy.json"
RECIPE = "models/locality/plan-compiler.json"


def selection(root=ROOT):
    """Rank frequently visited C units using only original training profiles."""
    policy=read(root/SPEC)
    f=load_gz(root/"results/base/fields.json.gz")
    accepted=load_gz(root/"results/guided/gcc.json.gz")
    code=load_gz(root/"builds/guided/index.json.gz")["compiled"]
    from_file={code[v["object"]]:v["object"] for v in accepted
               if v["status"]=="applied" and v["object"] in code}
    jobs=[r["id"] for r in cases() if r["split"]=="train"]
    total=Counter()
    jobs_seen=Counter()
    for job in jobs:
        sub=Counter()
        for name,c in f["counts"][job].items():
            p=f["loc"].get(name,[""])[0]
            if p in from_file and p.endswith(".c") and p.startswith(tuple(policy["allowed_prefixes"])):
                sub[p]+=c
        total.update(sub)
        jobs_seen.update(sub.keys())
    eligible=[p for p in total if jobs_seen[p]>=policy["minimum_training_jobs"]
              and total[p]>=policy["minimum_calls"]]
    active=sorted(eligible,key=lambda p:(-total[p],p))[:policy["limit"]]
    if not active:
        raise ValueError("no eligible inlining candidates")
    units={from_file[p]:dict(source=p,training_calls=total[p],jobs=jobs_seen[p]) for p in active}
    return dict(policy=policy,profiles=tag(accepted),training=jobs,
                hints=tag(read(root/"config/feedback.json")),eligible=len(eligible),
                units=units,selected_hits=sum(total[p] for p in active),
                eligible_hits=sum(total[p] for p in eligible),
                profile=digest(root/"results/base/fields.json.gz"))


def configure(root=ROOT):
    plan=selection(root)
    save(root/RECIPE,plan)
    cfg=root/"config/actions.json"
    actions=read(cfg)
    spec=dict(actions["guided"],title="Profile-guided inlining",recipe=RECIPE,
              description="Keep the compiler feedback and vary the inlining budget in "+
              str(len(plan["units"]))+" C units ranked by measured training calls. "
              "All architecture code and other units retain the prior settings.",
              contract="Preserve all application checks. Require the same KUnit results, "
              "two-CPU audit, no extra compiler diagnostics and bounded text growth.")
    if "locality" in actions and actions["locality"]!=spec:
        raise ValueError("different registered compiler action")
    if "locality" not in actions:
        actions["locality"]=spec
        cfg.write_text(json.dumps(actions,indent=2)+"\n")
    print("Training units",len(plan["units"]),"/",plan["eligible"],"training hits",
          plan["selected_hits"],"/",plan["eligible_hits"],flush=True)


def stage_patch(root,src,key):
    path=root/"patches"/(key+".patch")
    if not path.exists():
        if key!="locality":
            raise ValueError("a combined build requires its registered patch")
        return {},{}
    original={}
    staged={}
    release=load_gz(root/"config/release.json.gz")["files"]
    with tempfile.TemporaryDirectory() as pos:
        work=Path(pos)
        for f in patch_files(path):
            if not f.endswith(".c") or digest(src/f)!=release[f][1]:
                raise ValueError("use pristine C source in the separate training tree")
            original[f]=(src/f).read_bytes()
            (work/f).parent.mkdir(exist_ok=True,parents=True)
            (work/f).write_bytes(original[f])
        subprocess.run(["patch","--batch","--forward","-F0","-p1","-i",path.resolve()],
                       cwd=work,check=True)
        staged={p:(work/p).read_bytes() for p in original}
    if sorted(staged)!=sorted(read(root/"config/actions.json")[key]["files"]):
        raise ValueError("combination source list changed")
    return original,staged


@contextmanager
def variant(src,obj,root,key,folder,env):
    """Reuse the guided scratch objects. Explicitly force selected recompilations.

    Every variant starts from the saved guided compiler reports. The only
    mutable files used here belong to the dedicated disposable build trees.
    The selected input units and changed files are recompiled on every run.
    """
    spec=read(root/"config/actions.json")[key]
    enabled=key=="locality" or "locality" in spec.get("members",[])
    plan=read(root/RECIPE)
    if plan!=selection(root):
        raise ValueError("different compiler training target set")
    orig,staged=stage_patch(root,src,key)
    old=load_gz(root/"results/guided/gcc.json.gz")
    metadata=read(root/"config/feedback.json")
    index=load_gz(root/"builds/guided/index.json.gz")["compiled"]
    changed={o for o,s in index.items() if s in staged}
    if {index[o] for o in changed}!=set(staged):
        raise ValueError("no corresponding guided compilation unit")
    targets=set(plan["units"])-changed
    local=folder.parent/(folder.name+"-inline")
    if enabled:
        env.update(LENS_GCC=str(root/"tools/locality-cc"),LENS_LOCALITY=str(root/RECIPE),
                   LENS_LOCAL_LOG=str(local))
    for row in old:
        # The control build changes configuration and recompiles every object.
        # It cannot borrow the guided object's compiler report.
        if key=="plainopt" and row["object"] not in changed:
            continue
        p=folder/(row["object"]+".json")
        p.parent.mkdir(exist_ok=True,parents=True)
        if row["object"] in changed:
            row=dict(row,status="fallback",reason="different source excluded from feedback",
                     functions=0,arcs=0,flags=[],missing=0)
        p.write_text(json.dumps(row,sort_keys=True)+"\n")
    # Kbuild does not see the environment-based backend selection. Move
    # disposable cached outputs aside so all selected units are regenerated.
    backup={}
    masked={}
    with tempfile.TemporaryDirectory(dir=obj) as pos:
        cache=Path(pos)
        try:
            for unit in sorted(changed|targets):
                path=obj/unit
                if not path.is_relative_to(obj) or ".." in Path(unit).parts or path.suffix!=".o":
                    raise ValueError("unexpected cached object path")
                if path.is_file():
                    saved=cache/unit
                    saved.parent.mkdir(exist_ok=True,parents=True)
                    path.rename(saved)
                    backup[path]=saved
                if unit in changed:
                    counts=path.with_suffix(".gcda")
                    if counts.is_file():
                        name=str(counts.relative_to(obj))
                        if metadata["files"][name]["feedback"]!=digest(counts):
                            raise ValueError("wrong input")
                        masked[counts]=counts.read_bytes()
                        counts.rename(cache/(name.replace("/","_")))
            for p,body in staged.items():
                if (src/p).read_bytes()!=orig[p]:
                    raise ValueError("unexpected source edit")
                (src/p).write_bytes(body)
            yield sorted(staged)
            for objpath in backup:
                if not objpath.is_file():
                    raise ValueError("object was not regenerated")
            if enabled:
                status=[]
                for n in sorted(targets):
                    compiled=read(folder/(n+".json"))
                    if key=="plainopt" and compiled["status"]=="fallback":
                        # A changed kernel configuration can invalidate a shared
                        # branch profile. The compiler already retried without it.
                        row=dict(object=n,status="fallback",options=[],
                                 diagnostic=compiled["reason"])
                    else:
                        row=read(local/(n+".json"))
                        if (compiled["status"]!="applied" or row["options"]!=plan["policy"]["flags"]
                                or row["object"]!=n):
                            raise ValueError("different compiler options for "+n)
                    status.append(row)
                save(root/"results"/key/"inline.json",
                     dict(plan=tag(plan),units=status,masked=sorted(changed),
                          accepted=sum(r["status"]=="applied" for r in status)))
        finally:
            for p,body in staged.items():
                if (src/p).read_bytes()==body:
                    (src/p).write_bytes(orig[p])
            for path,body in masked.items():
                if path.exists() and path.read_bytes()!=body:
                    raise ValueError("unexpected profile change")
                if not path.exists():
                    path.write_bytes(body)
            for path,saved in backup.items():
                if not path.exists():
                    saved.rename(path)


def confirm(key,root=ROOT):
    plan=read(root/RECIPE)
    if plan!=selection(root):
        raise ValueError("different training set")
    records=read(root/"results"/key/"inline.json")
    units=records["units"]
    target=set(plan["units"])-set(records["masked"])
    reports={r["object"]:r for r in load_gz(root/"results"/key/"gcc.json.gz")}
    def valid(row):
        c=reports.get(row["object"])
        if not c:
            return False
        if row["status"]=="fallback":
            return (key=="plainopt" and c["status"]=="fallback" and not row["options"]
                    and row["diagnostic"]==c["reason"])
        return (row["status"] in ("applied","standard") and c["status"]=="applied" and
                row["options"]==plan["policy"]["flags"])
    if (records["plan"]!=tag(plan) or [r["object"] for r in units]!=sorted(target)
            or not all(valid(r) for r in units)
            or records["accepted"]!=sum(r["status"]=="applied" for r in units)
            or records["accepted"]<1):
        raise ValueError("targeted optimization evidence differs")
    return tag(records)


if __name__=="__main__":
    configure()
