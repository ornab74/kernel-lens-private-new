#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Preserve a completed but non-identical replay apart from successful recipes."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
from check_recipe import audit_archive
from index import attest
from learn import identity, ledger
from provenance import RELEASE
from reproduce import compare, compiler_evidence, debug_paths
from surface import ROOT, read, save, tag, digest


def contents(path):
    """Hash each nonempty file-backed section separately. No normalization."""
    arguments=["readelf","--section-headers","--wide",str(path)]
    text=subprocess.check_output(arguments,env={**os.environ,"LC_ALL":"C"},text=True)
    table={}
    with path.open("rb") as f:
        for row in text.splitlines():
            entry=re.match(r"^\s*\[\s*[1-9]\d*\]\s+(\S+)\s+(\S+)\s+\S+\s+(\S+)\s+(\S+)\s",row)
            if not entry:
                continue
            name,kind,offset,size=entry.groups()
            count=int(size,16)
            if count==0 or kind=="NOBITS":
                continue
            if name in table:
                raise ValueError("duplicate ELF section name")
            f.seek(int(offset,16))
            raw=f.read(count)
            if len(raw)!=count:
                raise ValueError("truncated ELF input")
            table[name]={"bytes":count,"sha256":hashlib.sha256(raw).hexdigest()}
    if not {".text",".rodata",".data",".debug_line"}<=table.keys():
        raise ValueError("incomplete debug kernel")
    return table


def changed(base,repeat):
    return sorted(k for k in set(base)|set(repeat) if base.get(k)!=repeat.get(k))


def differences_in_flags(records,root,key):
    source=root/"results"/key/"inline.json"
    expected={r["object"]:r for r in read(source)["units"] if r["status"]!="fallback"} if source.is_file() else {}
    if any(row["object"]!=filename for filename,row in records.items()):
        raise ValueError("different inlining record name")
    return dict(extra=sorted(records.keys()-expected.keys()),missing=sorted(expected.keys()-records.keys()),
                changed=sorted(p for p in expected.keys()&records.keys() if expected[p]!=records[p]))


def review_one(root,entry,folder,images=None):
    key=entry["build"]
    manifest,feedback=audit_archive(folder/"recipe.zip",root,key,entry)
    meta=manifest["meta"]
    doc=read(folder/"diagnostic.json")
    result=read(folder/"comparison.json")
    if doc["build"]!=key or doc["kit"]!=digest(folder/"recipe.zip") or doc["log"]!=digest(folder/"build.log"):
        raise ValueError("different diagnostic inputs")
    if set(debug_paths(folder/"build.log")) & set(debug_paths(root/"logs"/(key+"-build.log"))):
        raise ValueError("need a relocated build")
    want=compare(meta,doc["attestation"],result["modules"])
    want.update(build=key,ledger=entry["hash"],config=meta["config"],release=meta["release_sha"],
                compiler=feedback,script=manifest["inputs"]["tools/reproduce.py"])
    if want!=result or result["exact"] or tag(result)!=doc["comparison"]:
        raise ValueError("unexpected diagnostic result")
    if changed(doc["recorded"],doc["replay"])!=doc["changed"]:
        raise ValueError("section comparison changed")
    for side,info in [("recorded",meta),("replay",doc["attestation"])]:
        if doc[side][".text"]!=dict(bytes=info["text_bytes"],sha256=info["text"]):
            raise ValueError("code section disagrees with the image")
    if images is not None:
        if digest(images/key)!=meta["elf"] or contents(images/key)!=doc["recorded"]:
            raise ValueError("different recorded debug ELF")
    if "inline" in doc or (folder/"inline.json").is_file():
        records=read(folder/"inline.json")
        if (tag(records)!=doc["inline"] or
                differences_in_flags(records,root,key)!=doc["flag_differences"]):
            raise ValueError("different inlining diagnostics")
    return dict(build=key,different=result["different"],modules=result["module_differences"],
                changed=doc["changed"],profiles=feedback["accepted"] if feedback else None)


def review(root,rows,images=None):
    entries={r["build"]:r for r in rows}
    return [review_one(root,entries[d.name],d,images)
            for d in sorted((root/"analysis"/"diagnostics").glob("*"))]


def record(key,work,archive,images,root=ROOT):
    entry=next(row for row in ledger(root) if row["build"]==key)
    meta=identity(root,key)
    source=work/RELEASE
    obj=work/"objects"
    _,feedback=audit_archive(archive,root,key,entry)
    if digest(obj/".config")!=meta["config"] or compiler_evidence(work,key,root)!=feedback:
        raise ValueError("different settings or training input")
    if debug_paths(work/"build.log")!=[str(source),str(obj)]:
        raise ValueError("unexpected build paths")
    info=attest(source,obj/"arch/x86/boot/bzImage",obj/"vmlinux")
    modules={p.relative_to(obj).as_posix():digest(p) for p in obj.rglob("*.ko")}
    result=read(work/"comparison.json")
    if result["exact"] or compare(meta,info,modules)["exact"] or modules!=result["modules"]:
        raise ValueError("expected a completed non-identical build")
    before,after=contents(images/key),contents(obj/"vmlinux")
    doc=dict(build=key,kit=digest(archive),log=digest(work/"build.log"),comparison=tag(result),
             attestation=info,recorded=before,replay=after,changed=changed(before,after))
    directory=root/"analysis"/"diagnostics"/key
    directory.mkdir(exist_ok=True,parents=True)
    flags={p.relative_to(work/"inline").as_posix()[:-5]:read(p)
           for p in (work/"inline").rglob("*.o.json")}
    differences=differences_in_flags(flags,root,key)
    if any(differences.values()):
        save(directory/"inline.json",flags)
        doc.update(inline=tag(flags),flag_differences=differences)
    for p,n in [(archive,"recipe.zip"),(work/"build.log","build.log"),(work/"comparison.json","comparison.json")]:
        target=directory/n
        if not target.exists():
            shutil.copyfile(p,target)
        if digest(target)!=digest(p):
            raise ValueError("existing copy differs")
    save(directory/"diagnostic.json",doc)
    return review_one(root,entry,directory,images)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("key")
    for item in ("work","archive","images"):
        ap.add_argument(item,type=Path)
    a=ap.parse_args()
    print(record(a.key,a.work.resolve(),a.archive.resolve(),a.images.resolve()))
