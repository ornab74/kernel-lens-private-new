#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check what the source edits and GCC build metadata changed, per object."""
from pathlib import Path
import argparse
import subprocess
from tempfile import TemporaryDirectory
from surface import ROOT,read,tag,save,load_gz,digest
from provenance import write_gz
from deps import check_objects


def fingerprint(obj,unit,tmp):
    original=obj/unit
    clean=tmp/"without-debug.o"
    subprocess.run(["objcopy","--strip-debug",original,clean],check=True)
    return [digest(original),digest(clean)]


def take(obj,key,root=ROOT):
    build=root/"builds"/key
    m=read(build/"build.json")
    check_objects(obj,m)
    index=load_gz(build/"index.json.gz")
    if tag(index)!=m["index_hash"]:
        raise ValueError("different source index")
    with TemporaryDirectory() as d:
        return dict(build=key,elf=m["elf"],index=m["index_hash"],
                    files={name:fingerprint(obj,name,Path(d)) for name in sorted(index["compiled"])})


def summary(root,control,test):
    entries=[]
    for s in [control,test]:
        key=s["build"]
        m=read(root/"builds"/key/"build.json")
        index=load_gz(root/"builds"/key/"index.json.gz")
        if (set(index["compiled"])!=set(s["files"]) or tag(index)!=m["index_hash"] or
            m["index_hash"]!=s["index"] or m["elf"]!=s["elf"]):
            raise ValueError("wrong object digest inventory")
        entries.append((m,index["compiled"]))
    (a,original),(b,changed)=entries
    if a["config"]!=b["config"] or original!=changed:
        raise ValueError("control needs the same configuration and compilation unit set")
    counts=dict(identical=0,debug_only=0,edited=0,boot=0,other=0)
    detail={}
    for k,src in original.items():
        left,right=control["files"][k],test["files"][k]
        if left==right:
            group="identical"
        elif left[1]==right[1]:
            group="debug_only"
        elif src in b["changed"]:
            group="edited"
        elif k.startswith("arch/x86/boot/"):
            group="boot"
        else:
            group="other"
        counts[group]+=1
        if group not in ("identical","debug_only"):
            detail[k]=dict(source=src,group=group)
    return dict(control=control["build"],test=test["build"],before=tag(control),after=tag(test),
                objects=len(original),counts=counts,differences=detail)


def process(root,key,object_dir=None):
    home=root/"results"/key
    control=read(root/"models/selection.json")["compiler"]
    basepath=root/"analysis"/"objects"/(control+".json.gz")
    prior=load_gz(basepath)
    if prior["build"]!=control:
        raise ValueError("unexpected compiler control")
    path=home/"object-digests.json.gz"
    if object_dir is not None:
        fresh=take(object_dir,key,root)
        if not path.exists():
            write_gz(path,fresh)
        if load_gz(path)!=fresh:
            raise ValueError("different object digests")
    fresh=load_gz(path)
    if fresh["build"]!=key:
        raise ValueError("unexpected compiler candidate")
    doc=summary(root,prior,fresh)
    if object_dir is not None:
        save(home/"object-control.json",doc)
    if read(home/"object-control.json")!=doc:
        raise ValueError("unexpected compiler comparison")
    return doc


def snapshot(root,control,obj):
    data=take(obj,control,root)
    dest=root/"analysis"/"objects"/(control+".json.gz")
    if not dest.exists():
        dest.parent.mkdir(parents=True,exist_ok=True)
        write_gz(dest,data)
    if load_gz(dest)!=data:
        raise ValueError("inconsistent object input")
    print("Captured full and stripped hashes",control,len(data["files"]),tag(data),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("key")
    p.add_argument("objects",type=Path)
    p.add_argument("--before",action="store_true")
    args=p.parse_args()
    if args.before:
        snapshot(ROOT,args.key,args.objects)
    else:
        print(process(ROOT,args.key,args.objects))
