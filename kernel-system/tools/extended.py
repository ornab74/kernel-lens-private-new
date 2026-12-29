#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Collect held-out application coverage on the original instrumented kernel."""
import argparse
from pathlib import Path
import tempfile
from lines import coverage
from notes import PREFIX, restore
from run import boot
from surface import ROOT, read, save, tag, trial, digest, load_gz

PANELS=("exporter","applications","postgres")
RESULTS=ROOT/"results/extended"
LOGS=ROOT/"logs/extended"


def observe(name,runtime=None):
    if name not in PANELS:
        raise ValueError("use the named application panels")
    folder=LOGS/name
    if runtime and not (folder/"trial.json").is_file():
        boot(ROOT/"builds/coverage/bzImage",runtime,folder,"coverage",timeout=7800,suite=name)
    timed=trial(ROOT,"base",name+"/r1")
    observed=trial(ROOT,"coverage","extended/"+name,"coverage")
    for row,suffix in [(timed,""),(observed,"-coverage")]:
        manifest=ROOT/"config"/(name+suffix+"-manifest.json")
        if row["suite"]!=name or digest(manifest)!=row["runtime"]["manifest.json"]:
            raise ValueError("fixture does not match the recorded guest")
    a,b=[read(ROOT/"config"/(name+s+"-manifest.json")) for s in ("","-coverage")]
    diff=sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))
    if diff!=["bench/coverage.py","init"]:
        raise ValueError("coverage fixture changed "+str(diff[:8]))
    if any(timed[k]!=observed[k] for k in ("firmware","qemu_sha256","checks","cpus")):
        raise ValueError("different checks or guest")
    if any(timed["runtime"][k]!=observed["runtime"][k] for k in ("counter.so","run","ext4.raw")):
        raise ValueError("other inputs changed")
    if name=="postgres":
        from postgres import contract
        contract(observed,(folder/"serial.txt").read_text(errors="replace"))
    return observed


def analyze(name,notes,workers=2,record=False):
    t=observe(name)
    with tempfile.TemporaryDirectory() as temp:
        work=Path(temp)
        dest=work/"results"
        coverage(LOGS/name/"coverage.tar.gz",notes,None,work/"data",dest,workers,
                 Path(PREFIX.read_text().strip()))
        summary=read(dest/"coverage-summary.json")
        if t["gcda"]!=summary["translation_units"] or t["image"]!=summary["image"]:
            raise ValueError("different object set")
        target=RESULTS/name
        if record:
            target.mkdir(parents=True,exist_ok=True)
        for p in sorted(dest.iterdir()):
            saved=target/p.name
            if record and not saved.is_file():
                saved.write_bytes(p.read_bytes())
            if digest(saved)!=digest(p) and (p.suffix!=".gz" or load_gz(saved)!=load_gz(p)):
                raise ValueError("different coverage result")


def replay(names=PANELS,workers=2,record=False):
    with tempfile.TemporaryDirectory() as tmp:
        notes=Path(tmp)/"notes"
        restore(notes)
        for name in names:
            analyze(name,notes,workers,record)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--exporter",type=Path)
    p.add_argument("--applications",type=Path)
    p.add_argument("--postgres",type=Path)
    p.add_argument("--collect",action="store_true")
    p.add_argument("-j",type=int,default=2)
    args=p.parse_args()
    names=[]
    for name in PANELS:
        runtime=getattr(args,name)
        if runtime:
            observe(name,runtime)
            names.append(name)
    replay(names or PANELS,args.j,args.collect)
