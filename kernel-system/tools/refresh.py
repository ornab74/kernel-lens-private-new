#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Collect branch counts on edited code and replace feedback only for edited C units.

Run after the original combination and the selected compiler build. All
unchanged compiler inputs and objects must remain byte-identical. Score a
fresh comparison with both the original and the first combined build.
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from deps import check_objects
from feedback import report
from index import index
from learn import identity, units, append
from lines import prepare
from notes import capture, restore
from policy import stage_patch
from run import boot, cases
from stack import forecast
from surface import ROOT, Surface, read, save, tag, digest, load_gz, compare_runtime, trial
from provenance import write_gz

CALIBRATION="refreshcov"
TARGET="adapted"
CONTROL="tuned"
NOTES="notes/edited-gcc14.tar.zst"
PREFIX="notes/edited-source-root.txt"
NEW="config/edited-feedback.json"
BLEND="config/combined-feedback.json"


def setup(root=ROOT):
    choice=read(root/"models/selection.json")
    registration=root/"config/actions.json"
    data=read(registration)
    current=data[CONTROL]
    if not choice["compiler"] or choice["selected"]!=current["members"] or not current["files"]:
        raise ValueError("a selected compiler and C source combination are required")
    study=dict(title="Training on edited source",group="Instrumentation",files=current["files"],
               description="Collect new branch counts after applying the selected C edits.",
               contract="The 25 training jobs and KUnit must return the same results as the original.")
    test=dict(current,title="Refreshed compiler feedback",
              description="Keep the first combined source and its compiler choices. Train the edited "
                          "compilation units on the new source. Check all other objects and track generated boot offsets separately.",
              contract="Compare with both the original and the first combined build on fresh inputs.")
    patch=root/"patches"/(CONTROL+".patch")
    for key,spec in [(CALIBRATION,study),(TARGET,test)]:
        if data.get(key,spec)!=spec:
            raise ValueError("existing action changed")
        data[key]=spec
        target=root/"patches"/(key+".patch")
        if not target.exists():
            shutil.copyfile(patch,target)
        if digest(target)!=digest(patch):
            raise ValueError("different edited files")
    if read(registration)!=data:
        registration.write_text(json.dumps(data,indent=2)+"\n")
    save(root/"models"/TARGET/"forecast.json",forecast(Surface(root),TARGET))


@contextmanager
def patched(src,key):
    original,edited=stage_patch(ROOT,src,key)
    try:
        for p,v in edited.items():
            if (src/p).read_bytes()!=original[p]:
                raise ValueError("source tree changed")
            (src/p).write_bytes(v)
        yield sorted(edited)
    finally:
        for p,v in original.items():
            if (src/p).read_bytes()==edited[p]:
                (src/p).write_bytes(v)


def link(src,objects,images,key,files,jobs,env=None):
    config="gcov.config" if key==CALIBRATION else "linux.config"
    output=ROOT/"builds"/key
    if (output/"build.json").exists() or (images/key).exists():
        raise FileExistsError(key)
    config=ROOT/"config"/config
    if digest(objects/".config")!=digest(config):
        raise ValueError("different kernel configuration")
    flags=["CC="+str(ROOT/"tools/feedback-cc")] if env else []
    context=dict(os.environ,KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC",
                 KBUILD_BUILD_USER="lab",KBUILD_BUILD_HOST="offline",KBUILD_BUILD_VERSION="1")
    context.update(env or {})
    if key==TARGET:
        from linepaths import original
        flags.extend(original(objects,src,context,key,ROOT))
    log=ROOT/"logs"/(key+"-build.log")
    with log.open("wb") as f:
        subprocess.run(["make","-C",src,"O="+str(objects),"ARCH=x86_64",*flags,
                        "-j"+str(jobs),"bzImage","modules"],check=True,env=context,
                       stdout=f,stderr=subprocess.STDOUT)
    meta=index(src,objects,output,files,config,ROOT/"config/release.json.gz")
    shutil.copyfile(objects/"vmlinux",images/key)
    if digest(images/key)!=meta["elf"]:
        raise ValueError("debug file did not copy correctly")
    return meta


def instrument(work,src,jobs):
    setup()
    obj=work/"gcov"
    if not (ROOT/"builds"/CALIBRATION/"build.json").exists():
        check_objects(obj,identity(ROOT,"coverage"))
        with patched(src,CALIBRATION) as files:
            link(src,obj,work/"images",CALIBRATION,files,jobs)
    check_objects(obj,identity(ROOT,CALIBRATION))
    if not (ROOT/NOTES).exists():
        capture(src,obj,ROOT/NOTES,ROOT/PREFIX)


def collect(work,runtime):
    image=ROOT/"builds"/CALIBRATION/"bzImage"
    logs=ROOT/"logs"/CALIBRATION
    chosen=",".join(c["id"] for c in cases() if c["split"]=="train")
    for folder,mode,names in (("kunit","kunit","all"),("train","coverage",chosen)):
        if not (logs/folder/"trial.json").exists():
            boot(image,runtime,logs/folder,mode,names,timeout=7800)
    t=trial(ROOT,CALIBRATION,CALIBRATION+"/train","coverage",require_full=False)
    prepare(t,logs/"train/coverage.tar.gz",work/"gcov",work/"edited-training",
            work/"edited-profiles",ROOT/NEW)
    check_training()


def check_training(root=ROOT):
    key=CALIBRATION
    previous=identity(root,CONTROL)
    now=identity(root,key)
    if previous["changed"]!=now["changed"] or any(
            previous["delta"][p]!=now["delta"][p] for p in previous["changed"]):
        raise ValueError("the coverage build did not use the selected edits")
    cert=units(root,key)
    t=trial(root,key,key+"/train","coverage",require_full=False)
    base=trial(root,"base","base/m01")
    compare_runtime(trial(root,"coverage","coverage/train","coverage",require_full=False),t)
    if any(base["checks"].get(k)!=v for k,v in t["checks"].items()):
        raise ValueError("application check failed")
    expected=[c["id"] for c in cases() if c["split"]=="train"]
    profile=read(root/NEW)
    if (list(t["cases"])!=expected or t["gcda"]!=profile["exported"] or
            t["image"]!=profile["image"] or tag(t)!=profile["trial"] or profile["cases"]!=expected):
        raise ValueError("different calibration data")
    return dict(role="coverage",parent=CONTROL,image=now["image"],index=now["index_hash"],
                config=now["config"],changed=now["changed"],tests=cert,feedback=tag(profile),
                spec=tag(read(root/"config/actions.json")[key]),training=tag(t),notes=digest(root/NOTES))


def register(root=ROOT):
    entry=append(root,CALIBRATION,check_training(root))
    print("ledger",entry["number"],CALIBRATION,entry["hash"][:14],flush=True)
    return entry


def replay(root=ROOT):
    check_training(root)
    t=trial(root,CALIBRATION,CALIBRATION+"/train","coverage",require_full=False)
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)
        restore(tmp/"notes",root/NOTES)
        prepare(t,root/"logs"/CALIBRATION/"train/coverage.tar.gz",tmp/"notes",
                tmp/"training",tmp/"feedback",tmp/"profiles.json")
        if read(tmp/"profiles.json")!=read(root/NEW):
            raise ValueError("edited training profile is not reproducible")


def blend(root=ROOT):
    base=read(root/"config/feedback.json")
    amended=read(root/NEW)
    parent=read(root/"builds"/CONTROL/"build.json")
    index=load_gz(root/"builds"/CONTROL/"index.json.gz")["compiled"]
    units={obj:src for obj,src in sorted(index.items()) if src in parent["changed"]}
    if set(units.values())!=set(parent["changed"]) or base["cases"]!=amended["cases"]:
        raise ValueError("missing compiler units or different training jobs")
    files=dict(base["files"])
    for name in units:
        data=str(Path(name).with_suffix(".gcda"))
        if data not in amended["files"]:
            raise ValueError("training did not reach "+name)
        files[data]=amended["files"][data]
    return dict(schema=2,prior=tag(base),edited=tag(amended),control=parent["image"],units=units,
                cases=base["cases"],active=len(files),files=files)


# Kbuild regenerates offsets and compressed payload sizes while linking.
# These source files embed those values. Keep their evidence separate.
BOOT_INPUTS={
    "arch/x86/boot/header.o":["voffset.h","zoffset.h"],
    "arch/x86/boot/compressed/misc.o":["voffset.h"],
}


def offsets(obj):
    return {n:(obj/"arch/x86/boot"/n).read_text() for n in ("voffset.h","zoffset.h")}


def partition(before,after,old,new):
    if set(before)!=set(after):
        raise ValueError("set of linked objects changed")
    same={}
    derived={}
    for obj,x in before.items():
        if after[obj]==x:
            same[obj]=x
        else:
            changed=[n for n in BOOT_INPUTS.get(obj,[]) if old[n]!=new[n]]
            if not changed:
                raise ValueError("unexpected non-target object change "+obj)
            derived[obj]=dict(before=x,after=after[obj],changed_inputs=changed)
    return same,dict(offsets_before=old,offsets_after=new,changed=derived)


def build(work,src,jobs):
    metadata=blend()
    save(ROOT/BLEND,metadata)
    control=identity(ROOT,CONTROL)
    obj=work/"guided"
    check_objects(obj,control)
    table=load_gz(ROOT/"builds"/CONTROL/"index.json.gz")["compiled"]
    units=metadata["units"]
    other={p:digest(obj/p) for p in sorted(table) if p not in units}
    old_offsets=offsets(obj)
    save(work/"retraining-control.json",dict(control=control["image"],objects=other,offsets=old_offsets))
    records=load_gz(ROOT/"results"/CONTROL/"gcc.json.gz")
    raw=work/"refreshed-reports"
    raw.mkdir(exist_ok=True)
    for row in records:
        if row["object"] not in units:
            save(raw/(row["object"]+".json"),row)
    env=dict(LENS_OBJECTS=str(obj),LENS_REPORT=str(raw),LENS_INPUT=str(ROOT/BLEND))
    backup={}
    try:
        for p in units:
            rel=Path(p).with_suffix(".gcda")
            data=obj/rel
            old=data.read_bytes() if data.exists() else None
            backup[data]=old
            new=work/"edited-profiles"/rel
            if digest(new)!=metadata["files"][str(rel)]["feedback"]:
                raise ValueError("different edited input")
            shutil.copyfile(new,data)
        with patched(src,TARGET) as files:
            meta=link(src,obj,work/"images",TARGET,files,jobs,env)
        actual={p:digest(obj/p) for p in sorted(table) if p not in units}
        other,dependencies=partition(other,actual,old_offsets,offsets(obj))
        dest=ROOT/"results"/TARGET
        save(dest/"boot-offsets.json",dependencies)
        report(raw,metadata,dest)
        if (ROOT/"results"/CONTROL/"inline.json").is_file():
            save(dest/"inline.json",read(ROOT/"results"/CONTROL/"inline.json"))
        evidence=dict(before=control["image"],after=meta["image"],units=units,
                      untouched=len(other),object_digests=tag(other),profile=tag(metadata),
                      boot_offsets=tag(dependencies),regenerated=sorted(dependencies["changed"]))
        write_gz(dest/"unchanged.json.gz",other)
        save(dest/"refresh.json",evidence)
        audit()
    finally:
        for path,old in backup.items():
            if old is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(old)


def audit(root=ROOT):
    m=blend(root)
    record=read(root/"results"/TARGET/"refresh.json")
    a,b=[identity(root,k) for k in (CONTROL,TARGET)]
    source=[load_gz(root/"builds"/k/"index.json.gz")["compiled"] for k in (CONTROL,TARGET)]
    other=load_gz(root/"results"/TARGET/"unchanged.json.gz")
    boot=read(root/"results"/TARGET/"boot-offsets.json")
    changed=boot["changed"]
    if set(changed)&set(other) or set(changed)-set(BOOT_INPUTS) or set(changed)&set(m["units"]):
        raise ValueError("invalid boot offset group")
    same,proof=partition({k:r["before"] for k,r in changed.items()},
                         {k:r["after"] for k,r in changed.items()},boot["offsets_before"],boot["offsets_after"])
    if same or proof!=boot:
        raise ValueError("inconsistent boot offsets")
    expected=dict(before=a["image"],after=b["image"],units=m["units"],untouched=len(other),
                  object_digests=tag(other),profile=tag(m),boot_offsets=tag(boot),regenerated=sorted(changed))
    if (m!=read(root/BLEND) or expected!=record or a["changed"]!=b["changed"] or
          any(a["delta"][p]!=b["delta"][p] for p in a["changed"]) or
          source[0]!=source[1] or (set(other)|set(changed))!=set(source[0])-set(m["units"])):
        raise ValueError("different branch refresh inputs")
    profiles=[{r["object"]:r for r in load_gz(root/"results"/k/"gcc.json.gz")} for k in (CONTROL,TARGET)]
    if any(profiles[1].get(k)!=v for k,v in profiles[0].items() if k not in m["units"]):
        raise ValueError("change in an unrelated feedback record")
    if any(profiles[1].get(k,{}).get("status")!="applied" for k in m["units"]):
        raise ValueError("edited profile not confirmed by GCC")
    return tag(record)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("source",type=Path)
    p.add_argument("runtime",type=Path)
    p.add_argument("steps",nargs="+",choices=["instrument","collect","build","register","check"])
    p.add_argument("-j",type=int,default=3)
    args=p.parse_args()
    work=args.work.resolve()
    src=args.source.resolve()
    for step in args.steps:
        if step=="instrument":
            instrument(work,src,args.j)
        elif step=="collect":
            collect(work,args.runtime)
        elif step=="build":
            build(work,src,args.j)
        elif step=="register":
            register()
        else:
            replay()
            audit()
