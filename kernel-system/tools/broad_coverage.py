#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Measure independent GCC counters on the wide kernel's built-in code."""
from pathlib import Path
import argparse
from dataclasses import dataclass
import os
import shutil
import subprocess
import tempfile
from deps import settings
from index import index
from learn import identity
from lines import prepare,coverage
from notes import capture,restore
from run import cases,boot
from surface import ROOT,read,save,trial,tag,digest,load_gz

KEY="broadcov"
CONFIG="config/broadcov.config"
SOURCE="config/broad.config"
INPUT="config/broad-feedback.json"
NOTES="notes/broad-gcc14.tar.zst"
PREFIX="notes/broad-source-root.txt"
EXCEPT="net/core/skbuff.o"
GCOV_RULE="GCOV_PROFILE_skbuff.o=$(if $(filter net/core/skbuff.o,$@),n,)"
CHECK="net/core/datagram.o"
_ALLOWED={"CONFIG_CONSTRUCTORS","CONFIG_GCOV_KERNEL","CONFIG_GCOV_PROFILE_ALL",
          "CONFIG_GCOV_PROFILE_FTRACE","CONFIG_GCOV_PROFILE_RDS","CONFIG_GCOV_PROFILE_URING"}


def check_settings(base,trained):
    changes={k:(base.get(k),trained.get(k)) for k in sorted(set(base)|set(trained))
             if base.get(k)!=trained.get(k)}
    if not changes.keys()<=_ALLOWED or base.get("CONFIG_GCOV_KERNEL")!="n":
        raise ValueError("unrelated change in wide coverage configuration")
    if any(trained.get(k)!="y" for k in ("CONFIG_GCOV_KERNEL","CONFIG_GCOV_PROFILE_ALL",
                                         "CONFIG_CONSTRUCTORS")):
        raise ValueError("missing GCC counter support")
    if any(trained.get(k)=="y" for k in _ALLOWED if k.startswith("CONFIG_GCOV_PROFILE_") and
           k!="CONFIG_GCOV_PROFILE_ALL"):
        raise ValueError("unexpected optional instrumentation")
    return changes


@dataclass(frozen=True)
class Setup:
    key:str
    config:str
    source:str
    inputs:str
    notes:str
    prefix:str
    objects:str


MAIN=Setup(KEY,CONFIG,SOURCE,INPUT,NOTES,PREFIX,"broad-profile")
PILOT=Setup("broadpilot","config/broadpilot.config","config/pilot.config",
            "config/pilot-feedback.json","notes/pilot-gcc14.tar.zst",
            "notes/pilot-source-root.txt","pilot-profile")
SETUPS={s.key:s for s in (PILOT,MAIN)}


def description(panel=MAIN):
    if panel==PILOT:
        return dict(title="Wide coverage pilot with IOMMU diagnostics",group="Instrumentation",files=[],
                    description="Record the wide guest before removing optional IOMMU diagnostics. This kernel is for isolated tests only.",
                    contract="Use the same 25-job subset and full 35-job coverage panel. Keep both recordings separate from optimization.")
    return dict(title="Wide x86-64 training",group="Instrumentation",files=[],
                description="Collect fresh counters from the wide configuration. This training image contains built-in code. It excludes the network buffer object from GCC counter collection.",
                contract="Use 25 training workloads. Check an independent 35-job panel against the wide reference. Exclude the panel from compiler training.")


def register_config(root=ROOT,panel=MAIN):
    changes=check_settings(settings(root/panel.source),settings(root/panel.config))
    target=root/"config/actions.json"
    entries=read(target)
    if panel.key in entries:
        if entries[panel.key]!=description(panel):
            raise ValueError("training contract changed")
    else:
        import json
        entries[panel.key]=description(panel)
        target.write_text(json.dumps(entries,indent=2)+"\n")
    save(root/"results"/panel.key/"configuration.json",dict(source=digest(root/panel.source),
         target=digest(root/panel.config),changes=changes,scope="built-in only",rule=GCOV_RULE,excluded=[EXCEPT]))


def generate(src,work,jobs,panel=MAIN):
    register_config(panel=panel)
    obj=work/panel.objects
    obj.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(ROOT/panel.config,obj/".config")
    changes=dict(KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC",
                 KBUILD_BUILD_USER="lab",KBUILD_BUILD_HOST="offline",KBUILD_BUILD_VERSION="1")
    with (ROOT/"logs"/(panel.key+"-build.log")).open("xb") as log:
        subprocess.run(["make","-C",src,"O="+str(obj),"ARCH=x86_64","KCFLAGS=-g1",GCOV_RULE,
                        "-j"+str(jobs),"bzImage"],env=dict(os.environ,**changes),check=True,
                       stdout=log,stderr=subprocess.STDOUT)


def capture_build(src,work,panel=MAIN):
    register_config(panel=panel)
    obj=work/panel.objects
    place=ROOT/"builds"/panel.key
    if not (place/"build.json").is_file():
        index(src,obj,place,[],ROOT/panel.config,ROOT/"config/release.json.gz")
    for name,profiled in ((EXCEPT,False),(CHECK,True)):
        unit=obj/name
        cmd=unit.with_name("."+unit.name+".cmd")
        with cmd.open() as f:
            flags=f.readline()
        if (not unit.is_file() or unit.with_suffix(".gcno").is_file()!=profiled
                or ("-fprofile-arcs" in flags)!=profiled):
            raise ValueError("incorrect wide counter scope "+name)
    image=identity(ROOT,panel.key)
    if (image.get("scope")!="built-in only" or image["modules"] or
            image["elf"]!=digest(obj/"vmlinux") or digest(obj/".config")!=image["config"]):
        raise ValueError("incorrect training scope")
    out=work/"images"/panel.key
    if not out.exists():
        shutil.copyfile(obj/"vmlinux",out)
    if digest(out)!=image["elf"]:
        raise ValueError("different training ELF")
    if not (ROOT/panel.notes).is_file():
        capture(src,obj,ROOT/panel.notes,ROOT/panel.prefix)
    if (ROOT/panel.prefix).read_text().strip()!=str(src.resolve()):
        raise ValueError("different source tree")


def measure(runtime,panel=MAIN):
    selected=",".join(r["id"] for r in cases() if r["split"]=="train")
    for label,mode,subset in (("kunit","kunit","all"),("train","coverage",selected),
                              ("panel","coverage","all")):
        path=ROOT/"logs"/panel.key/label
        if not (path/"trial.json").exists():
            boot(ROOT/"builds"/panel.key/"bzImage",runtime,path,mode,subset,timeout=8500)
        trial(ROOT,panel.key,panel.key+"/"+label,mode,require_full=label!="train")


def profiles(work,root=ROOT,panel=MAIN):
    """Restore the actual training files, even when the build objects are gone."""
    obj=work/"notes"
    restore(obj,root/panel.notes)
    if (obj/EXCEPT).with_suffix(".gcno").exists() or not (obj/CHECK).with_suffix(".gcno").is_file():
        raise ValueError("wider counter instrumentation differs from the recorded exception")
    log=root/"logs"/panel.key
    train=trial(root,panel.key,panel.key+"/train","coverage",require_full=False)
    prepare(train,log/"train/coverage.tar.gz",obj,work/"raw",work/"profiles",work/"feedback.json")
    return read(work/"feedback.json")


def produce(src=None,jobs=2,write=False,root=ROOT,panel=MAIN):
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        result=profiles(work,root,panel)
        if write:
            save(root/panel.inputs,result)
        if result!=read(root/panel.inputs):
            raise ValueError("different training profiles")
        log=root/"logs"/panel.key/"panel"
        prefix=Path((root/panel.prefix).read_text().strip())
        coverage(log/"coverage.tar.gz",work/"notes",src,work/"panel",work/"product",jobs,prefix)
        for name in ("coverage-summary.json","line-coverage.csv","line-counts.json.gz"):
            reference=root/"results"/panel.key/name
            computed=work/"product"/name
            if write and not reference.exists():
                shutil.copyfile(computed,reference)
            if digest(computed)!=digest(reference) and (
                    not name.endswith(".gz") or load_gz(computed)!=load_gz(reference)):
                raise ValueError("wide coverage product changed "+name)
    print("Verified independent wide training and panel recordings.",flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("work",type=Path)
    ap.add_argument("src",type=Path)
    ap.add_argument("runtime",type=Path)
    ap.add_argument("steps",nargs="+",choices=("generate","capture","measure","produce","verify"))
    ap.add_argument("-j",type=int,default=2)
    ap.add_argument("--pilot",action="store_true",help="Collect the separate diagnostic control.")
    a=ap.parse_args()
    panel=PILOT if a.pilot else MAIN
    src,work=a.src.resolve(),a.work.resolve()
    for step in a.steps:
        if step=="generate":
            generate(src,work,a.j,panel)
        elif step=="capture":
            capture_build(src,work,panel)
        elif step=="measure":
            measure(a.runtime,panel)
        else:
            produce(src,a.j,step=="produce",panel=panel)
