#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""RISC-V QEMU virt guest with OpenSBI, a private RAM disk and the same measured jobs."""
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from run import sha,validate,cases,compress_profile

FIRMWARE="lib/riscv64-linux-gnu/opensbi/generic/fw_dynamic.bin"


def workload_ids(selection):
    ids=[r["id"] for r in cases()]
    if selection=="all":
        return ids
    requested=selection.split(",")
    if len(requested)!=len(set(requested)) or set(requested)-set(ids) or "noop" not in requested:
        raise ValueError("an explicit RISC-V selection needs the control and unique valid jobs")
    return [k for k in ids if k in requested]


def boot(image,runtime,out,mode,selection="all",timeout=7200,cpus=1):
    if mode not in ("kunit","verify","profile","audit","measure"):
        raise ValueError("unknown guest mode")
    if cpus!=(2 if mode=="audit" else 1):
        raise ValueError("wrong vCPU count")
    ids=workload_ids(selection)
    emulator=shutil.which("qemu-system-riscv64")
    if not emulator:
        raise FileNotFoundError("RISC-V system emulator missing")
    prefix=Path(os.environ.get("RV_TOOLS",Path(emulator).parent.parent)).resolve()
    firmware=prefix/FIRMWARE
    image,runtime,out=[p.resolve() for p in (image,runtime,out)]
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(out)
    out.mkdir(exist_ok=True,parents=True)
    meta=dict(schema=1,arch="riscv64",cpu="rv64",mode=mode,cpus=cpus,image=sha(image),
              qemu=subprocess.check_output([emulator,"-version"],text=True).splitlines()[0],
              qemu_sha256=sha(emulator),firmware=sha(firmware))
    size="512M" if mode=="audit" else "1536M"
    cmd=[emulator,"-nodefaults","-no-user-config","-nic","none","-display","none",
         "-monitor","none","-serial","stdio","-no-reboot","-machine","virt,accel=tcg",
         "-cpu","rv64","-smp",str(cpus),"-m",size,"-bios",str(firmware),"-kernel",str(image),
         "-rtc","base=2026-12-24T00:00:00,clock=vm"]
    opts="console=ttyS0,115200 panic=1"
    log=out/"serial.txt"
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        extra=Path(tmp)/"extra.raw"
        if mode=="kunit":
            cmd+=["-append",opts+" kunit.enable=1 kunit_shutdown=reboot loglevel=7"]
        else:
            manifest=json.loads((runtime/"runtime.json").read_text())
            for f in ("guest.cpio","ext4.raw","counter.so"):
                if sha(runtime/f)!=manifest[f]:
                    raise ValueError("different runtime file "+f)
            meta["runtime"]=manifest
            cmd+=["-initrd",str(runtime/"guest.cpio"),"-drive",
                  "if=none,id=work,format=raw,snapshot=on,file="+str(runtime/"ext4.raw"),
                  "-device","virtio-blk-pci,drive=work,addr=2",
                  "-append",opts+" loglevel=5 kunit.enable=0 lens_mode="+mode+" lens_cases="+selection]
            if cpus==1:
                cmd+=["-icount","shift=1,align=off,sleep=off"]
            if mode=="measure":
                cmd+=["-plugin",str(runtime/"counter.so")+",log="+str(out/"counters.csv")]
            if mode in ("audit","profile"):
                with extra.open("xb") as f:
                    f.truncate((320 if mode=="audit" else 96)*1024**2)
                cmd+=["-drive","if=none,id=extra,format=raw,file="+str(extra),
                      "-device","virtio-blk-pci,drive=extra,addr=3"]
        start=time.monotonic()
        with log.open("xb") as f:
            subprocess.run(cmd,check=True,timeout=timeout,stdout=f,stderr=subprocess.STDOUT,
                           env=dict(os.environ,TMPDIR=str(tmp)))
        meta["host_elapsed_s"]=round(time.monotonic()-start,2)
        meta.update(validate(log.read_text(errors="replace"),ids,mode,out))
        if mode=="profile":
            compress_profile(extra,out,ids)
    meta["artifacts"]={f.name:sha(f) for f in out.iterdir() if f.is_file()}
    (out/"trial.json").write_text(json.dumps(meta,indent=2)+"\n")
    print(image.parent.name,mode,out.name,"checked",len(meta.get("cases",meta.get("suites",[]))),
          meta["host_elapsed_s"],"s",flush=True)
    return meta


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path)
    p.add_argument("runtime",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("mode")
    p.add_argument("--selection",default="all")
    p.add_argument("--timeout",type=int,default=7200)
    p.add_argument("--cpus",type=int,default=1)
    args=p.parse_args()
    boot(**vars(args))
