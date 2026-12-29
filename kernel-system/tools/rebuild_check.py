#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Repeat ordinary Linux links in the same object directory and compare every artifact."""
from pathlib import Path
import argparse
import shutil
import tempfile
import deps
from build import variant
from learn import identity, ledger
from surface import ROOT, read, save, tag, digest


def proof(m,meta):
    return dict(image=m["image"],elf=m["elf"],config=m["config"],index=m["index_hash"],
                modules={k:v["sha256"] for k,v in m["modules"].items()},
                text=m["text"],id=m["build_id"],deps=meta["graph"])


def check(root,key):
    m=identity(root,key)
    graph,_=deps.verify(root,key)
    file=root/"analysis/rebuilds"/(key+".json")
    data=read(file)
    if data["equal"]!=proof(m,graph) or data["meta"]!=tag(m) or data["key"]!=key:
        raise ValueError("mismatched rebuilt image "+key)
    if digest(file.with_suffix(".log"))!=data["log"]:
        raise ValueError("rebuild log mismatch "+key)
    return data


def repeat(src,objects,key,jobs=4):
    expected=identity(ROOT,key)
    file=ROOT/"analysis/rebuilds"/(key+".json")
    if file.is_file():
        check(ROOT,key)
        print("verified previous comparison",key,flush=True)
        return
    if ((ROOT/"results"/key/"compiler.json").exists() or key=="coverage"
        or expected.get("arch","x86_64")!="x86_64"):
        raise ValueError("this rebuild procedure is for ordinary x86-64 builds")
    with tempfile.TemporaryDirectory(dir=objects.resolve().parent) as tmp:
        dest=Path(tmp)
        if key!="base":
            patch=ROOT/"patches"/(key+".patch")
            (dest/"patches").mkdir()
            shutil.copyfile(patch,dest/"patches"/patch.name)
        variant(src,objects,key,dest/"images",dest,jobs)
        rebuilt=read(dest/"builds"/key/"build.json")
        if rebuilt!=expected:
            fields=sorted(k for k in set(rebuilt)|set(expected) if rebuilt.get(k)!=expected.get(k))
            raise ValueError("repeat build differs for "+key+" in "+repr(fields))
        if digest(dest/"images"/key)!=expected["elf"]:
            raise ValueError("debug ELF mismatch")
        # The capture made by variant() took place with the patch applied.
        graph,_=deps.verify(dest,key)
        folder=ROOT/"dependencies"
        folder.mkdir(parents=True,exist_ok=True)
        packed=graph["graph"]+".json.gz"
        if not (folder/packed).is_file():
            shutil.copyfile(dest/"dependencies"/packed,folder/packed)
        record=folder/(key+".json")
        if record.is_file():
            old,_=deps.verify(ROOT,key)
            if old["graph"]!=graph["graph"]:
                raise ValueError("Kbuild dependencies changed")
        else:
            save(record,graph)
        file.parent.mkdir(parents=True,exist_ok=True)
        log=file.with_suffix(".log")
        shutil.copyfile(dest/"logs"/(key+"-build.log"),log)
        save(file,dict(key=key,meta=tag(rebuilt),commands=graph["command_files"],
                       log=digest(log),equal=proof(rebuilt,graph)))
        check(ROOT,key)
        print("identical image, debug ELF, index and",len(rebuilt["modules"]),"modules for",key,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("src",type=Path)
    p.add_argument("objects",type=Path)
    p.add_argument("keys",nargs="*")
    p.add_argument("-j",type=int,default=4)
    o=p.parse_args()
    keys=o.keys or ["base","mib","digits","smaps","batch","filemap","stack"]
    for key in keys:
        repeat(o.src,o.objects,key,o.j)
