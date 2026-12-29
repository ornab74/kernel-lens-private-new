#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify both real page classifiers and an independent whole-page expectation."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from policy import stage_patch
from surface import ROOT,read,digest,save
from modules import sha

SOURCE="drivers/block/zram/zram_drv.c"
MODULE="drivers/block/zram/zram.ko"
KEY="zpages"
CONTROL="broadbase"
CHECKS="results/zpages/page-checks.json"
PATCH="patches/zpages.patch"


def action():
    return dict(title="Grouped comparisons in zram",group="Loadable module",
                files=[SOURCE],module=MODULE,
                description="Check four consecutive words per iteration when deciding if a whole memory page has one repeated value. Preserve the fast last-word rejection and the scalar tail.",
                contract="Keep the boot image fixed. Only the zram module may change. Require byte-identical direct readback and matching page accounting on both sides.")


def configure(root=ROOT):
    f=root/"config/actions.json"
    a=read(f)
    if KEY in a and a[KEY]!=action():
        raise ValueError("different module study")
    if KEY not in a:
        a[KEY]=action()
        f.write_text(json.dumps(a,indent=2)+"\n")


def function(data,name):
    text=data.decode()
    code=re.search(r"^static bool page_same_filled\(.*?^\}",text,re.M|re.S)
    if not code:
        raise ValueError("missing page classifier")
    return code[0].replace("page_same_filled",name).replace("unsigned long","word")


def expected():
    return {f"{size}/{width}":5*(size//width+2)+1000 for size in (4096,8192,16384,32768,65536)
            for width in (4,8)}


def check(source,root=ROOT):
    configure(root)
    orig,changed=stage_patch(root,source,KEY)
    code=function(orig[SOURCE],"original")+"\n"+function(changed[SOURCE],"revised")+"\n"
    src=root/"tests/zram-pages.c"
    actual={}
    with TemporaryDirectory() as d:
        path=Path(d)
        (path/"zpages.h").write_text(code)
        for label in expected():
            size,width=map(int,label.split("/"))
            binary=path/"exercise"
            subprocess.run(["gcc","-std=gnu11","-Wall","-Wextra","-Werror","-O2",
                            "-I"+str(path),"-DPAGE_SIZE="+str(size),f"-DWORD=uint{width*8}_t",
                            src,"-o",binary],check=True)
            actual[label]=int(subprocess.check_output([binary]))
            print("page/word bytes",label,actual[label],flush=True)
    if actual!=expected():
        raise ValueError("missing page tests")
    doc=dict(original=sha(orig[SOURCE]),changed=sha(changed[SOURCE]),tests=digest(src),
             patch=digest(root/PATCH),combinations=actual,count=sum(actual.values()),
             compiler=subprocess.check_output(["gcc","--version"],text=True).splitlines()[0])
    save(root/CHECKS,doc)
    print("Verified",doc["count"],"classifier cases")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    args=p.parse_args()
    check(args.source.resolve())
