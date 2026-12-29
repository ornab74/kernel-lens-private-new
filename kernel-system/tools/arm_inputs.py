#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify extended Arm64 configuration and map module inputs, including generated units."""
import argparse
from pathlib import Path
from arm_extend import FIRST, SECOND, CONFIG, check
from deps import settings
import linked_inputs as files
import components_map as components
from surface import ROOT,read,save,digest,tag,load_gz

KEYS=("armplus","armplusstack")
TOOLS=["tools/arm_inputs.py","tools/arm_extend.py","tools/components_map.py",files.TOOL]
CONFIGS=["config/"+p for p in (FIRST,SECOND,CONFIG,"armplus.json","armplus-choices.config")]


def configuration(root):
    c=root/"config"
    start=settings(c/FIRST)
    other=settings(c/SECOND)
    final=settings(c/CONFIG)
    doc=read(c/"armplus.json")
    used=dict(start)
    possible=settings(c/"armplus-choices.config")
    for key in doc["requested"]:
        if possible.get(key)!="m":
            raise ValueError("unsupported Arm64 module request "+key)
        used[key]="m"
    dec=check(start,other,used,final)
    dec.update(choices=digest(c/"armplus-choices.config"),initial=tag(start),wide=tag(other),
               resolved=digest(c/CONFIG),tool=digest(root/"tools/arm_extend.py"))
    if dec!=doc:
        raise ValueError("different resolved Arm64 configuration")
    return doc


def proof(root,key,meta,table,objects=None):
    if key not in KEYS or meta["arch"]!="arm64" or meta["config"]!=configuration(root)["resolved"]:
        raise ValueError("wrong build for extended Arm64 inputs")
    return module_proof(root,key,meta,table,objects)


def module_proof(root,key,meta,table,objects=None):
    """Resolve the Kbuild constituent list after verifying the architecture and config."""
    archive,modules=components.verify(root,key,table)
    path=root/files.RECORDS/(key+".json")
    entries={} if objects else read(path)["generated"]
    generated,inputs,links={},{},{}
    for name,parts in sorted(modules.items()):
        links[files.clean(name)]=[]
        for obj,src in parts:
            if src:
                if src not in table["sources"] or src.startswith("@build/"):
                    raise ValueError("unknown primary input "+src)
            else:
                files.clean(obj)
                if objects:
                    p=objects/obj
                    cmd=p.with_name("."+p.name+".cmd")
                    rel=files.declaration(cmd.read_text(),obj)
                    item=dict(command=files.keep(root,cmd),output=files.keep(root,p),
                              source=files.keep(root,objects/rel))
                else:
                    item=entries[obj]
                    cmd=files.stored(root,item["command"],".cmd")
                    rel=files.declaration(cmd.read_text(),obj)
                    files.stored(root,item["output"],".o")
                    files.stored(root,item["source"],Path(rel).suffix)
                src="@build/"+rel
                target=item["source"]
                if (inputs.setdefault(src,target)!=target or generated.setdefault(obj,item)!=item or
                    table["sources"].get(src,Path(target).stem)!=Path(target).stem):
                    raise ValueError("inconsistent generated input "+obj)
            links[name].append([obj,src])
    doc=dict(schema=1,key=key,image=meta["image"],modules=tag(meta["modules"]),
             index=meta["index_hash"],lists=archive["lists"],resolved=tag(links),
             generated=generated,inputs=inputs,count=len(links),parts=sum(map(len,links.values())),
             additional=sorted(set(inputs)-table["sources"].keys()))
    if objects and not path.exists():
        save(path,doc)
    if read(path)!=doc:
        raise ValueError("different Arm64 module inputs" if key in KEYS else "different module inputs")
    return doc,links


def inspect(root,key,objects=None):
    p=root/"builds"/key
    if objects:
        components.capture(key,objects,root=root)
    return proof(root,key,read(p/"build.json"),load_gz(p/"index.json.gz"),objects)[0]


def receipt(root,key):
    doc=inspect(root,key)
    paths=[*TOOLS,*CONFIGS,str(components.path(root,key).relative_to(root)),
           (files.RECORDS/(key+".json")).as_posix()]
    paths.extend(sorted({p for block in doc["generated"].values() for p in block.values()}))
    return tag(doc),paths


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("key",choices=KEYS)
    p.add_argument("objects",type=Path,nargs="?")
    a=p.parse_args()
    d=inspect(ROOT,a.key,a.objects)
    print(d["key"],d["count"],"modules",d["parts"],"constituents",len(d["generated"]),"generated")
