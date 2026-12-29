#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build the project-local GCC 14 source path adapter for a kernel build."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from provenance import digest,ROOT

BUILDS=("tuned","adapted","plainopt")
FLAG="-fplugin=./linepaths.so"
PACKAGES="config/debian-gcc-headers.json"
CPP="tools/linepaths.cc"


def enable(obj,physical,recorded,env,root=ROOT):
    """The plugin never changes paths while collecting the original results."""
    physical=Path(physical).resolve()
    recorded=Path(recorded)
    if (not recorded.is_absolute() or ".." in recorded.parts or
            not (physical/"Makefile").is_file()):
        raise ValueError("invalid physical or recorded Linux prefix")
    query=lambda *args:subprocess.check_output(args,env=env,text=True).strip()
    version=query("gcc","-dumpfullversion")
    if not version.startswith("14.") or query("g++","-dumpfullversion")!=version:
        raise ValueError("use matching GCC and G++ 14 compilers")
    flags=["-shared","-O2","-fno-rtti","-fPIC","-std=gnu++17"]
    plugin=Path(query("gcc","-print-file-name=plugin"))/"include"
    inc=Path("/usr/include")
    if env.get("KERNEL_LENS_GCC_HEADERS"):
        usr=Path(env["KERNEL_LENS_GCC_HEADERS"]).resolve()/"usr"
        if not plugin.is_relative_to("/usr"):
            raise ValueError("check Debian GCC plugin directory")
        plugin=usr/plugin.relative_to("/usr")
        inc=usr/"include"
    if not (plugin/"gcc-plugin.h").is_file():
        raise ValueError("install gcc-14-plugin-dev or set KERNEL_LENS_GCC_HEADERS to the local prefix")
    dst=obj/"linepaths.so"
    with tempfile.TemporaryDirectory(dir=obj) as t:
        target=Path(t)/"linepaths.so"
        subprocess.run(["g++",*flags,"-I"+str(plugin),"-I"+str(inc),root/CPP,"-o",target],
                       env=env,check=True)
        binary=digest(target)
        if dst.exists() and digest(dst)!=binary:
            raise ValueError("different path adapter already present")
        if not dst.exists():
            target.replace(dst)
    env.update(LENS_CURRENT_SOURCE=str(physical),LENS_RECORDED_SOURCE=str(recorded))
    return dict(source=digest(root/CPP),headers=digest(root/PACKAGES),flag=FLAG,
                gcc=query("gcc","--version").splitlines()[0],shared_object=binary,flags=flags)


def original(obj,source,env,key,root=ROOT):
    from surface import save
    if key not in BUILDS:
        return []
    data=enable(obj,source,source.resolve(),env,root)
    save(root/"results"/key/"linepaths.json",data)
    return ["KCFLAGS="+FLAG]


def check(root,key):
    path=root/"results"/key/"linepaths.json"
    recorded=json.loads(path.read_text())
    if (recorded["flag"]!=FLAG or recorded["source"]!=digest(root/CPP) or
        recorded["headers"]!=digest(root/PACKAGES)):
        raise ValueError("different source path adapter")
    return recorded
