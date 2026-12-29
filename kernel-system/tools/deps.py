#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Collect actual Kbuild input and configuration dependencies for the linked build."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
from provenance import ROOT, digest, load_gz, canon, write_gz
from surface import read, save, tag


def collect(src,obj,compiled,files,spellings=None):
    source=src.resolve().as_posix()+"/"
    object_names=sorted(compiled)
    inputs=defaultdict(list)
    options=defaultdict(list)
    totals=hashlib.sha256()
    lines=re.compile(r"^  (/[^$\n]+?)\s+\\$",re.M)
    flags=re.compile(r"\$\(wildcard include/config/([A-Za-z0-9_]+)\)")
    # Kbuild can spell the same included file with a different relative prefix.
    seen={}
    for j,unit in enumerate(object_names):
        rel=Path(unit)
        cmdfile=obj/rel.parent/("."+rel.name+".cmd")
        raw=cmdfile.read_bytes()
        totals.update(canon([unit,hashlib.sha256(raw).hexdigest()]))
        cmd=raw.decode("utf8",errors="replace")
        declaration="source_"+unit+" := "
        if declaration+source+compiled[unit]+"\n" not in cmd:
            # Arm Kbuild may refer to shared sources via ../ components.
            # Require the compiler's actual path to resolve to the pinned file.
            candidates=[s[len(declaration):] for s in cmd.splitlines() if s.startswith(declaration)]
            if (len(candidates)!=1 or not candidates[0].startswith(source) or
                Path(candidates[0]).resolve(strict=True)!=Path(source+compiled[unit])):
                raise ValueError("compiler input mismatch "+unit)
        names={compiled[unit]}
        reads=lines.findall(cmd)
        for text in reads:
            if text not in seen:
                path=os.path.normpath(text)
                name=path[len(source):] if path.startswith(source) else None
                seen[text]=name if name in files else None
            if seen[text]:
                names.add(seen[text])
        if spellings is not None:
            for text in sorted(set(reads)):
                p=seen[text]
                if p and text.startswith(source) and text!=source+p:
                    spellings.append(dict(unit=unit,path=p,spelling=text[len(source):],trace=(source+p in reads)))
        for p in names:
            inputs[p].append(j)
        for option in set(flags.findall(cmd)):
            options["CONFIG_"+option].append(j)
    # Deduplicate identical sets of consumers. Store an inverted index for
    # the interactive file and configuration lookups.
    references={}
    def pack(mapping):
        return {n:references.setdefault(tuple(ids),len(references)) for n,ids in sorted(mapping.items())}
    paths=pack(inputs)
    symbols=pack(options)
    graph=dict(objects=object_names,sources=[compiled[k] for k in object_names],
               readers=[list(k) for k in references],paths=paths,options=symbols)
    return graph,totals.hexdigest()


def check_objects(obj,m):
    if digest(obj/".config")!=m["config"] or digest(obj/"vmlinux")!=m["elf"]:
        raise ValueError("different object tree")
    image={"arm64":"arch/arm64/boot/Image","riscv64":"arch/riscv/boot/Image"}.get(m.get("arch"),"arch/x86/boot/bzImage")
    if digest(obj/image)!=m["image"]:
        raise ValueError("image mismatch")
    if any(digest(obj/p)!=v["sha256"] for p,v in m["modules"].items()):
        raise ValueError("module mismatch")


def size(graph):
    return dict(units=len(graph["objects"]),paths=len(graph["paths"]),
              edges=sum(len(graph["readers"][i]) for i in graph["paths"].values()),
              settings=len(graph["options"]),
              config_edges=sum(len(graph["readers"][i]) for i in graph["options"].values()))


def capture(src,obj,build,release=None,ready=None,spellings=None):
    root=build.parents[1]
    m=read(build/"build.json")
    check_objects(obj,m)
    idx=load_gz(build/"index.json.gz")
    if tag(idx)!=m["index_hash"]:
        raise ValueError("different compiler index")
    if release is None:
        release=load_gz(ROOT/"config/release.json.gz")["files"]
    if ready is None:
        spellings=[] if m.get("arch","x86_64")=="x86_64" else None
        ready=collect(src,obj,idx["compiled"],release,spellings)
    graph,cmdhash=ready
    out=root/"dependencies"
    out.mkdir(exist_ok=True,parents=True)
    sha=tag(graph)
    path=out/(sha+".json.gz")
    if not path.exists():
        write_gz(path,graph)
    elif load_gz(path)!=graph:
        raise ValueError("different dependency graph")
    meta=dict(build=build.name,image=m["image"],index=m["index_hash"],config=m["config"],
              graph=sha,command_files=cmdhash,**size(graph))
    save(out/(build.name+".json"),meta)
    if spellings is not None:
        save(out/"spellings"/(build.name+".json"),dict(graph=sha,command_files=cmdhash,
                                                       paths=spellings))
    print(build.name,"Kbuild inputs",meta["paths"],"edges",meta["edges"],"config references",
          meta["config_edges"],flush=True)
    return meta


def verify(root,key,cache=None):
    out=root/"dependencies"
    record=read(out/(key+".json"))
    m=read(root/"builds"/key/"build.json")
    if (record["image"]!=m["image"] or record["config"]!=m["config"]
              or record["index"]!=m["index_hash"] or record["build"]!=key):
        raise ValueError("incorrect compiler context")
    sha=record["graph"]
    if cache is None:
        cache={}
    if sha not in cache:
        g=load_gz(out/(sha+".json.gz"))
        if tag(g)!=sha or size(g)!={k:record[k] for k in size(g)}:
            raise ValueError("incorrect dependency data")
        if any(not row or min(row)<0 or max(row)>=len(g["objects"]) or row!=sorted(set(row))
               for row in g["readers"]):
            raise ValueError("invalid consumer IDs")
        catalog=root/"config/release.json.gz"
        if not catalog.exists():
            catalog=ROOT/"config/release.json.gz"
        release=load_gz(catalog)["files"]
        if set(g["paths"])-set(release):
            raise ValueError("outside release")
        if any(i not in g["readers"][g["paths"][p]] for i,p in enumerate(g["sources"])):
            raise ValueError("direct dependency missing")
        cache[sha]=g
    g=cache[sha]
    table=load_gz(root/"builds"/key/"index.json.gz")
    if dict(zip(g["objects"],g["sources"]))!=table["compiled"] or any(
            record[n]!=v for n,v in size(g).items()):
        raise ValueError("compiled units differ")
    return record,g


def checkpoint(root,rows,write=False):
    """Pin dependency metadata against a verified ledger prefix without rewriting it."""
    folder=root/"dependencies"
    record=folder/"complete.json"
    if not record.exists() and not write:
        return None
    prefix=rows
    if record.exists():
        expected=read(record)
        count=len(expected["files"])
        if not count or count>len(rows) or expected["through"]!=rows[count-1]["hash"]:
            raise ValueError("dependency checkpoint belongs to another journal")
        prefix=rows[:count]
    evidence={}
    graphs={}
    for row in prefix:
        key=row["build"]
        path=folder/(key+".json")
        data=read(path)
        u=row["update"]
        if (data["build"]!=key or data["image"]!=u["image"] or data["index"]!=u["index"]
            or not re.fullmatch(r"[0-9a-f]{64}",data["graph"])):
            raise ValueError("wrong dependency context "+key)
        sha=data["graph"]
        if sha not in graphs:
            graphs[sha]=digest(folder/(sha+".json.gz"))
        proof=dict(metadata=digest(path))
        candidate=folder/"spellings"/path.name
        if candidate.is_file():
            names=read(candidate)
            if any(names[k]!=data[k] for k in ("graph","command_files")) or any(
                    os.path.normpath(r["spelling"])!=r["path"] for r in names["paths"]):
                raise ValueError("different path spelling data "+key)
            proof["spellings"]=digest(candidate)
        evidence[key]=proof
    out=dict(schema=1,through=prefix[-1]["hash"],files=evidence,graphs=graphs)
    if record.exists() and read(record)!=out:
        raise ValueError("dependency checkpoint differs")
    if write:
        save(record,out)
    return out


def settings(path):
    values={}
    for text in path.read_text().splitlines():
        m=re.fullmatch(r"# (CONFIG_[A-Za-z0-9_]+) is not set",text)
        if m:
            values[m[1]]="n"
        elif text.startswith("CONFIG_") and "=" in text:
            key,raw=text.split("=",1)
            values[key]=raw
    return values


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("key")
    p.add_argument("src",type=Path)
    p.add_argument("obj",type=Path)
    opts=p.parse_args()
    capture(opts.src,opts.obj,ROOT/"builds"/opts.key)
    verify(ROOT,opts.key)
