#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Rebuild one x86-64 performance image from source and recorded training data.

No cached objects, original debug files or new guest measurements are inputs.
Write to a new working directory. Return nonzero if any binary differs.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from provenance import ROOT, RELEASE, ARCHIVE_SHA, digest, load_gz, check, canon, config_name
from index import attest
from build import patch_files

NAME=RELEASE+".tar.gz"
RECIPE="models/locality/plan-compiler.json"

COMPILER={"guided","locality","tuned","adapted","plainopt"}


def tag(data):
    return hashlib.sha256(canon(data)).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as out:
        out.write(canon(value)+b"\n")


def debug_paths(log):
    # Map DWARF paths only. These strings never select which files to read.
    with log.open(errors="replace") as f:
        lines=[f.readline(),f.readline()]
    found=[]
    for line in lines:
        m=re.search(r"Entering directory '(/[A-Za-z0-9+_.@/-]+)'",line)
        if not m or ".." in Path(m[1]).parts:
            raise ValueError("build log has no supported debug prefix")
        found.append(m[1])
    if found[0]==found[1]:
        raise ValueError("unexpected in-tree build")
    return found


def layout(key,meta,source,work,root=ROOT):
    config=config_name(key)
    conf=root/"config"/config
    if digest(conf)!=meta["config"]:
        raise ValueError("configuration does not match")
    obj=work/"objects"
    obj.mkdir()
    shutil.copyfile(conf,obj/".config")
    if meta["changed"]:
        patch=root/"patches"/(key+".patch")
        if sorted(patch_files(patch))!=meta["changed"]:
            raise ValueError("different source list")
        subprocess.run(["patch","-p1","--batch","--forward","-F0","-i",str(patch)],
                       cwd=source,check=True)
    delta=check(source,root/"config/release.json.gz",meta["changed"])
    if any(record[1]!=meta["delta"][p] for p,record in delta.items()):
        raise ValueError("different source bytes")
    return obj


def collect_profiles(work,obj,key,meta,root=ROOT):
    """Replay the exact gcda conversion. Never feed old counts to edited files."""
    from lines import prepare
    from notes import restore
    def prepared(k,name,logpath,folder):
        gd=folder/k
        notes=gd/"notes"
        dest=gd/"profiles"
        log=root/"logs"/k/"train"
        restore(notes,root/"notes"/name)
        trial=read(log/"trial.json")
        prepare(trial,log/"coverage.tar.gz",notes,gd/"raw",dest,gd/"profile-index.json")
        index=read(gd/"profile-index.json")
        if index!=read(root/logpath):
            raise ValueError("different training profile collection")
        return index,dest
    edited=key=="adapted"
    with tempfile.TemporaryDirectory(dir=work) as td:
        tmp=Path(td)
        base,original=prepared("coverage","coverage-gcc14.tar.zst","config/feedback.json",tmp)
        inputs=dict(base["files"])
        locations={k:original for k in inputs}
        masked=set()
        units=load_gz(root/"builds"/key/"index.json.gz")["compiled"]
        affected={str(Path(p).with_suffix(".gcda")) for p,s in units.items() if s in meta["changed"]}
        if edited:
            from refresh import CALIBRATION, NOTES,NEW,BLEND,blend
            doc,new=prepared(CALIBRATION,Path(NOTES).name,NEW,tmp)
            for p in affected:
                if p not in doc["files"]:
                    raise ValueError("new profile missing")
                inputs[p]=doc["files"][p]
                locations[p]=new
            expected=read(root/BLEND)
            if expected!=blend(root) or expected["files"]!=inputs:
                raise ValueError("different edited profile mixture")
        else:
            masked=affected&set(inputs)
        old=(root/"notes/source-root.txt").read_text().strip()
        aliases=profile_paths(tmp/"coverage/notes",set(inputs)-masked-(affected if edited else set()),old)
        if edited:
            aliases+=profile_paths(tmp/CALIBRATION/"notes",affected,old)
        graph=root/"dependencies"/"spellings"/(key+".json")
        if graph.exists():
            recorded=read(graph)
            context=read(root/"dependencies"/(key+".json"))
            if (recorded["graph"]!=context["graph"] or recorded["command_files"]!=context["command_files"]
                    or any(item not in recorded["paths"] for item in aliases)):
                raise ValueError("include spelling differs from the compiler")
            aliases=recorded["paths"]
        save(work/"locations.json",aliases)
        for p in sorted(set(inputs)-masked):
            if Path(p).is_absolute() or ".." in Path(p).parts or not p.endswith(".gcda"):
                raise ValueError("invalid count path")
            src=locations[p]/p
            if digest(src)!=inputs[p]["feedback"]:
                raise ValueError("different compiler input")
            (obj/p).parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(src,obj/p)
    payload=dict(files={k:v for k,v in inputs.items() if k not in masked},excluded=sorted(masked))
    save(work/"profiles.json",payload)
    return payload


def profile_paths(notes,data,old):
    """Recover literal include paths from GCC notes without changing a count."""
    prefix=os.fsencode(old)+b"/"
    expr=re.compile(re.escape(prefix)+rb"[A-Za-z0-9_+./-]+\.(?:h|c)\x00")
    aliases=[]
    for f in sorted(data):
        stem=Path(f)
        paths={os.fsdecode(m[len(prefix):-1]) for m in expr.findall((notes/stem.with_suffix(".gcno")).read_bytes())}
        for raw in sorted(paths):
            path=os.path.normpath(raw)
            if path==raw:
                continue
            if path.startswith("../") or path.startswith("/"):
                raise ValueError("unexpected path in compiler record")
            aliases.append(dict(unit=stem.with_suffix(".o").as_posix(),path=path,
                                spelling=raw,trace=path in paths))
    return aliases


def annotated_tree(source,dest,old,names,aliases=()):
    """Keep the physical inputs clean and give GCC the original file/line coordinates."""
    if not re.fullmatch(r"/[A-Za-z0-9_+@./-]+",str(old)):
        raise ValueError("bad training prefix")
    for p in sorted(names):
        if (not re.fullmatch(r"[A-Za-z0-9_+@./-]+",p) or Path(p).is_absolute() or
                ".." in Path(p).parts or Path(p).suffix not in (".c",".h",".S")):
            raise ValueError("bad compiler input "+p)
        target=dest/p
        target.parent.mkdir(exist_ok=True,parents=True)
        with target.open("xb") as f:
            variants=[(i,v) for i,v in enumerate(aliases) if v["path"]==p]
            if variants:
                f.write(b"#undef __KERNEL_LENS_FILE\n")
                for i,(j,v) in enumerate(variants):
                    raw=v["spelling"]
                    if os.path.normpath(raw)!=p or not re.fullmatch(r"[A-Za-z0-9_+./-]+",raw):
                        raise ValueError("unsupported alias "+raw)
                    cond="if" if i==0 else "elif"
                    when=" && defined(TRACE_HEADER_MULTI_READ)" if v["trace"] else ""
                    f.write(f"#{cond} defined(__KERNEL_LENS_PATH_{j}){when}\n".encode())
                    f.write(b'#define __KERNEL_LENS_FILE "'+os.fsencode(old)+b'/'+os.fsencode(raw)+b'"\n')
                f.write(b'#else\n#define __KERNEL_LENS_FILE "'+os.fsencode(Path(old)/p)+b'"\n')
                f.write(b'#endif\n#line 1 __KERNEL_LENS_FILE\n')
            else:
                f.write(b'#line 1 "'+os.fsencode(Path(old)/p)+b'"\n')
            f.write((source/p).read_bytes())


def effective_inline(policy,report,changed):
    """Separate the training shortlist from the actual, unmasked compile list."""
    masked=set(report["masked"])
    wanted=sorted(set(policy["units"])-masked)
    units=report["units"]
    if (report["plan"]!=tag(policy) or sorted(masked)!=report["masked"] or
            [r["object"] for r in units]!=wanted or
            report["accepted"]!=sum(r["status"]=="applied" for r in units)):
        raise ValueError("different inlining target set")
    for path,item in policy["units"].items():
        if (item["source"] in changed)!=(path in masked):
            raise ValueError("inlining mask disagrees with the measured source changes")
    for row in units:
        if (row["status"] not in ("applied","standard","fallback") or
                row["options"]!=([] if row["status"]=="fallback" else policy["policy"]["flags"])):
            raise ValueError("different inlining options")
    return dict(policy,units={k:policy["units"][k] for k in wanted})


def inline_evidence(work,key,root=ROOT):
    """Check the whole accepted set, including any undeclared extra flags."""
    folder=work/"inline"
    file=root/"results"/key/"inline.json"
    records=read(file)["units"] if file.is_file() else []
    want={r["object"]:r for r in records if r["status"]!="fallback"}
    actual={p.relative_to(folder).as_posix()[:-5]:read(p) for p in folder.rglob("*.o.json")}
    if actual!=want:
        diff=sorted(k for k in set(want)|set(actual) if want.get(k)!=actual.get(k))
        raise ValueError("different inlining evidence for "+repr(diff[:6]))
    return len(actual)


def settings(key,work,source,obj,local=None,root=ROOT,kit=None):
    env=dict(os.environ)
    for k in list(env):
        if k.startswith("LENS_") or k in ("CROSS_COMPILE","KBUILD_OUTPUT","KCONFIG_CONFIG",
                "KBUILD_BUILD_SALT","KCPPFLAGS","KCFLAGS","KAFLAGS","KBUILD_EXTRA_SYMBOLS","LLVM",
                "ARCH","MAKEFLAGS","KBUILD_EXTMOD","KBUILD_MIXED_TREE","LOCALVERSION"):
            del env[k]
    env.update(KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC",KBUILD_BUILD_USER="lab",
               KBUILD_BUILD_HOST="offline",KBUILD_BUILD_VERSION="1",LC_ALL="C")
    if local:
        usr=local.resolve()/"usr"
        lib=str(usr/"lib/x86_64-linux-gnu")
        env.update(PATH=str(usr/"bin")+":"+env["PATH"],LIBRARY_PATH=lib,LD_LIBRARY_PATH=lib,
                   C_INCLUDE_PATH=str(usr/"include"),M4=str(usr/"bin/m4"),
                   BISON_PKGDATADIR=str(usr/"share/bison"))
    original=debug_paths(root/"logs"/(key+"-build.log"))
    flags=" ".join("-fdebug-prefix-map="+str(p)+"="+b for p,b in zip([source,obj],original))
    cflags=("-g1 " if key in ("broadbase","broadstack","zpages") else "")+flags
    cmd=["make","-C",str(source),"O="+str(obj),"ARCH=x86_64","KCFLAGS="+cflags,"KAFLAGS="+flags]
    if key in COMPILER:
        if kit is None:
            from deps import verify
            _,graph=verify(root,key)
            names=graph["paths"]
        else:
            names=kit["paths"]
        if Path(original[0])!=Path((root/"notes/source-root.txt").read_text().strip()):
            raise ValueError("GCC coverage and performance source paths differ")
        env.update(LENS_OBJECTS=str(obj),LENS_REPORT=str(work/"reports"),
                   LENS_INPUT=str(work/"profiles.json"))
        stable=(root/"results"/key/"linepaths.json").exists()
        if stable:
            import linepaths
            expected=linepaths.check(root,key)
            actual=linepaths.enable(obj,source,original[0],env,root)
            if actual!=expected:
                raise ValueError("different GCC source adapter or toolchain")
            cmd[5]="KCFLAGS="+linepaths.FLAG+" "+flags+" -fmacro-prefix-map="+original[0]+"/="
        else:
            annotated=work/"canonical"
            annotated_tree(source,annotated,original[0],names,read(work/"locations.json"))
            env.update(LENS_GCC=str(root/"tools/replay-cc"),
                       LENS_CURRENT_SOURCE=str(source),LENS_ANNOTATED=str(annotated),
                       LENS_RECORDED_NAMES=str(work/"locations.json"),
                       LENS_RECORDED_SOURCE=original[0])
        cmd+=["CC="+str(root/"tools/feedback-cc")]
        spec=read(root/"config/actions.json")[key]
        if key=="locality" or "locality" in spec.get("members",[]):
            if kit is None:
                from policy import selection
                if selection(root)!=read(root/RECIPE):
                    raise ValueError("inlining target selection changed")
            elif tag(read(root/RECIPE))!=kit["policy"]:
                raise ValueError("different selection in build kit")
            # Refreshed units have valid branch counts but remain outside
            # the intervention. Enabling updates must not change two factors.
            report=read(root/"results"/key/"inline.json")
            active=effective_inline(read(root/RECIPE),report,spec["files"])
            save(work/"active-inline.json",active)
            env.update(LENS_LOCALITY=str(work/"active-inline.json"),LENS_LOCAL_LOG=str(work/"inline"))
            env["LENS_GCC" if stable else "LENS_BACKEND"]=str(root/"tools/locality-cc")
    else:
        # GCC 14 also duplicates the main filename in DWARF when using -g1.
        # Keep the original logical path on every ordinary x86 build.
        env.update(LENS_PRIMARY_ONLY="1",LENS_CURRENT_SOURCE=str(source),
                   LENS_RECORDED_SOURCE=original[0],LENS_ANNOTATED=str(work/"main-inputs"))
        cmd+=["CC="+str(root/"tools/replay-cc")]
    return cmd,env


def compiler_evidence(work,key,root=ROOT):
    if key not in COMPILER:
        return None
    expected=load_gz(root/"results"/key/"gcc.json.gz")
    compiled=[read(p) for p in sorted((work/"reports").rglob("*.o.json"))]
    excluded=set(read(work/"profiles.json")["excluded"])
    def normalize(row):
        return tuple(row[k] for k in ("object","status","arcs","functions","input"))
    want=sorted(normalize(r) for r in expected if str(Path(r["object"]).with_suffix(".gcda")) not in excluded)
    obs=sorted(normalize(r) for r in compiled)
    if obs!=want:
        bad=sorted(set(obs)^set(want))
        raise ValueError("compiler feedback differed: "+repr(bad[:3]))
    inline=root/"results"/key/"inline.json"
    if inline.is_file():
        must=read(inline)
        for unit in must["units"]:
            if unit["status"]=="applied" and read(work/"inline"/(unit["object"]+".json"))!=unit:
                raise ValueError("compiler settings differed on "+unit["object"])
    return dict(reports=len(obs),accepted=sum(r[1]=="applied" for r in obs),excluded=len(excluded),digest=tag(obs))


def compare(meta,info,modules):
    fields=("elf","image","build_id","text","text_bytes","image_bytes")
    different=[k for k in fields if meta[k]!=info[k]]
    expected={n:d["sha256"] for n,d in meta["modules"].items()}
    bad=sorted(k for k in set(modules)|set(expected) if modules.get(k)!=expected.get(k))
    return dict(exact=not bad and not different,different=different,module_differences=bad,
                image=info["image"],elf=info["elf"],text=info["text"],modules=modules)


def verified_kit(root,key,archive):
    obj=read(root/"recipe.json")
    if obj.get("schema")!=1 or obj.get("build")!=key:
        raise ValueError("select this kit's named build")
    if digest(archive) not in (ARCHIVE_SHA,obj["gzip"]):
        raise ValueError("unexpected upstream archive")
    for file,h in obj["inputs"].items():
        if (Path(file).is_absolute() or ".." in Path(file).parts or (root/file).is_symlink() or
                digest(root/file)!=h):
            raise ValueError("changed kit input "+file)
    if obj["meta"]["release_sha"]!=ARCHIVE_SHA:
        raise ValueError("different source release")
    return obj


def require_x86(meta):
    # Older x86-64 records omit these two fields. Cross builds record both.
    if meta.get("arch","x86_64")!="x86_64" or meta.get("boot_file","bzImage")!="bzImage":
        raise ValueError("the standalone replay builds x86-64 bzImage only, use run-lab.sh for Arm64 or RISC-V")


def build(key,work,archive,jobs,host=None,root=ROOT,standalone=False):
    work=work.resolve()
    archive=archive.resolve()
    if jobs<1 or any(re.search(r"[\s=]",str(p)) for p in (work,root)):
        raise ValueError("positive job count and paths without spaces or equals signs required")
    kit=verified_kit(root,key,archive) if standalone else None
    if kit is None:
        from learn import ledger, identity
        from library import accepted
        entry=next((e for e in ledger(root) if e["build"]==key),None)
        if not entry or key.startswith("arm") or key in ("coverage","refreshcov","broadpilot","broadcov","broadopt","joint"):
            raise ValueError("select a registered x86-64 performance or reference build")
        meta=identity(root,key)
        if meta["image"]!=entry["update"]["image"] or meta["index_hash"]!=entry["update"]["index"]:
            raise ValueError("different registered binary")
        accepted(archive,root)
        recorded=entry["hash"]
    else:
        meta=kit["meta"]
        recorded=kit["ledger"]
    require_x86(meta)
    work.mkdir(parents=True,exist_ok=False)
    source=work/RELEASE
    print("Unpacking the verified upstream archive",flush=True)
    subprocess.run(["tar","--no-same-owner","-xf",str(archive),"-C",str(work)],check=True)
    obj=layout(key,meta,source,work,root)
    if key in COMPILER:
        if kit is None:
            collect_profiles(work,obj,key,meta,root)
        else:
            for f in ("profiles.json","locations.json"):
                shutil.copyfile(root/f,work/f)
            for p,row in read(work/"profiles.json")["files"].items():
                if (Path(p).is_absolute() or ".." in Path(p).parts or not p.endswith(".gcda") or
                        digest(root/"inputs"/p)!=row["feedback"]):
                    raise ValueError("different training input")
                (obj/p).parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(root/"inputs"/p,obj/p)
    cmd,env=settings(key,work,source,obj,host,root,kit)
    print("Building",key,"in",work,"with",jobs,"jobs. See build.log.",flush=True)
    with (work/"build.log").open("wb") as log:
        subprocess.run(cmd+["-j"+str(jobs),"bzImage","modules"],env=env,
                       stdout=log,stderr=subprocess.STDOUT,check=True)
    if digest(obj/".config")!=meta["config"]:
        raise ValueError("configuration changed during compilation")
    info=attest(source,obj/"arch/x86/boot/bzImage",obj/"vmlinux")
    modules={p.relative_to(obj).as_posix():digest(p) for p in obj.rglob("*.ko")}
    result=compare(meta,info,modules)
    result.update(build=key,ledger=recorded,config=meta["config"],release=meta["release_sha"],
                  compiler=compiler_evidence(work,key,root),script=digest(Path(__file__)))
    inline_evidence(work,key,root)
    save(work/"comparison.json",result)
    print("Read-back",result["image"],len(modules),"modules",flush=True)
    if not result["exact"]:
        raise ValueError("build differs from the published bytes. See comparison.json")
    print("Identical boot image, debug ELF, executable section, build ID and modules.",flush=True)
    return result


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("build")
    ap.add_argument("work",type=Path)
    ap.add_argument("--archive",type=Path,default=ROOT/NAME)
    ap.add_argument("--host",type=Path,help="prefix containing usr/bin/bison etc. from packages.py")
    ap.add_argument("-j","--jobs",type=int,default=4)
    ap.add_argument("--kit",action="store_true",help="use a verified standalone recipe directory")
    args=ap.parse_args()
    build(args.build,args.work,args.archive,args.jobs,args.host,standalone=args.kit)
