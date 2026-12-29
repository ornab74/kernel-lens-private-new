#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Apply training-only hints to the built-in code of the wide x86-64 build.

Kbuild keeps the original compiler for everything outside the registered list.
This needs a matching broadstack object tree, including its built modules.
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import broad_coverage as coverage
import components_map
from deps import check_objects
from feedback import derive, report
from index import index
from learn import identity, ledger
from policy import selection, RECIPE
from provenance import write_gz
from refresh import offsets, partition, patched, BOOT_INPUTS
from run import cases
from surface import ROOT, read, save, tag, digest, load_gz

BASE="broadbase"
CONTROL="broadstack"
KEY="broadopt"
TEACHER="tuned"
LOCK="models/broadopt/wide-plan.json"
COMPILER="CC=$(if $(filter $@,$(LENS_UNITS)),$(LENS_COMPILER),gcc)"
FLAGS=["-fbranch-probabilities","-fprofile-correction","-fprofile-partial-training",
       "-Werror=coverage-mismatch","-Werror=missing-profile"]


def action(actions):
    source=actions[TEACHER]
    if source["files"]!=actions[CONTROL]["files"]:
        raise ValueError("different source control")
    return dict(title="Wider x86-64 with source and compiler changes",
                group="Device configuration",files=source["files"],features=source["features"],
                primary=source["primary"],teacher=TEACHER,pairs=7,
                description="Apply fresh counters from the wider configuration to unchanged built-in C code. Carry over the earlier inlining policy where eligible.",
                contract="Use the 25 training jobs only. Compare three matched guests per group and check that loadable modules stay byte-identical.")


def configure(root=ROOT):
    path=root/"config/actions.json"
    actions=read(path)
    spec=action(actions)
    if KEY in actions:
        if spec!=actions[KEY]:
            raise ValueError("different treatment")
    else:
        actions[KEY]=spec
        path.write_text(json.dumps(actions,indent=2)+"\n")
    template=root/"patches/stack.patch"
    target=root/"patches"/(KEY+".patch")
    if not target.exists():
        shutil.copyfile(template,target)
    if digest(template)!=digest(target):
        raise ValueError("different wide patch")


def select(inputs,trained,control,edited,locality):
    """Separate eligibility from acceptance. The latter requires actual GCC dumps."""
    selected={}
    skipped={}
    for profile in sorted(inputs["files"]):
        obj=str(Path(profile).with_suffix(".o"))
        if (not re.fullmatch(r"[a-zA-Z0-9_./+-]+\.o",obj) or obj.startswith("/")
                or ".." in Path(obj).parts or str(Path(obj).with_suffix(".gcda"))!=profile):
            raise ValueError("unexpected profile path "+profile)
        path=trained.get(obj)
        if not path or not path.endswith(".c"):
            skipped[obj]="no training C input"
        elif path!=control.get(obj):
            skipped[obj]="different build input"
        elif path in edited:
            skipped[obj]="edited source"
        else:
            selected[obj]=path
    if not selected or len(selected)+len(skipped)!=inputs["active"]:
        raise ValueError("different active set")
    inline=sorted(o for o,r in locality["units"].items() if selected.get(o)==r["source"])
    if not inline or any(o in selected for o in set(locality["units"])-set(inline)):
        raise ValueError("unexpected inlining source")
    return dict(targets=selected,skipped=skipped,inline=inline,
                masked=sorted(set(locality["units"])-set(inline)))


def compiled(key,root=ROOT):
    return load_gz(root/"builds"/key/"index.json.gz")["compiled"]


def plan(root=ROOT):
    earlier={r["build"]:r for r in ledger(root)}
    keys=(BASE,CONTROL,coverage.KEY,TEACHER)
    before=earlier[KEY]["number"] if KEY in earlier else len(earlier)
    if any(n not in earlier or earlier[n]["number"]>=before for n in keys):
        raise ValueError("record training and control builds first")
    actions=read(root/"config/actions.json")
    if actions[KEY]!=action(actions):
        raise ValueError("invalid wide treatment")
    inputs=read(root/coverage.INPUT)
    local=read(root/RECIPE)
    cal=earlier[coverage.KEY]["update"]
    if (cal["image"]!=inputs["image"] or local!=selection(root) or
        inputs["cases"]!=[r["id"] for r in cases() if r["split"]=="train"]):
        raise ValueError("different calibration, policy or training cases")
    spec=select(inputs,compiled(coverage.KEY,root),compiled(CONTROL,root),actions[KEY]["files"],local)
    return dict(version=1,build=KEY,history={k:earlier[k]["hash"] for k in keys},
                profile=tag(inputs),policy=tag(local),compiler=COMPILER,flags=FLAGS,
                config=digest(root/coverage.SOURCE),**spec)


def inline_evidence(spec,local,records,reported):
    evidence=[]
    by_unit={r["object"]:r for r in records}
    if (sorted(by_unit)!=sorted(spec["targets"]) or len(by_unit)!=len(records) or
        any(r["flags"]!=FLAGS for r in records) or not set(reported)<=set(spec["inline"])):
        raise ValueError("compiler decisions differ from registered units")
    for name in spec["inline"]:
        v=by_unit[name]
        if v["status"]=="fallback":
            keep=dict(object=name,status="fallback",options=[],diagnostic=v["reason"])
            if name in reported and reported[name]!=keep:
                raise ValueError("inconsistent fallback")
        else:
            keep=reported.get(name,{})
            if (v["status"]!="applied" or keep.get("object")!=name or
                keep.get("status") not in ("standard","applied") or
                keep.get("options")!=local["policy"]["flags"] or
                (keep["status"]=="standard")!=bool(keep.get("diagnostic"))):
                raise ValueError("incomplete inlining evidence "+name)
        evidence.append(keep)
    accepted=sum(r["status"]=="applied" for r in evidence)
    if not accepted:
        raise ValueError("inlining policy never applied")
    return dict(plan=tag(local),units=evidence,masked=spec["masked"],accepted=accepted)


@contextmanager
def placed(obj,spec,inputs,profile_dir):
    copies=[]
    try:
        for name in spec["targets"]:
            rel=Path(name).with_suffix(".gcda")
            data=obj/rel
            source=profile_dir/rel
            if data.exists() or digest(source)!=inputs["files"][str(rel)]["feedback"]:
                raise ValueError("different wide profile "+str(rel))
            copies.append(data)
            shutil.copyfile(source,data)
        yield
    finally:
        for data in copies:
            data.unlink(missing_ok=True)


def commands(obj,table,targets):
    """Count only authenticated compile commands, including fallback attempts."""
    got={}
    for name in sorted(table):
        file=obj/name
        with file.with_name("."+file.name+".cmd").open(errors="replace") as f:
            command=f.readline().strip()
        if "feedback-cc" in command:
            expected="savedcmd_"+name+" := "+str(ROOT/"tools/feedback-cc")+" "
            if not command.startswith(expected):
                raise ValueError("unexpected compiler invocation "+name)
            got[name]=tag(command)
    if set(got)!=set(targets):
        raise ValueError("differing selective commands "+str(sorted(set(got)^set(targets))[:10]))
    return got


# A new inline entry points at the existing generated header in the optimized
# build. Only this byte-exact addition to the debug map has been validated.
HEADER="@build/security/selinux/flask.h"
HEADER_SHA="e586888a0a5153bcd0c42ffa129118c0a29abd7bdfbd6df237c5e58753578eb8"
HEADER_FILES=("scripts/selinux/genheaders/genheaders.c","security/selinux/include/classmap.h",
              "security/selinux/include/initial_sid_to_string.h")


def source_change(root,a,b):
    if a["delta"]==b["delta"]:
        return {}
    if (HEADER in a["delta"] or b["delta"]!={**a["delta"],HEADER:HEADER_SHA} or
        digest(root/"builds"/KEY/"source"/HEADER)!=HEADER_SHA):
        raise ValueError("unmatched wide source bytes")
    return {HEADER:HEADER_SHA}


def regenerate(root=ROOT,tree=None,archive=None):
    """Verify the release bytes before compiling its own deterministic host generator."""
    if tree is None:
        from verify import stream
        from provenance import RELEASE
        originals=stream(archive or root/(RELEASE+".tar.gz"),set(HEADER_FILES))
    mapping=load_gz(root/"config/release.json.gz")["files"]
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp).resolve()
        for p in HEADER_FILES:
            dest=work/p
            dest.parent.mkdir(exist_ok=True,parents=True)
            dest.write_bytes((tree/p).read_bytes() if tree else originals[p])
            if digest(dest)!=mapping[p][1]:
                raise ValueError("different generator source")
        subprocess.run(["gcc","-O2","-I","security/selinux/include",HEADER_FILES[0],
                        "-o","genheaders"],cwd=work,check=True)
        subprocess.run(["./genheaders","flask.h","av_permissions.h"],cwd=work,check=True)
        if digest(work/"flask.h")!=HEADER_SHA or (work/"flask.h").read_bytes()!=(
                root/"builds"/KEY/"source"/HEADER).read_bytes():
            raise ValueError("header generator did not reproduce its output")
    return HEADER_SHA


def details(root,spec):
    dest=root/"results"/KEY
    meta=[read(root/"builds"/key/"build.json") for key in (CONTROL,KEY)]
    a,b=meta
    if (a["image"]==b["image"] or a["config"]!=b["config"] or a["config"]!=spec["config"]
            or a["modules"]!=b["modules"]
            or a["changed"]!=b["changed"] or a["release_sha"]!=b["release_sha"]):
        raise ValueError("unmatched wide control")
    extra=source_change(root,a,b)
    table=compiled(KEY,root)
    graphs=[read(root/"dependencies"/(key+".json")) for key in (CONTROL,KEY)]
    if (compiled(CONTROL,root)!=table or graphs[0]["graph"]!=graphs[1]["graph"] or
            graphs[0]["command_files"]==graphs[1]["command_files"]):
        raise ValueError("unmatched build dependencies")
    parts=[load_gz(components_map.path(root,key))["parts"] for key in (CONTROL,KEY)]
    if parts[0]!=parts[1]:
        raise ValueError("wide module inputs changed")
    boot=read(dest/"boot-offsets.json")
    changed=boot["changed"]
    targets=set(spec["targets"])
    other=load_gz(dest/"unchanged.json.gz")
    invoked=read(dest/"commands.json")
    if (set(invoked)!=targets or not targets<=set(table) or set(changed)-set(BOOT_INPUTS)
            or set(other)&set(changed) or set(other)|set(changed)!=set(table)-targets
            or not all(re.fullmatch(r"[0-9a-f]{64}",x) for x in [*invoked.values(),*other.values()])):
        raise ValueError("non-target objects not accounted for")
    same,proof=partition({k:r["before"] for k,r in changed.items()},
                         {k:r["after"] for k,r in changed.items()},
                         boot["offsets_before"],boot["offsets_after"])
    if same or proof!=boot:
        raise ValueError("inconsistent boot offset proof")
    reports=load_gz(dest/"gcc.json.gz")
    inputs=read(root/coverage.INPUT)
    results=read(dest/"compiler.json")
    if (results!=derive(reports,inputs) or
        sorted(str(Path(p).with_suffix(".o")) for p in results["unused"])!=sorted(spec["skipped"])):
        raise ValueError("different compiler feedback")
    info=read(dest/"inline.json")
    if inline_evidence(spec,read(root/RECIPE),reports,{u["object"]:u for u in info["units"]})!=info:
        raise ValueError("different compiler inlining evidence")
    return dict(before=a["image"],after=b["image"],map_additions=extra,plan=tag(spec),compiler=tag(results),
                inline=tag(info),invoked=tag(invoked),boot_offsets=tag(boot),regenerated=sorted(changed),
                untouched=len(other),object_digests=tag(other),modules=len(a["modules"]),
                module_digests=tag(a["modules"]),inputs=graphs[0]["graph"])


def audit(root=ROOT):
    spec=plan(root)
    if spec!=read(root/LOCK):
        raise ValueError("wide optimization plan changed")
    result=details(root,spec)
    if result!=read(root/"results"/KEY/"wide-proof.json"):
        raise ValueError("wide optimization evidence changed")
    return dict(feedback=result["compiler"],inline=result["inline"],wide=tag(result))


def build(src,work,jobs):
    configure()
    spec=plan()
    save(ROOT/LOCK,spec)
    print("Frozen",tag(spec),len(spec["targets"]),"targets",len(spec["inline"]),"inline",flush=True)
    obj=work/"broad-objects"
    check_objects(obj,identity(ROOT,CONTROL))
    table=compiled(CONTROL)
    out=ROOT/"builds"/KEY
    image=work/"images"/KEY
    dest=ROOT/"results"/KEY
    if (out/"build.json").exists() or image.exists():
        raise FileExistsError(KEY)
    other={p:digest(obj/p) for p in sorted(table) if p not in spec["targets"]}
    old=offsets(obj)
    save(work/"wide-control.json",dict(objects=other,offsets=old,plan=tag(spec)))
    with tempfile.TemporaryDirectory() as tmp:
        inputs=coverage.profiles(Path(tmp))
        if inputs!=read(ROOT/coverage.INPUT):
            raise ValueError("different wide training counters")
        logs=work/"wide-compiler"
        logs.mkdir()
        env=dict(os.environ,KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC",
                 KBUILD_BUILD_USER="lab",KBUILD_BUILD_HOST="offline",KBUILD_BUILD_VERSION="1",
                 LENS_OBJECTS=str(obj),LENS_REPORT=str(logs/"feedback"),LENS_INPUT=str(ROOT/coverage.INPUT),
                 LENS_UNITS=" ".join(spec["targets"]),LENS_COMPILER=str(ROOT/"tools/feedback-cc"),
                 LENS_GCC=str(ROOT/"tools/locality-cc"),LENS_LOCALITY=str(ROOT/RECIPE),
                 LENS_LOCAL_LOG=str(logs/"inline"))
        with placed(obj,spec,inputs,Path(tmp)/"profiles"),patched(src,KEY) as files:
            with (ROOT/"logs"/(KEY+"-build.log")).open("xb") as f:
                subprocess.run(["make","-C",src,"O="+str(obj),"ARCH=x86_64","KCFLAGS=-g1",
                                "-j"+str(jobs),COMPILER,"bzImage","modules"],
                               stdout=f,stderr=subprocess.STDOUT,check=True,env=env)
            actual={p:digest(obj/p) for p in other}
            fixed,boot=partition(other,actual,old,offsets(obj))
            save(dest/"boot-offsets.json",boot)
            write_gz(dest/"unchanged.json.gz",fixed)
            save(dest/"commands.json",commands(obj,table,spec["targets"]))
            report(logs/"feedback",inputs,dest)
            reports=load_gz(dest/"gcc.json.gz")
            rows=[read(p) for p in sorted((logs/"inline").rglob("*.o.json"))]
            reported={r["object"]:r for r in rows}
            if len(reported)!=len(rows):
                raise ValueError("duplicate inline record")
            save(dest/"inline.json",inline_evidence(spec,read(ROOT/RECIPE),reports,reported))
            meta=index(src,obj,out,files,ROOT/coverage.SOURCE,ROOT/"config/release.json.gz")
            shutil.copyfile(obj/"vmlinux",image)
            if digest(image)!=meta["elf"]:
                raise ValueError("different debug ELF")
            components_map.capture(KEY,obj)
    proof=details(ROOT,spec)
    if proof["map_additions"]:
        regenerate(ROOT,src)
    save(dest/"wide-proof.json",proof)
    print("Confirmed",audit(),flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("step",choices=("configure","plan","build","audit"))
    ap.add_argument("work",type=Path,nargs="?")
    ap.add_argument("src",type=Path,nargs="?")
    ap.add_argument("-j",type=int,default=4)
    args=ap.parse_args()
    if args.step=="configure":
        configure()
    elif args.step=="plan":
        configure()
        save(ROOT/LOCK,plan())
    elif args.step=="build":
        build(args.src.resolve(),args.work.resolve(),args.j)
    else:
        print(audit())
