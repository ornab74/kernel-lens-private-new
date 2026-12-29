#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Apply each review patch from scratch and compare with the measured source bytes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from provenance import RELEASE,load_gz
from verify import stream

TARGETS={"reporting":"stack","zram":"zpages","joint":"joint"}
PATHS=("net/ipv4/proc.c","fs/seq_file.c","fs/proc/task_mmu.c","drivers/block/zram/zram_drv.c")


def patch_bytes(label):
    raw=(ROOT/"review"/(RELEASE+"-"+label+".patch")).read_bytes()
    public=raw[raw.index(b"--- a/"):]
    built=(ROOT/"patches"/(TARGETS[label]+".patch")).read_bytes()
    if public!=built[built.index(b"--- a/"):]:
        raise ValueError("review patch differs from build "+label)
    names=PATHS if label=="joint" else (PATHS[:-1] if label=="reporting" else PATHS[-1:])
    for marker in (b"--- a/",b"+++ b/"):
        if re.findall(b"^"+re.escape(marker)+b"([^\r\n]+)",public,re.M)!=[n.encode() for n in names]:
            raise ValueError("wrong paths in "+label)
    return raw


def apply(data,labels):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)
        for name,buf in data.items():
            file=path/name
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_bytes(buf)
        for label in labels:
            cmd=["patch","--batch","--fuzz=0","--forward","-p1"]
            r=subprocess.run(cmd,input=patch_bytes(label),cwd=path,capture_output=True,check=True)
            if b"offset" in r.stdout or r.stderr:
                raise ValueError("patch diagnostics "+label)
        if sorted(p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file())!=sorted(PATHS):
            raise ValueError("unexpected output files")
        return {n:(path/n).read_bytes() for n in PATHS}


def check(data):
    index=load_gz(ROOT/"config/release.json.gz")["files"]
    if set(data)!=set(PATHS) or any(hashlib.sha256(v).hexdigest()!=index[k][1] for k,v in data.items()):
        raise ValueError("wrong original inputs")
    for label,key in TARGETS.items():
        files=apply(data,[label])
        changed=sorted(k for k in files if files[k]!=data[k])
        if label=="joint":
            if files!=apply(data,["reporting","zram"]) or files!=apply(data,["zram","reporting"]):
                raise ValueError("patch order changes bytes")
        folder=ROOT/"builds"/key
        meta=json.loads((folder/"build.json").read_text())
        if sorted(meta["changed"])!=changed:
            raise ValueError("wrong changed paths for "+label)
        for name in changed:
            if (files[name]!=(folder/"source"/name).read_bytes() or
                    hashlib.sha256(files[name]).hexdigest()!=meta["delta"][name]):
                raise ValueError("different source bytes for "+name)
        print(label,len(changed),"source files match",key)
    print("Both orders of the individual patches reproduce the combined source.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,help="pristine tree, otherwise read the bundled archive")
    a=p.parse_args()
    check({n:(a.source/n).read_bytes() for n in PATHS} if a.source else stream(ROOT/(RELEASE+".tar.gz"),set(PATHS)))
