#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""RISC-V configuration, module closure, shared input fixtures and virtual board evidence."""
import argparse
from pathlib import Path
from arm_inputs import module_proof,components,files
from surface import ROOT,read,load_gz,tag,digest
from deps import settings
KEYS=("rvbase","rvstack")
CFG=["riscv64.config","riscv64_defconfig.config","debian-riscv64.json","debian-rv-compiler.json",
     "rv-runtime.json","rv-audit-runtime.json","rv-manifest.json","arm-manifest.json","manifest.json"]
TOOLS=["configure-riscv.sh","rv_inputs.py","rv_boot.py","guest_boot.py","counter.c","guest.py","armuser.py",
       "arm_inputs.py","components_map.py","linked_inputs.py","run.py"]


def fixture(root):
    configs=root/"config"
    inputs={}
    for path in ("manifest.json","arm-manifest.json","rv-manifest.json"):
        doc=read(configs/path)
        inputs[path]={k:v for k,v in doc.items() if k.startswith("fixture/") or
                      k.startswith("bench/") and k!="bench/run"}
    first=inputs["manifest.json"]
    if len(set(map(tag,inputs.values())))!=1 or not {"fixture/payload","bench/ids"}<=set(first):
        raise ValueError("inconsistent cross-architecture workloads")
    if digest(configs/"rv-manifest.json")!=read(configs/"rv-runtime.json")["manifest.json"]:
        raise ValueError("RISC-V guest is not tied to the recorded manifest")
    return dict(entries=len(first),sha256=tag(first))


def proof(root,key,meta,table,objects=None):
    current=root/"config/riscv64.config"
    if key not in KEYS or meta["arch"]!="riscv64" or meta["config"]!=digest(current):
        raise ValueError("wrong RISC-V build")
    config=settings(current)
    required=("64BIT","RISCV","RISCV_SBI","SMP","VIRTIO_PCI","EXT4_FS","FUNCTION_PROFILER","KUNIT")
    if any(config.get("CONFIG_"+k)!="y" for k in required):
        raise ValueError("missing RISC-V option")
    return module_proof(root,key,meta,table,objects)


def inspect(root,key,objects=None):
    p=root/"builds"/key
    if objects:
        components.capture(key,objects,root=root)
    return proof(root,key,read(p/"build.json"),load_gz(p/"index.json.gz"),objects)[0]


def receipt(root,key):
    doc=inspect(root,key)
    paths=[*["tools/"+x for x in TOOLS],*["config/"+x for x in CFG],
           str(components.path(root,key).relative_to(root)),(files.RECORDS/(key+".json")).as_posix()]
    paths.extend(sorted({p for block in doc["generated"].values() for p in block.values()}))
    identifiers=set()
    for run in (root/"logs"/key/"kunit",root/"logs"/key/"profile",root/"logs/validation"/key,
                root/"logs/rvbase/m01"):
        meta=read(run/"trial.json")
        if meta["arch"]!="riscv64" or meta["cpu"]!="rv64" or len(meta["firmware"])!=64:
            raise ValueError("wrong virtual board")
        identifiers.add((meta["firmware"],meta["qemu_sha256"]))
    if len(identifiers)!=1:
        raise ValueError("different virtual board firmware or emulator")
    firmware,executable=next(iter(identifiers))
    return dict(components=tag(doc),fixture=fixture(root),firmware=firmware,emulator=executable),paths


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("key",choices=KEYS)
    p.add_argument("objects",type=Path,nargs="?")
    a=p.parse_args()
    d=inspect(ROOT,a.key,a.objects)
    print(d["key"],d["count"],"modules",d["parts"],"constituents",len(d["generated"]),"generated")
