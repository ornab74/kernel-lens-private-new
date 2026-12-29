#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Recheck a wide variant by continuing a verified, relocated broadbase build.

This command uses only an experiment's own build directory. The source is
checked before use and restored after Kbuild. Each accepted step checks the
boot image, debug image, executable section, build ID and all module digests.
"""
import argparse
from contextlib import contextmanager
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from surface import ROOT, read, save, load_gz, tag, digest
from provenance import RELEASE, check
from reproduce import compare, debug_paths, settings, verified_kit
from index import attest
from learn import ledger
from refresh import patched

BASE="broadbase"
OPT="broadopt"
STEPS={"zpages":(BASE,), "broadstack":(BASE,"zpages"), OPT:("broadstack",), "joint":(OPT,)}
FOLDER=Path("analysis/incremental")
FILES=("tools/wide_replay.py","tools/reproduce.py","tools/replay-cc","tools/refresh.py")
EXTRA=("tools/feedback-cc","tools/locality-cc","tools/linepaths.py","tools/linepaths.cc",
       "tools/broad_coverage.py","tools/wideopt.py","config/broad-feedback.json",
       "models/broadopt/wide-plan.json","models/locality/plan-compiler.json")
COMMAND="CC=$(if $(filter $@,$(LENS_UNITS)),$(LENS_COMPILER),$(LENS_ORDINARY))"


def require_exact(meta,info,modules):
    result=compare(meta,info,modules)
    if not result["exact"]:
        raise ValueError(f"different binary fields {result['different']}, "
                         f"{len(result['module_differences'])} modules, first {result['module_differences'][:3]}")
    return dict(**info,modules=tag(modules),count=len(modules))


def measured(src,obj,meta):
    if digest(obj/".config")!=meta["config"]:
        raise ValueError("different Kconfig")
    binary=attest(src,obj/"arch/x86/boot/bzImage",obj/"vmlinux")
    modules={p.relative_to(obj).as_posix():digest(p) for p in obj.rglob("*.ko")}
    return require_exact(meta,binary,modules)


def expected(meta):
    return require_exact(meta,{k:meta[k] for k in ("image","elf","text","image_bytes","text_bytes","build_id")},
                         {n:r["sha256"] for n,r in meta["modules"].items()})


def decisions(reports,inlines):
    """Keep decisions, flags and counters. Diagnostic strings can contain physical paths."""
    keys=("object","status","input","flags","arcs","functions","missing")
    normal=lambda rows,cols:sorted([{k:r[k] for k in cols} for r in rows],key=lambda r:r["object"])
    gcc=normal(reports,keys)
    inline=normal(inlines,("object","status","options"))
    if not inline or not gcc or any(len(rows)!=len({x["object"] for x in rows}) for rows in (gcc,inline)):
        raise ValueError("missing or repeated compiler reports")
    return dict(feedback=tag(gcc),inlining=tag(inline),units=len(gcc),
                accepted=sum(r["status"]=="applied" for r in gcc),
                inlined=sum(r["status"]=="applied" for r in inline))


def expected_compiler(root):
    folder=root/"results"/OPT
    return decisions(load_gz(folder/"gcc.json.gz"),read(folder/"inline.json")["units"])


@contextmanager
def optimized(obj,source,folder,cmd,env,inherit=False):
    import broad_coverage,wideopt,linepaths
    spec=wideopt.plan()
    if spec!=read(ROOT/wideopt.LOCK):
        raise ValueError("different training selection")
    adapter=linepaths.enable(obj,source,env["LENS_RECORDED_SOURCE"],env)
    if adapter!=linepaths.check(ROOT,"tuned"):
        raise ValueError("different GCC path plugin")
    # Kbuild compares the expanded compiler field separately for each object.
    # Only the selected files change compiler. All others keep exactly the
    # primary-file adapter used for the clean reference.
    ordinary=cmd.pop()
    if not ordinary.startswith("CC="):
        raise ValueError("no ordinary compiler adapter")
    cmd.append(COMMAND)
    special=str(ROOT/"tools/feedback-cc")+" "+linepaths.FLAG
    special+=" -fmacro-prefix-map="+env["LENS_RECORDED_SOURCE"]+"/="
    env.update(LENS_ORDINARY=ordinary[3:],LENS_COMPILER=special,
               LENS_INPUT=str(ROOT/broad_coverage.INPUT),LENS_OBJECTS=str(obj),
               LENS_REPORT=str(folder/"feedback"),LENS_UNITS=" ".join(spec["targets"]),
               LENS_GCC=str(ROOT/"tools/locality-cc"),LENS_LOCALITY=str(ROOT/wideopt.RECIPE),
               LENS_LOCAL_LOG=str(folder/"inline"))
    with tempfile.TemporaryDirectory() as tmp:
        inputs=broad_coverage.profiles(Path(tmp))
        if inputs!=read(ROOT/broad_coverage.INPUT):
            raise ValueError("different reconstructed training inputs")
        with wideopt.placed(obj,spec,inputs,Path(tmp)/"profiles"):
            yield
    rows=[read(p) for p in (folder/"feedback").rglob("*.o.json")]
    others=[read(p) for p in (folder/"inline").rglob("*.o.json")]
    if inherit:
        # The driver build may reuse every already optimized object. If
        # Kbuild recompiled any, recheck their actual policy and counters.
        previous=ROOT/"results"/OPT
        gcc={r["object"]:r for r in load_gz(previous/"gcc.json.gz")}
        inline={r["object"]:r for r in read(previous/"inline.json")["units"]}
        for current,expected,cols in ((rows,gcc,("object","status","input","flags","arcs","functions","missing")),
                (others,inline,("object","status","options"))):
            for r in current:
                if any(r[k]!=expected[r["object"]][k] for k in cols):
                    raise ValueError("different inherited compiler decision")
        return
    applied=wideopt.inline_evidence(spec,read(ROOT/wideopt.RECIPE),rows,{o["object"]:o for o in others})
    result=decisions(rows,applied["units"])
    save(folder/"decisions.json",result)
    if result!=expected_compiler(ROOT):
        raise ValueError("compiler decisions differ")


def manifest(root,entries,key,starting):
    if key not in STEPS or starting not in STEPS[key]:
        raise ValueError("unsupported reuse edge")
    registered={e["build"]:e for e in entries}
    controls={}
    for k in (BASE,starting,key):
        meta=read(root/"builds"/k/"build.json")
        entry=registered[k]
        u=entry["update"]
        if u["image"]!=meta["image"] or u["index"]!=meta["index_hash"]:
            raise ValueError("different registered build")
        controls[k]=dict(ledger=entry["hash"],files=tag(meta),config=meta["config"],**expected(meta))
    if any(d["config"]!=controls[BASE]["config"] or not d["count"] for d in controls.values()):
        raise ValueError("configuration changed")
    sources=FILES+("patches/"+key+".patch",)+(EXTRA if key in (OPT,"joint") else ())
    return dict(schema=1,key=key,starting=starting,reference=controls[BASE],before=controls[starting],
                after=controls[key],inputs={s:digest(root/s) for s in sources},
                compiler=expected_compiler(root) if key==OPT else None)


def validate(root,entries,folder):
    record=read(folder/"proof.json")
    key=folder.name
    expected=manifest(root,entries,key,record["starting"])
    paths=debug_paths(folder/"build.log")
    if set(paths)&set(debug_paths(root/"logs"/(key+"-build.log"))):
        raise ValueError("not a relocated rebuild")
    if record!=dict(**expected,paths=paths,log=digest(folder/"build.log")):
        raise ValueError("different evidence for incremental rebuild")
    return record


def review(root,entries):
    results=[]
    path=root/FOLDER
    if not path.exists():
        return results
    if set(p.name for p in path.iterdir())-set(STEPS):
        raise ValueError("unknown incremental record")
    clean=root/"analysis/recipes"/BASE
    routes={BASE:debug_paths(clean/"build.log")}
    for key in STEPS:
        if not (path/key).exists():
            continue
        r=validate(root,entries,path/key)
        if routes.get(r["starting"])!=r["paths"]:
            raise ValueError("missing relocated predecessor")
        routes[key]=r["paths"]
        results.append(r)
    return results


def run(work,key,starting,kit,jobs,host=None):
    from contextlib import nullcontext
    src=work/RELEASE
    obj=work/"objects"
    if jobs<1 or re.search(r"[\s=]",str(work)+str(kit)+str(ROOT)):
        raise ValueError("positive job count and simple local paths required")
    if src.is_symlink() or obj.is_symlink() or not src.is_dir() or not obj.is_dir():
        raise ValueError("use only a disposable completed recipe workspace")
    entries=ledger(ROOT)
    rec=manifest(ROOT,entries,key,starting)
    paths=[str(src),str(obj)]
    if paths!=debug_paths(work/"build.log") or set(paths)&set(debug_paths(ROOT/"logs"/(key+"-build.log"))):
        raise ValueError("need the relocated recipe workspace")
    reference=read(ROOT/"builds"/BASE/"build.json")
    clean=read(work/"comparison.json")
    if (not clean["exact"] or clean["ledger"]!=rec["reference"]["ledger"] or
        clean["image"]!=reference["image"] or clean["elf"]!=reference["elf"] or
        tag(clean["modules"])!=rec["reference"]["modules"]):
        raise ValueError("need the successful clean reference first")
    if kit!=ROOT:
        fresh=verified_kit(kit,BASE,ROOT/(RELEASE+".tar.gz"))
        if fresh["meta"]!=reference or digest(kit/"tools/replay-cc")!=rec["inputs"]["tools/replay-cc"]:
            raise ValueError("use the same compiler adapter as the clean build")
    if starting!=BASE:
        old=validate(ROOT,entries,work/"branches"/starting)
        if old["after"]!=rec["before"] or old["paths"]!=paths:
            raise ValueError("wrong previous build")
    check(src,ROOT/"config/release.json.gz",[])
    before=read(ROOT/"builds"/starting/"build.json")
    target=read(ROOT/"builds"/key/"build.json")
    if measured(src,obj,before)!=expected(before):
        raise ValueError("previous kernel changed")
    cmd,env=settings(BASE,work,src,obj,host,kit)
    folder=work/"branches"/key
    folder.mkdir(exist_ok=False,parents=True)
    print("Rebuilding",key,"from verified",starting,flush=True)
    with patched(src,key) as paths_changed:
        if paths_changed!=target["changed"] or any(digest(src/p)!=target["delta"][p] for p in paths_changed):
            raise ValueError("different source edit")
        setup=optimized(obj,src,folder,cmd,env,key=="joint") if key in (OPT,"joint") else nullcontext()
        with setup,(folder/"build.log").open("xb") as out:
            subprocess.run([*cmd,"-j"+str(jobs),"bzImage","modules"],env=env,stdout=out,
                           stderr=subprocess.STDOUT,check=True)
        if measured(src,obj,target)!=expected(target):
            raise ValueError("different kernel or module")
    check(src,ROOT/"config/release.json.gz",[])
    save(folder/"proof.json",dict(**rec,paths=paths,log=digest(folder/"build.log")))
    r=validate(ROOT,entries,folder)
    print(key,"verified boot, debug ELF, executable text, build ID and",r["after"]["count"],"modules",flush=True)
    return folder


def publish(folder):
    entries=ledger(ROOT)
    r=validate(ROOT,entries,folder)
    proof=ROOT/FOLDER/folder.name
    clean=ROOT/"analysis/recipes"/BASE
    from check_recipe import validate as certified
    certified(ROOT,next(e for e in entries if e["build"]==BASE),clean)
    if debug_paths(clean/"build.log")!=r["paths"]:
        raise ValueError("unrelated reference proof")
    if r["starting"]!=BASE and validate(ROOT,entries,ROOT/FOLDER/r["starting"])["after"]!=r["before"]:
        raise ValueError("missing parent")
    proof.mkdir(exist_ok=False,parents=True)
    for name in ("build.log","proof.json"):
        shutil.copyfile(folder/name,proof/name)
    return review(ROOT,entries)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work",type=Path)
    parser.add_argument("key",choices=STEPS)
    parser.add_argument("--from-build",choices=(BASE,"zpages","broadstack",OPT),required=True)
    parser.add_argument("--kit",type=Path,default=ROOT,help="same extracted broadbase recipe as the starting build")
    parser.add_argument("--host",type=Path)
    parser.add_argument("-j",type=int,default=4)
    parser.add_argument("--record",action="store_true",help="add a new proof to a new experiment")
    a=parser.parse_args()
    evidence=run(a.work.resolve(),a.key,a.from_build,a.kit.resolve(),a.j,a.host)
    if a.record:
        publish(evidence)
