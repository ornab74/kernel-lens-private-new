#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Request additional ordinary Arm64 devices not already enabled in either study."""
import argparse
from pathlib import Path
import re
import subprocess
from provenance import ROOT,digest
from surface import tag,save
from deps import settings
from widen import render,SKIP

FIRST="arm64.config"
SECOND="broad.config"
CONFIG="armplus.config"


def request(src,initial,wide,choices):
    names=set()
    for name in ("drivers","sound"):
        for p in sorted((src/name).rglob("Kconfig*")):
            if p.is_file():
                names.update(re.findall(r"^\s*(?:menu)?config\s+([A-Za-z0-9_]+)\s*$",p.read_text(errors="replace"),re.M))
    out=dict(initial)
    for name in sorted(names):
        k="CONFIG_"+name
        if (choices.get(k)!="m" or SKIP.search(name) or name.endswith("IOMMU_DEBUGFS")
                or initial.get(k,"n")!="n" or wide.get(k,"n")!="n"):
            continue
        out[k]="m"
    out.update(CONFIG_DEBUG_INFO_COMPRESSED_NONE="n",CONFIG_DEBUG_INFO_COMPRESSED_ZSTD="y")
    return out


def check(initial,wide,requested,final):
    def enabled(cfg,key):
        return cfg.get(key) in ("m","y")
    for key in ("CONFIG_FUNCTION_PROFILER","CONFIG_KUNIT","CONFIG_VIRTIO_BLK","CONFIG_EXT4_FS",
                "CONFIG_DEBUG_INFO_DWARF4","CONFIG_DEBUG_INFO_COMPRESSED_ZSTD"):
        if final.get(key)!="y":
            raise ValueError("lost kernel feature "+key)
    if any(enabled(final,k) for k in ("CONFIG_COMPILE_TEST","CONFIG_OF_UNITTEST","CONFIG_KUNIT_ALL_TESTS")):
        raise ValueError("unwanted test configuration")
    def kunit(cfg):
        return sorted(k for k in cfg if "KUNIT" in k and enabled(cfg,k))
    if kunit(initial)!=kunit(final):
        raise ValueError("unit suite changed")
    extras=sorted(k for k in final if final[k]=="m" and not enabled(initial,k))
    missing=sorted(k for k in initial if initial[k] in ("m","y") and not enabled(final,k))
    return dict(original=sum(v=="m" for v in initial.values()),modules=sum(v=="m" for v in final.values()),
                builtin=sum(v=="y" for v in final.values()),extras=extras,removed=missing,
                built_in_additions=sorted(k for k in final if final[k]=="y" and not enabled(initial,k)),
                outside_wide=[k for k in extras if not enabled(wide,k)],
                requested=sorted(k for k in requested if requested[k]=="m" and not enabled(initial,k)))


def configure(src,workspace,choices=None):
    src=src.resolve()
    workspace=workspace.resolve()
    workspace.mkdir(exist_ok=False,parents=True)
    cmd=["make","-C",src,"O="+str(workspace),"ARCH=arm64","CROSS_COMPILE=aarch64-linux-gnu-"]
    target=workspace/".config"
    if choices is None:
        subprocess.run([*cmd,"allmodconfig"],check=True)
        choices=target
    initial=settings(ROOT/"config"/FIRST)
    wide=settings(ROOT/"config"/SECOND)
    raw=settings(choices)
    maximum=digest(choices)
    r=request(src,initial,wide,raw)
    target.write_text(render(r))
    subprocess.run([*cmd,"olddefconfig"],check=True)
    info=check(initial,wide,r,settings(target))
    info.update(choices=maximum,initial=tag(initial),wide=tag(wide),resolved=digest(target),
                tool=digest(Path(__file__)))
    save(workspace/"armplus.json",info)
    print("Resolved",info["modules"],"module options,",len(info["outside_wide"]),"new on both platforms,",
          len(info["built_in_additions"]),"additional built-in options and",len(info["removed"]),"removed")
    return info


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--choices",type=Path,help="precomputed allmodconfig for the exact cross compiler")
    args=p.parse_args()
    configure(args.source,args.output,args.choices)
