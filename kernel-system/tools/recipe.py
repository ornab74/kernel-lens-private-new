#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Make a compact offline recipe to build exactly one x86-64 kernel."""
import argparse
import os
from pathlib import Path
import shutil
import stat
from tempfile import TemporaryDirectory
import zipfile
import hashlib
from surface import ROOT, read, save, digest, tag, load_gz
from learn import ledger, identity
from deps import verify
from policy import selection, RECIPE
from reproduce import collect_profiles, verified_kit, COMPILER, effective_inline, require_x86
from library import NAME
from provenance import config_name

FILES=("COPYING","GPL-2.0","tools/provenance.py","tools/index.py","tools/build.py",
       "tools/packages.py","tools/reproduce.py","config/release.json.gz","config/debian-host.json")
WRAPPERS=("tools/feedback-cc","tools/locality-cc","tools/replay-cc")


def instructions(key,meta,training,headers=False):
    direct=", ".join("`"+f+"`" for f in meta["changed"]) or "none"
    return f"""# Rebuild {key} from Linux 6.12.123

This folder is a recipe for one measured x86-64 kernel. It includes the configuration, source edits, compiler settings and hashes used to check the output. The full experiment, unmodified source archive, raw observations, model history and validation data are in the complete Kernel Lens distribution.

The recorded boot image has SHA-256 `{meta["image"]}`.

Source paths changed in this revision include {direct}.

{training}

## Build locally

Use a Debian 13 x86-64 environment with GCC 14.2.0, binutils 2.44 and Python 3.12 or newer. The original compiler string was `{meta["compiler"].split(chr(34))[1]}`. Install the normal Linux build requirements including GNU make, tar, patch, awk, bison, flex, bc, xz, zstd, rsync, libelf-dev and libssl-dev. Check the outer ZIP digest against the separate digest list before use.

{"For this build, also install g++ 14, libgmp-dev and gcc-14-plugin-dev. The shell block below shows how to unpack the matching GCC and math library headers locally if you only have g++ 14 and libgmp-dev. Omit the first two commands if you already have the matching headers." if headers else ""}

From this directory, select the unmodified `linux-6.12.123.tar.xz` from kernel.org or the indexed `linux-6.12.123.tar.gz` included in the complete experiment. Supply a new working directory with at least 5 GiB free, using paths without spaces or equals signs. If file modes were lost when unzipping, restore the compiler wrappers first.

```sh
{"python3 tools/packages.py config/debian-gcc-headers.json ../gcc-headers" if headers else ""}
{"export KERNEL_LENS_GCC_HEADERS=$PWD/../gcc-headers/local" if headers else ""}
{"chmod u+x tools/feedback-cc tools/locality-cc tools/replay-cc" if key in COMPILER else "chmod u+x tools/replay-cc"}
python3 tools/reproduce.py {key} ../rebuild-{key} --kit --archive ../linux-6.12.123.tar.gz -j 4
```

All inputs are local. If using the unpacked auxiliary build tools from the full experiment, add `--host ../host/local`. To fetch only the pinned auxiliary packages to that folder, run `python3 tools/packages.py config/debian-host.json ../host` first. The package helper does not install software on the host. The base compiler, linker, make and other build essentials still come from your environment.

The output image is `../rebuild-{key}/objects/arch/x86/boot/bzImage`, and the unstripped kernel is `../rebuild-{key}/objects/vmlinux`. The build creates a comparison record, checks every module and returns a nonzero status on differences. Inspect `build.log` if compilation stops. Only an exact identity inherits the recorded test results. There is no installation or boot step.

## Scope

This is an experimental kernel for the recorded virtual machine configuration. An identical build reproduces a binary. Physical performance and production operation need separate evaluation. The recipe does not retrain the model or select new code changes. Read the complete report and methods before interpreting the numbers.
"""


def stage(root,key,dest):
    row=next((r for r in ledger(root) if r["build"]==key),None)
    if not row or key.startswith("arm") or key in ("coverage","refreshcov","broadpilot","broadcov","broadopt","joint"):
        raise ValueError("choose a measured x86-64 reference or performance image")
    meta=identity(root,key)
    require_x86(meta)
    if row["update"]["image"]!=meta["image"] or row["update"]["index"]!=meta["index_hash"]:
        raise ValueError("registry differs from the image")
    dest.mkdir()
    graph,table=verify(root,key)
    copies=list(FILES)
    copies+=["logs/"+key+"-build.log","config/"+config_name(key)]
    copies.extend(f.relative_to(root).as_posix() for f in (root/"LICENSES").rglob("*") if f.is_file())
    if meta["changed"]:
        copies.append(f"patches/{key}.patch")
    plan=None
    adapter=root/"results"/key/"linepaths.json"
    if adapter.is_file():
        import linepaths
        linepaths.check(root,key)
        copies.extend(["tools/linepaths.py",linepaths.CPP,linepaths.PACKAGES,adapter.relative_to(root).as_posix()])
    text="The recipe applies the recorded kernel configuration and source changes with the normal compiler."
    if key not in COMPILER:
        copies.append("tools/replay-cc")
        text+=" For each main C file the adapter gives a temporary copy its original logical name with a line directive. Include files, release bytes, debug records and linked output are never edited in place."
    if key in COMPILER:
        spec=read(root/"config/actions.json")[key]
        copies+=list(WRAPPERS)+["notes/source-root.txt",f"results/{key}/gcc.json.gz"]
        if key=="locality" or "locality" in spec.get("members",[]):
            policy=selection(root)
            if policy!=read(root/RECIPE):
                raise ValueError("different policy")
            effective_inline(policy,read(root/f"results/{key}/inline.json"),spec["files"])
            plan=tag(policy)
            copies+=[RECIPE,f"results/{key}/inline.json"]
        save(dest/"config/actions.json",{key:spec})
        profiles=collect_profiles(dest,dest/"inputs",key,meta,root)
        method=("The project builds a GCC 14 plugin from the included C++ source to keep source locations stable across working directories. The original build records the same plugin in its compiler flags. "
                if adapter.is_file() else "A temporary tree supplies original source locations with C line directives so source prefixes can move. ")
        text=(f"The recipe includes {len(profiles['files']):,} active GCC profiles derived from the 25 training jobs. "
              "Each profile is checked before use. GCC verifies function and control-flow compatibility. "
              +method+"The normal source tree and branch counts remain unchanged by this mapping. "
              "The archived compiler reports define the expected accepted and fallback objects. "
              "The rebuild checks the exact output bytes independently of those reports.")
        if plan is not None:
            inline=read(root/f"results/{key}/inline.json")
            text+=(f" Extra inlining applies to {inline['accepted']} units. "
                   f"The compiler selection excludes {len(inline['masked'])} edited units from "
                   "extra inlining, even when they have refreshed branch profiles. "
                   "The recipe checks every inlining decision, including any unexpected additions.")
    for p in copies:
        target=dest/p
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(root/p,target)
        if p in WRAPPERS:
            target.chmod(0o755)
    (dest/"README.md").write_text(instructions(key,meta,text,adapter.is_file()))
    files={f.relative_to(dest).as_posix():digest(f) for f in sorted(dest.rglob("*")) if f.is_file()}
    doc=dict(schema=1,build=key,ledger=row["hash"],meta=meta,policy=plan,graph=graph,
             paths=sorted(table["paths"]),gzip=load_gz(root/"config/library.json.gz")["meta"]["gzip"],inputs=files)
    save(dest/"recipe.json",doc)
    if verified_kit(dest,key,root/NAME)!=doc:
        raise ValueError("staged build kit cannot be verified")
    return doc


def export(key,output,root=ROOT):
    if output.exists() or root.resolve() in output.resolve().parents:
        raise ValueError("new output outside the published tree required")
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        d=Path(tmp)/("linux-6.12.123-"+key)
        doc=stage(root,key,d)
        files={**doc["inputs"],"recipe.json":digest(d/"recipe.json")}
        z=d.with_suffix(".partial")
        with zipfile.ZipFile(z,"x") as archive:
            for f in sorted(files):
                e=zipfile.ZipInfo(d.name+"/"+f,(2026,12,24,0,0,0))
                e.external_attr=(stat.S_IFREG|(0o755 if f in WRAPPERS else 0o644))<<16
                e.create_system=3
                e.compress_type=zipfile.ZIP_DEFLATED
                archive.writestr(e,(d/f).read_bytes())
        with zipfile.ZipFile(z) as archive:
            if len(archive.namelist())!=len(files):
                raise ValueError("wrong recipe file count")
            for f,h in files.items():
                if hashlib.sha256(archive.read(d.name+"/"+f)).hexdigest()!=h:
                    raise ValueError("different data in recipe")
        os.link(z,output)
    print(key,len(files),"files read back",digest(output),output.stat().st_size,"bytes",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("build")
    p.add_argument("output",type=Path)
    args=p.parse_args()
    export(args.build,args.output)
