#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare wider x86-64 device, storage and networking coverage for the guest."""
import argparse
from pathlib import Path
import re
import subprocess
from deps import settings
from provenance import ROOT

AREAS=("drivers","block","sound","net","fs","virt")
# Keep ordinary workloads and the same unit-test suite. Do not turn on optional
# fault injection, debug diagnostics, test drivers or boot-time self tests.
SKIP=re.compile(r"(^|_)(DEBUG|KUNIT|UNITTEST|SELFTEST|TESTS?|INJECT|INJECTION|DIAGNOSE|FAULT|VERBOSE|SAMPLES?)(_|$)")


def requested(source,base,maximal):
    names=set()
    for a in AREAS:
        for path in sorted((source/a).rglob("Kconfig*")):
            if path.is_file():
                body=path.read_text(errors="replace")
                names.update(re.findall(r"^\s*(?:menu)?config\s+([A-Za-z0-9_]+)\s*$",body,re.M))
    result=dict(base)
    for name in sorted(names):
        key="CONFIG_"+name
        # Keep the test guest's transport, name resolution and filesystem defaults.
        if (name.startswith("DEFAULT_") or name in {"NFS_USE_LEGACY_DNS","EXT2_FS"}
                or name.endswith("IOMMU_DEBUGFS")):
            continue
        if result.get(key,"n")!="n" or SKIP.search(name):
            continue
        if maximal.get(key) in ("y","m"):
            result[key]=maximal[key]
    result.update(CONFIG_DEBUG_INFO_COMPRESSED_NONE="n",CONFIG_DEBUG_INFO_COMPRESSED_ZSTD="y")
    return result


def render(inputs):
    return "".join("# "+k+" is not set\n" if v=="n" else k+"="+v+"\n" for k,v in sorted(inputs.items()))


def build(source,out,base,raw=None):
    source=source.resolve()
    out=out.resolve()
    cmd=["make","-C",str(source),"O="+str(out),"ARCH=x86_64"]
    if raw is None:
        out.mkdir(exist_ok=False,parents=True)
        subprocess.run(cmd+["allmodconfig"],check=True)
        raw=out/".config"
    else:
        out.mkdir(exist_ok=True,parents=True)
    baseline=settings(base)
    maximal=settings(raw)
    result=requested(source,baseline,maximal)
    (out/"maximal.config").write_bytes(raw.read_bytes())
    (out/"requested.config").write_text(render(result))
    (out/".config").write_text(render(result))
    subprocess.run(cmd+["olddefconfig"],check=True)
    actual=settings(out/".config")
    for word,data in [("original",baseline),("allmodconfig",maximal),("requested",result),("resolved",actual)]:
        print(word,sum(i=="y" for i in data.values()),"built-in selections,",
              sum(i=="m" for i in data.values()),"module selections",flush=True)
    preserved=lambda s:{k for k,v in s.items() if v=="y" and "KUNIT" in k}
    if any(k.endswith("IOMMU_DEBUGFS") and value=="y" for k,value in actual.items()):
        raise ValueError("omit optional IOMMU diagnostic interfaces")
    if actual.get("CONFIG_OF_UNITTEST")=="y":
        raise ValueError("boot-time Device Tree self-test is not part of the workload kernel")
    if preserved(baseline)!=preserved(actual):
        raise ValueError("different KUnit settings "+repr(preserved(baseline)^preserved(actual)))
    for k in ("VIRTIO_BLK","VIRTIO_NET","VIRTIO_PCI","EXT4_FS","SERIAL_8250_CONSOLE",
              "DEBUG_INFO","FUNCTION_PROFILER","BLK_DEV_INITRD","MODULES"):
        if actual.get("CONFIG_"+k)!="y":
            raise ValueError("missing guest capability "+k)
    for key in ("CONFIG_DEFAULT_TCP_CONG","CONFIG_NFS_USE_KERNEL_DNS","CONFIG_EXT4_USE_FOR_EXT2"):
        if actual.get(key)!=baseline.get(key):
            raise ValueError("default changed "+key)
    for k in ("BLK_DEV_RAM","DUMMY"):
        if actual.get("CONFIG_"+k)!="m":
            raise ValueError("missing loadable demonstration module "+k)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source",type=Path)
    ap.add_argument("out",type=Path)
    ap.add_argument("--base",type=Path,default=ROOT/"config/linux.config")
    ap.add_argument("--raw",type=Path)
    build(**vars(ap.parse_args()))
