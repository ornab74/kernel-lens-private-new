#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare two separate coverage guests. Only the training boot supplies GCC."""
import argparse
import concurrent.futures
import os
from pathlib import Path
import shutil
import subprocess
from index import index
from provenance import ROOT,digest
from surface import read,trial
from run import cases,boot
from lines import prepare,coverage


def compile_linux(src,obj,jobs):
    obj.mkdir(exist_ok=True,parents=True)
    config=ROOT/"config/gcov.config"
    if not (obj/".config").exists():
        shutil.copyfile(config,obj/".config")
    if digest(obj/".config")!=digest(config):
        raise ValueError("configuration changed")
    env=dict(os.environ,KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC",
             KBUILD_BUILD_USER="lab",KBUILD_BUILD_HOST="offline",KBUILD_BUILD_VERSION="1")
    with (ROOT/"logs/coverage-build.log").open("wb") as fp:
        subprocess.run(["make","-C",src,"O="+str(obj),"ARCH=x86_64",f"-j{jobs}",
                        "bzImage","modules"],env=env,check=True,stdout=fp,stderr=subprocess.STDOUT)


def register(src,obj,images):
    dest=ROOT/"builds/coverage"
    meta=index(src,obj,dest,[],ROOT/"config/gcov.config",ROOT/"config/release.json.gz")
    images.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(obj/"vmlinux",images/"coverage")
    if digest(images/"coverage")!=meta["elf"]:
        raise ValueError("ELF copy")


def collect(label,runtime):
    out=ROOT/"logs/coverage"/label
    train=",".join(r["id"] for r in cases() if r["split"]=="train")
    mode="kunit" if label=="kunit" else "coverage"
    if not (out/"trial.json").exists():
        boot(ROOT/"builds/coverage/bzImage",runtime,out,mode,train if label=="train" else "all",
             timeout=4800)
    return trial(ROOT,"coverage","coverage/"+label,mode,require_full=label!="train")


def execute(args):
    src,obj,work=args.src.resolve(),args.obj.resolve(),args.work.resolve()
    if args.build:
        compile_linux(src,obj,args.jobs)
    if not (ROOT/"builds/coverage/build.json").exists():
        register(src,obj,work/"images")
    with concurrent.futures.ThreadPoolExecutor(args.parallel) as pool:
        results=[pool.submit(collect,s,args.runtime) for s in args.steps]
        for x in results:x.result()
    if "train" in args.steps:
        tr=collect("train",args.runtime)
        prepare(tr,ROOT/"logs/coverage/train/coverage.tar.gz",obj,work/"train-data",
                work/"guided",ROOT/"config/feedback.json")
    if "panel" in args.steps:
        coverage(ROOT/"logs/coverage/panel/coverage.tar.gz",obj,src,work/"all-data",
                 ROOT/"results/coverage",min(3,args.jobs))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("src","obj","work","runtime"):
        p.add_argument(name,type=Path)
    p.add_argument("steps",nargs="+",choices=["kunit","train","panel"])
    p.add_argument("--build",action="store_true")
    p.add_argument("--parallel",type=int,default=2)
    p.add_argument("-j","--jobs",type=int,default=4)
    execute(p.parse_args())
