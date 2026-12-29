#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Replay the formatter experiments from an independently built stack recipe.

The clean reporting build's physical source and object paths differ from
the recorded DWARF roots. An incremental run must recover the full
registered index for the known controls before a new image is eligible.
"""
from contextlib import contextmanager
from pathlib import Path
import argparse
import shutil
import subprocess
from tempfile import TemporaryDirectory
import zipfile

from surface import ROOT, save, read, digest, load_gz, tag
from build import patch_files
from check_recipe import validate
from deps import verify as dependency
from index import index
from learn import ledger
from provenance import RELEASE, check
from reproduce import debug_paths, settings, verified_kit
from wide_replay import measured

KEYS=("stack","base","digits","pairwrite","reportpair")
PATHS=("fs/seq_file.c","net/ipv4/proc.c","fs/proc/task_mmu.c")
OUT=Path("analysis/formatter-replay")
TOOLS=("tools/formatter_replay.py","tools/index.py","tools/deps.py")


def inputs(root,src):
    wanted=read(root/"builds/stack/build.json")
    release=root/"config/release.json.gz"
    actual=check(src,release,PATHS)
    if sorted(PATHS)!=wanted["changed"] or any(v[1]!=wanted["delta"][k] for k,v in actual.items()):
        raise ValueError("expected the independently rebuilt stack tree")
    seed={p:(src/p).read_bytes() for p in PATHS}
    result={"stack":seed}
    files=load_gz(release)["files"]
    with TemporaryDirectory() as tmp:
        scratch=Path(tmp)
        def patch(key,reverse=False):
            p=root/"patches"/(key+".patch")
            if set(patch_files(p))-set(PATHS):
                raise ValueError("unexpected source target")
            opt="-R" if reverse else "--forward"
            subprocess.run(["patch","-p1","-s","--batch",opt,"-F0","-i",p],cwd=scratch,check=True)
        def put(values):
            for p,raw in values.items():
                path=scratch/p
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(raw)
        put(seed)
        patch("stack",reverse=True)
        if any(digest(scratch/p)!=files[p][1] for p in PATHS):
            raise ValueError("reversed patch differs from release")
        result["base"]={p:(scratch/p).read_bytes() for p in PATHS}
        for key in KEYS[2:]:
            put(result["base"])
            patch(key)
            result[key]={p:(scratch/p).read_bytes() for p in PATHS}
    if (result["digits"][PATHS[0]]!=seed[PATHS[0]] or
            result["pairwrite"][PATHS[0]]!=(root/"notes/counter-samples/pairwrite.c").read_bytes()):
        raise ValueError("different native and kernel helper sources")
    for p in PATHS:
        if result["reportpair"][p]!=(result["pairwrite"] if p==PATHS[0] else seed)[p]:
            raise ValueError("combined patch changes a second factor")
    return result


@contextmanager
def installed(src,initial,desired):
    changed=[]
    try:
        for p,data in desired.items():
            path=src/p
            if path.is_symlink() or path.read_bytes()!=initial[p]:
                raise ValueError("unrecognized temporary source state")
            # Refresh all three touched files. In particular, restore a
            # prior step's changes even when this step keeps the initial bytes.
            path.write_bytes(data)
            changed.append(p)
        yield
    finally:
        for p in changed:
            if (src/p).read_bytes()==desired[p]:
                (src/p).write_bytes(initial[p])


def proof(meta,graph):
    return dict(meta=tag(meta),image=meta["image"],elf=meta["elf"],text=meta["text"],
                config=meta["config"],index=meta["index_hash"],modules=tag(meta["modules"]),
                source=meta["delta"],graph=graph["graph"],mapped=meta["mapped"])


def check_registered(root,record):
    name=record["build"]
    meta=read(root/"builds"/name/"build.json")
    graph,_=dependency(root,name)
    observed=proof(meta,graph)
    different=[f for f in observed if observed[f]!=record["verified"].get(f)]
    if different:
        raise ValueError("relocated "+name+" differs in "+str(different))


def run(work,out,kit,jobs,targets=KEYS,root=ROOT):
    src=work/RELEASE
    obj=work/"objects"
    if not work.is_dir() or out==work or jobs<1 or src.is_symlink() or obj.is_symlink():
        raise ValueError("use an independent completed stack rebuild")
    if set(targets)-set(KEYS):
        raise ValueError("unknown comparison")
    entry=next(e for e in ledger(root) if e["build"]=="stack")
    recipe=root/"analysis/recipes/stack"
    validate(root,entry,recipe)
    packaged=verified_kit(kit,"stack",root/"linux-6.12.123.tar.gz")
    with zipfile.ZipFile(recipe/"recipe.zip") as z:
        if z.read(RELEASE+"-stack/recipe.json")!=(kit/"recipe.json").read_bytes():
            raise ValueError("use the published recipe for this check")
    logical=debug_paths(kit/"logs/stack-build.log")
    if logical!=debug_paths(root/"logs/stack-build.log") or logical==[str(src),str(obj)]:
        raise ValueError("wrong logical roots")
    groups=inputs(root,src)
    cmd,env=settings("stack",work,src,obj,root=kit,kit=packaged)
    if not (out/"steps/stack.json").exists():
        measured(src,obj,packaged["meta"])
    out.mkdir(parents=True,exist_ok=True)
    for key in targets:
        receipt=out/"steps"/(key+".json")
        log=out/"steps"/(key+".log")
        log.parent.mkdir(exist_ok=True,parents=True)
        if receipt.exists():
            validate_step(root,out,key)
            print("Already checked",key,flush=True)
            continue
        for prev in KEYS[:KEYS.index(key)]:
            if not (out/"steps"/(prev+".json")).exists():
                raise ValueError("establish control "+prev+" first")
        changed=sorted(p for p in PATHS if groups[key][p]!=groups["base"][p])
        print("Rebuilding",key,"with original DWARF names",logical,flush=True)
        with installed(src,groups["stack"],groups[key]):
            with log.open("xb") as f:
                subprocess.run(cmd+["-j"+str(jobs),"bzImage","modules"],env=env,check=True,
                               stdout=f,stderr=subprocess.STDOUT)
            dest=out/"builds"/key
            meta=index(src,obj,dest,changed,root/"config/linux.config",root/"config/release.json.gz",
                       recorded=logical)
            graph,_=dependency(out,key)
            measured(src,obj,meta)
            if key in KEYS[3:]:
                dest_image=out/"images"/key
                dest_image.parent.mkdir(exist_ok=True,parents=True)
                with (obj/"vmlinux").open("rb") as orig,dest_image.open("xb") as copy:
                    shutil.copyfileobj(orig,copy,2**20)
                if digest(dest_image)!=meta["elf"]:
                    raise ValueError("different debug image")
        if any((src/p).read_bytes()!=groups["stack"][p] for p in PATHS):
            raise ValueError("did not restore source")
        record=dict(build=key,logical=logical,physical=debug_paths(log),
                    recipe=digest(recipe/"recipe.zip"),log=digest(log),
                    tools={p:digest(root/p) for p in TOOLS},verified=proof(meta,graph),
                    commands=graph["command_files"])
        if (root/"builds"/key/"build.json").exists():
            check_registered(root,record)
        save(receipt,record)
        validate_step(root,out,key)
        print("Replayed",key,meta["image"],flush=True)


def validate_step(root,out,key,registered=False):
    rec=read(out/"steps"/(key+".json"))
    log=out/"steps"/(key+".log")
    if (rec["build"]!=key or rec["log"]!=digest(log) or rec["physical"]!=debug_paths(log)
            or rec["logical"]!=debug_paths(root/"logs/stack-build.log")
            or rec["recipe"]!=digest(root/"analysis/recipes/stack/recipe.zip")
            or rec["tools"]!={f:digest(root/f) for f in TOOLS}
            or any(a==b for a,b in zip(rec["physical"],rec["logical"]))):
        raise ValueError("inconsistent relocation receipt")
    if registered:
        check_registered(root,rec)
    else:
        meta=read(out/"builds"/key/"build.json")
        graph,_=dependency(out,key)
        if (rec["commands"]!=graph["command_files"] or rec["verified"]!=proof(meta,graph) or
                digest(out/"builds"/key/"bzImage")!=meta["image"]):
            raise ValueError("different physical build proof")
        if key in KEYS[3:] and digest(out/"images"/key)!=meta["elf"]:
            raise ValueError("missing debug results")
    return rec


def publish(root=ROOT,out=None):
    for key in KEYS:
        if out:
            rec=validate_step(root,out,key)
            check_registered(root,rec)
            for suffix in (".log",".json"):
                path=Path("steps")/(key+suffix)
                target=root/OUT/path
                target.parent.mkdir(exist_ok=True,parents=True)
                if not target.exists():
                    shutil.copyfile(out/path,target)
                if digest(target)!=digest(out/path):
                    raise ValueError("existing receipt differs")
        validate_step(root,root/OUT,key,registered=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--work",type=Path)
    ap.add_argument("--out",type=Path)
    ap.add_argument("--kit",type=Path)
    ap.add_argument("--publish",action="store_true")
    ap.add_argument("--verify",action="store_true")
    ap.add_argument("-j",type=int,default=2)
    ap.add_argument("keys",nargs="*")
    opt=ap.parse_args()
    if opt.verify:
        publish()
    elif opt.publish:
        publish(out=opt.out.resolve())
    else:
        run(opt.work.resolve(),opt.out.resolve(),opt.kit.resolve(),opt.j,opt.keys or KEYS)
