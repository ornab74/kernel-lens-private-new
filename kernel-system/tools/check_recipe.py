#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify a clean relocated rebuild against the exact recipe and registered build."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile
from surface import ROOT, save, read, tag, load_gz, digest
from learn import ledger, identity
from index import attest
from provenance import RELEASE,config_name
from reproduce import compare, compiler_evidence, debug_paths, COMPILER, inline_evidence


def audit_archive(path, root, key, entry):
    prefix=RELEASE+"-"+key+"/"
    with zipfile.ZipFile(path) as z:
        manifest=json.loads(z.read(prefix+"recipe.json"))
        names=[prefix+f for f in manifest["inputs"]]+[prefix+"recipe.json"]
        if sorted(names)!=sorted(z.namelist()):
            raise ValueError("different set of recipe members")
        for f,h in manifest["inputs"].items():
            if hashlib.sha256(z.read(prefix+f)).hexdigest()!=h:
                raise ValueError("different input "+f)
        meta=read(root/"builds"/key/"build.json")
        if (manifest["build"]!=key or manifest["ledger"]!=entry["hash"] or
            manifest["meta"]!=meta or manifest["gzip"]!=load_gz(root/"config/library.json.gz")["meta"]["gzip"] or
            manifest["graph"]!=read(root/"dependencies"/(key+".json"))):
            raise ValueError("recipe describes another build")
        cfg=config_name(key)
        if manifest["inputs"]["config/"+cfg]!=meta["config"]:
            raise ValueError("recipe configuration")
        if meta["changed"]:
            patch="patches/"+key+".patch"
            if manifest["inputs"][patch]!=digest(root/patch):
                raise ValueError("recipe change")
        feedback=None
        if key in COMPILER:
            profile=json.loads(z.read(prefix+"profiles.json"))
            for file,data in profile["files"].items():
                if manifest["inputs"]["inputs/"+file]!=data["feedback"]:
                    raise ValueError("recipe training profile")
            excluded=set(profile["excluded"])
            reports=load_gz(root/"results"/key/"gcc.json.gz")
            rows=sorted(tuple(r[k] for k in ("object","status","arcs","functions","input"))
                        for r in reports if str(Path(r["object"]).with_suffix(".gcda")) not in excluded)
            feedback=dict(reports=len(rows),accepted=sum(r[1]=="applied" for r in rows),
                          excluded=len(excluded),digest=tag(rows))
    return manifest,feedback


def validate(root,entry,folder):
    key=entry["build"]
    kit=folder/"recipe.zip"
    manifest,feedback=audit_archive(kit,root,key,entry)
    meta=manifest["meta"]
    doc=read(folder/"proof.json")
    result=read(folder/"comparison.json")
    log=folder/"build.log"
    paths=debug_paths(log)
    if set(debug_paths(root/"logs"/(key+"-build.log")))&set(paths):
        raise ValueError("the rebuild must use different source and object directories")
    if (doc["kit"]!=digest(kit) or doc["log"]!=digest(log) or doc["build"]!=key or
        doc["paths"]!=paths or doc["comparison"]!=tag(result)):
        raise ValueError("different recipe proof")
    want=compare(meta,doc["attestation"],doc["modules"])
    want.update(build=key,ledger=entry["hash"],config=meta["config"],release=meta["release_sha"],
                compiler=feedback,script=manifest["inputs"]["tools/reproduce.py"])
    if not want["exact"] or result!=want:
        raise ValueError("rebuild differs from the registered kernel")
    return dict(build=key,image=want["image"],elf=want["elf"],modules=len(want["modules"]),
                profiles=feedback["accepted"] if feedback else 0,recipe=doc["kit"])


def record(key,work,archive,root=ROOT):
    entry=next(e for e in ledger(root) if e["build"]==key)
    source=work/RELEASE
    objects=work/"objects"
    meta=identity(root,key)
    manifest,feedback=audit_archive(archive,root,key,entry)
    if digest(objects/".config")!=meta["config"] or compiler_evidence(work,key,root)!=feedback:
        raise ValueError("different settings or compiler feedback")
    inline_evidence(work,key,root)
    files=debug_paths(work/"build.log")
    if files!=[str(source),str(objects)]:
        raise ValueError("wrong build paths")
    info=attest(source,objects/"arch/x86/boot/bzImage",objects/"vmlinux")
    modules={p.relative_to(objects).as_posix():digest(p) for p in objects.rglob("*.ko")}
    if not compare(meta,info,modules)["exact"]:
        raise ValueError("different kernel or modules")
    directory=root/"analysis"/"recipes"/key
    directory.mkdir(exist_ok=True,parents=True)
    for p,n in [(archive,"recipe.zip"),(work/"build.log","build.log"),(work/"comparison.json","comparison.json")]:
        dst=directory/n
        if not dst.exists():
            shutil.copyfile(p,dst)
        if digest(dst)!=digest(p):
            raise ValueError("existing copy differs")
    doc=dict(kit=digest(archive),build=key,paths=files,log=digest(work/"build.log"),
             comparison=tag(read(work/"comparison.json")),attestation=info,modules=modules)
    save(directory/"proof.json",doc)
    return validate(root,entry,directory)


def review(root,records):
    entries={e["build"]:e for e in records}
    return [validate(root,entries[d.name],d) for d in sorted((root/"analysis"/"recipes").glob("*"))]


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key")
    parser.add_argument("work",type=Path)
    parser.add_argument("recipe",type=Path)
    a=parser.parse_args()
    print(record(a.key,a.work.resolve(),a.recipe.resolve()))
