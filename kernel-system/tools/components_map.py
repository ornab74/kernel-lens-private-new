#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bind Kbuild's component lists to the checked module binaries in this lab."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tarfile

from provenance import ROOT, digest, write_gz, load_gz
from surface import read,tag
from deps import check_objects


def norm(rel):
    name=os.path.normpath(rel)
    if not name.endswith(".o") or name.startswith(("/","../")):
        raise ValueError("unexpected module constituent "+rel)
    return name


def requirements(meta):
    boot="arch/arm64/boot/Image" if meta.get("arch")=="arm64" else "arch/x86/boot/bzImage"
    return {".config":meta["config"],boot:meta["image"],"vmlinux":meta["elf"],
            **{k:v["sha256"] for k,v in meta["modules"].items()}}


def read_objects(folder,meta,archives=False,prefix=""):
    items={str(Path(k).with_suffix(".mod")):k for k in meta["modules"]}
    if not archives:
        check_objects(folder,meta)
        return {k:(folder/name).read_text() for name,k in items.items()}
    outstanding=requirements(meta)
    parts={}
    root=prefix.strip("/")+"/"
    # Only stream the archives made by the experiment. No extraction here.
    with subprocess.Popen(["zstd","-qdc",folder],stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout,mode="r|",bufsize=1024*1024) as tar:
            for member in tar:
                if not member.isfile() or not member.name.startswith(root):
                    continue
                name=member.name[len(root):]
                if name in outstanding:
                    with tar.extractfile(member) as f:
                        if hashlib.file_digest(f,"sha256").hexdigest()!=outstanding.pop(name):
                            raise ValueError("archived object tree differs "+name)
                if name in items:
                    with tar.extractfile(member) as f:
                        parts[items[name]]=f.read().decode()
        while proc.stdout.read(1024*1024):
            pass
        if proc.wait() or outstanding or set(parts)!=set(items.values()):
            raise ValueError("incomplete module or object tree")
    return parts


def linked_objects(doc,table):
    compiled={}
    for obj,path in table["compiled"].items():
        if compiled.setdefault(norm(obj),path)!=path:
            raise ValueError("different compilation units with the same name")
    answer={}
    for k,raw in doc["parts"].items():
        kept=[]
        for name in raw.split():
            o=norm(name)
            kept.append((o,compiled.get(o)))
        if not kept or len({item[0] for item in kept})!=len(kept):
            raise ValueError("incomplete or repeated object list for "+k)
        answer[k]=kept
    return answer


def path(root,key):
    return root/"dependencies/modules"/(key+".json.gz")


def verify(root,key,table=None):
    meta=read(root/"builds"/key/"build.json")
    if table is None:
        table=load_gz(root/"builds"/key/"index.json.gz")
    doc=load_gz(path(root,key))
    if (doc["key"]!=key or doc["image"]!=meta["image"] or doc["elf"]!=meta["elf"]
        or doc["modules"]!=tag(meta["modules"]) or doc["index"]!=meta["index_hash"]
        or doc["index"]!=tag(table) or doc["graph"]!=read(root/"dependencies"/(key+".json"))["graph"]
        or set(doc["parts"])!=set(meta["modules"]) or doc["lists"]!=tag(doc["parts"])):
        raise ValueError("different module components")
    return doc,linked_objects(doc,table)


def capture(key,objects,archived=False,prefix="",root=ROOT):
    meta=read(root/"builds"/key/"build.json")
    graph=read(root/"dependencies"/(key+".json"))
    parts=read_objects(objects,meta,archived,prefix)
    doc=dict(key=key,image=meta["image"],elf=meta["elf"],modules=tag(meta["modules"]),
             index=meta["index_hash"],graph=graph["graph"],lists=tag(parts),parts=parts)
    table=load_gz(root/"builds"/key/"index.json.gz")
    linked_objects(doc,table)
    file=path(root,key)
    file.parent.mkdir(exist_ok=True,parents=True)
    if not file.exists():
        write_gz(file,doc)
    locked,links=verify(root,key,table)
    if locked!=doc:
        raise ValueError("refuse to replace the original module lists")
    print(key,len(links),"modules",sum(map(len,links.values())),"component references",
          sum(p is None for rows in links.values() for o,p in rows),"unresolved",flush=True)
    return links


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("key",choices=["armstack","broadbase","broadstack"])
    ap.add_argument("objects",type=Path)
    ap.add_argument("--archived-prefix")
    a=ap.parse_args()
    capture(a.key,a.objects,bool(a.archived_prefix),a.archived_prefix)
