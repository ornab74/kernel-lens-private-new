#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bind Kbuild-generated inputs to recorded modules without revising any forecast."""
import argparse
from pathlib import Path
import re

import components_map
from surface import ROOT,read,save,tag,digest,load_gz

WIDE=("broadbase","broadstack","broadopt","zpages")
KEYS=("armstack",*WIDE)
RECORDS=Path("analysis/linked")
STORE=Path("notes/linked")
TOOL="tools/linked_inputs.py"


def record(key):
    if key not in KEYS:
        raise ValueError("unknown module cohort")
    return RECORDS/(key+".json")


def clean(path):
    if (not re.fullmatch(r"[-+.a-zA-Z_0-9/]+",path) or Path(path).is_absolute() or
            ".." in Path(path).parts or str(Path(path))!=path):
        raise ValueError("unexpected build path")
    return path


def declaration(text,obj):
    clean(obj)
    declarations=[line for line in text.splitlines() if line.startswith("source_")]
    prefix="source_"+obj+" := "
    if len(declarations)!=1 or not declarations[0].startswith(prefix):
        raise ValueError("missing primary input in "+obj)
    name=clean(declarations[0][len(prefix):])
    if Path(name).suffix not in (".S",".c",".s") or str(Path(name).with_suffix(".o"))!=obj:
        raise ValueError("different generated input for "+obj)
    return name


def keep(root,file):
    if not file.is_file() or file.is_symlink():
        raise ValueError("missing generated input "+str(file))
    sha=digest(file)
    path=STORE/(sha+file.suffix)
    out=root/path
    if not out.exists():
        out.parent.mkdir(exist_ok=True,parents=True)
        with out.open("xb") as f:
            f.write(file.read_bytes())
    if digest(out)!=sha:
        raise ValueError("different retained object")
    return path.as_posix()


def stored(root,filename,suffix):
    if (Path(filename).parent!=STORE or not re.fullmatch(r"[0-9a-f]{64}",Path(filename).stem)
            or Path(filename).suffix!=suffix or (root/filename).is_symlink() or
            digest(root/filename)!=Path(filename).stem):
        raise ValueError("different generated file "+filename)
    return root/filename


def proof(root,key,meta,table,objects=None):
    archive,modules=components_map.verify(root,key,table)
    path=record(key)
    observed={} if objects else read(root/path)["generated"]
    data={}
    inputs={}
    linked={}
    total=0
    for name,parts in sorted(modules.items()):
        clean(name)
        linked[name]=[]
        for obj,release in parts:
            total+=1
            if release:
                if release not in table["sources"] or release.startswith("@build/"):
                    raise ValueError("missing original input "+release)
                linked[name].append([obj,release])
                continue
            clean(obj)
            if objects:
                if (digest(objects/name)!=meta["modules"][name]["sha256"] or
                        (objects/name).with_suffix(".mod").read_text()!=archive["parts"][name]):
                    raise ValueError("generated constituent from another module "+name)
                p=objects/obj
                cmd=p.with_name("."+p.name+".cmd")
                source=declaration(cmd.read_text(),obj)
                block=dict(command=keep(root,cmd),output=keep(root,p),source=keep(root,objects/source))
            else:
                block=observed[obj]
                cmd=stored(root,block["command"],".cmd")
                stored(root,block["output"],".o")
                source=declaration(cmd.read_text(),obj)
                stored(root,block["source"],Path(source).suffix)
            item="@build/"+source
            target=block["source"]
            if inputs.setdefault(item,target)!=target or data.setdefault(obj,block)!=block:
                raise ValueError("conflicting build products")
            expected=table["sources"].get(item)
            if expected and expected!=Path(target).stem:
                raise ValueError("debug source and generated source disagree")
            linked[name].append([obj,item])
    if set(linked)!=set(meta["modules"]) or not total or not data:
        raise ValueError("missing component information")
    doc=dict(schema=1,key=key,image=meta["image"],modules=tag(meta["modules"]),index=meta["index_hash"],
             lists=archive["lists"],resolved=tag(linked),generated=data,inputs=inputs,
             count=len(linked),parts=total,additional=sorted(set(inputs)-table["sources"].keys()))
    if objects:
        save(root/path,doc)
    if read(root/path)!=doc:
        raise ValueError("stored generated data differ")
    return doc,linked


def inspect(root,key,objects=None):
    path=root/"builds"/key
    return proof(root,key,read(path/"build.json"),load_gz(path/"index.json.gz"),objects)


def receipt(root,key):
    doc,_=inspect(root,key)
    files=[record(key).as_posix(),TOOL]
    files.extend(sorted({p for v in doc["generated"].values() for p in v.values()}))
    return tag(doc),files


def wide_keys(key):
    if key=="broadbase":
        # This later evidence is recorded with the first wide result. The
        # original Arm64 pilot retains its earlier, release-only input labels.
        return ["armstack",key]
    return [key] if key in WIDE else []


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("key",choices=KEYS)
    p.add_argument("objects",type=Path,nargs="?",help="record original generated components")
    args=p.parse_args()
    d,_=inspect(ROOT,args.key,args.objects)
    print(args.key,d["count"],"modules",d["parts"],"references",len(d["generated"]),
          "generated",len(d["additional"]),"without prior source records",flush=True)
