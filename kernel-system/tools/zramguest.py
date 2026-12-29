#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run an isolated compressed-RAM comparison. Parse only our own guest's records."""
import csv
from collections import defaultdict
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from modules import encode,sha
from surface import ROOT,read,save,digest,tag,load_gz
from zpages_check import CONTROL,KEY,MODULE
import zramdata as zd

LOAD=("mm/zsmalloc.ko","lib/lz4/lz4_compress.ko","lib/lz4/lz4hc_compress.ko",
      "lib/842/842_compress.ko","lib/842/842_decompress.ko","lib/zstd/zstd_compress.ko",MODULE)
PATHS={Path(p).stem:p for p in LOAD}
INIT="guest/zram-init"
IO="guest/zram-io.c"
TOOLS="results/zpages/environment.json"
PHASES=("write","read")
PANEL=[*zd.REAL,*zd.CHECKS]


def sources(symbols):
    # ftrace can display only the first 30 characters. Exclude every collision,
    # including collisions with the linked kernel and any dependency.
    book=defaultdict(list)
    for name,path,line,size,kind,driver in symbols:
        if not driver or driver in LOAD:
            book[name[:30]].append((driver,name,path,line))
    return {s:dict(module=rows[0][0],name=rows[0][1],path=rows[0][2],line=rows[0][3])
            for s,rows in sorted(book.items())
            if len(rows)==1 and rows[0][0] in LOAD and rows[0][2] and rows[0][3]}


def tools(work,busybox,counter,root=ROOT):
    work.mkdir(exist_ok=True,parents=True)
    transfer=work/"transfer"
    subprocess.run(["gcc","-Wall","-Wextra","-Werror","-O2","-static","-no-pie",
                    "-Wl,--section-start=.work_marker=0x26000000",root/IO,"-o",transfer],check=True)
    if b"0000000026000000 T boundary\n" not in subprocess.check_output(["nm",transfer]):
        raise ValueError("missing guest measurement marker")
    fw=Path(os.environ.get("QEMU_DATA","/usr/share/qemu"))
    qemu=shutil.which("qemu-system-x86_64")
    env=dict(transfer=digest(transfer),io=digest(root/IO),init=digest(root/INIT),
             counter=digest(counter),busybox=digest(busybox),qemu=digest(qemu),rom=digest(fw/"qboot.rom"))
    validate_tools(env,root)
    save(root/TOOLS,env)
    return dict(fw=fw,qemu=qemu,busybox=busybox,counter=counter,transfer=transfer)


def validate_tools(env,root):
    master=read(root/"logs/base/m01/trial.json")
    expected=dict(io=digest(root/IO),init=digest(root/INIT),
                  counter=read(root/"config/runtime.json")["counter.so"],
                  busybox=read(root/"config/manifest.json")["bin/busybox"][2],
                  qemu=master["qemu_sha256"],rom=master["firmware"])
    if ({k:v for k,v in env.items() if k!="transfer"}!=expected or
        not re.fullmatch("[0-9a-f]{64}",env["transfer"])):
        raise ValueError("different zram emulator, helper or guest")


def module_set(key,root=ROOT):
    folder=root/"builds"/key
    doc=read(folder/"build.json")
    units=load_gz(folder/"index.json.gz")
    if (doc["index_hash"]!=tag(units) or doc["image"]!=digest(folder/"bzImage") or
            doc["config"]!=digest(root/"config/broad.config")):
        raise ValueError("unregistered zram image")
    modules={}
    for name,p in PATHS.items():
        path=folder/"modules"/p
        if digest(path)!=doc["modules"][p]["sha256"]:
            raise ValueError("unknown module "+p)
        header=subprocess.check_output(["readelf","-p",".modinfo",path],text=True)
        if re.findall(r"\]\s+name=(\S+)$",header,re.M)!=[name]:
            raise ValueError("unexpected module identity "+name)
        deps,=re.findall(r"\]\s+depends=(.*)$",header,re.M)
        if deps and set(deps.split(","))-modules.keys():
            raise ValueError(name+" needs earlier dependencies "+deps)
        modules[name]=doc["modules"][p]["sha256"]
    return doc["image"],modules,sources(units["symbols"])


def ramfs(root,programs,key,names,images,jobs,trace):
    files={k:(0o40755,b"") for k in "bin dev sys proc tmp mods data volume".split()}
    lines="".join(f"{n} {zd.JOBS[n][0]} {len(images[n])}\n" for n in jobs)
    files.update({"dev/console":(0o20600,b""),"dev/null":(0o20666,b""),
                  "bin/busybox":(0o100755,programs["busybox"].read_bytes()),
                  "transfer":(0o100755,programs["transfer"].read_bytes()),
                  "init":(0o100755,(root/INIT).read_bytes()),
                  "mode":(0o100644,b"trace\n" if trace else b"count\n"),
                  "jobs":(0o100644,lines.encode()),
                  "order":(0o100644,("\n".join(PATHS)+"\n").encode()),
                  "reverse":(0o100644,("\n".join(reversed(PATHS))+"\n").encode())})
    if trace:
        files["functions"]=0o100644,("\n".join(names)+"\n").encode()
        files["profile"]=0o100644,b""
    for name,p in PATHS.items():
        files["mods/"+name+".ko"]=0o100644,(root/"builds"/key/"modules"/p).read_bytes()
    for n in jobs:
        files["data/"+n]=0o100644,images[n]
    return encode(files)


def validate_interval(ordinal,counts,elapsed,amount):
    number,kernel,user=counts
    # These are direct transfers in a single static process. In contrast to
    # the fork/exec panels, user cost scales with 64 KiB requests.
    requests=(amount+65535)//65536
    if (number!=ordinal or min(kernel,user)<1 or kernel<amount//4096*100 or
            not 3*requests<=user<=5000+requests*500 or
            2*(kernel+user)>elapsed*1.02+200000):
        raise ValueError("invalid zram measurement interval "+str((ordinal,counts,elapsed,amount)))
    return dict(kernel=kernel,user=user,total=kernel+user)


def parse(serial,jobs,metrics,names,rows=None):
    trace=rows is None
    bad=["Kernel panic","BUG:","WARNING:","Oops:","Call Trace:","Z_INCOMPLETE",
         "Z_IO_ERROR","soft lockup","unknown symbol","Unknown symbol"]
    if any(s in serial for s in bad):
        raise ValueError("zram guest error")
    if not trace and len(rows)!=len(jobs)*2:
        raise ValueError("incorrect zram marker count")
    lines=[s for s in serial.splitlines() if s.startswith("Z_")]
    def take(prefix,count=None):
        if not lines:
            raise ValueError("incomplete zram serial stream before "+prefix)
        row=lines.pop(0)
        parts=row.split()
        if not parts or parts[0]!=prefix or (count is not None and len(parts)!=count+1):
            raise ValueError("unexpected zram record "+repr(row)+" expected "+prefix)
        return parts[1:]
    def require(expected):
        first,*values=expected.split()
        if take(first)!=values:
            raise ValueError("zram guest expected "+expected)
    require("Z_START 6.12.123 "+("trace" if trace else "count"))
    for name in PATHS:
        require("Z_LOAD "+name)
    cases={}
    checks={}
    signals={}
    for job in jobs:
        info=metrics["images"][job]
        size=info["bytes"]
        require(f"Z_CASE {job} {info['codec']} {size}")
        for step in PHASES:
            label,n,t=take("Z_INTERVAL",3)
            if (label,n)!=(step,str(size)) or int(t)<=0:
                raise ValueError("missing zram transfer")
            i=len(cases)
            doc=dict(job=job,step=step,bytes=size,virtual_ns=int(t))
            if not trace:
                doc.update(validate_interval(i+1,rows[i],int(t),size))
            cases[job+"-"+step]=doc
        require("Z_READBACK "+str(size))
        counts={}
        while lines and lines[0].startswith("Z_CALL "):
            key,c=take("Z_CALL",2)
            if not trace or key not in names or key in counts or int(c)<=0:
                raise ValueError("inconsistent zram profile")
            counts[key]=int(c)
        if trace:
            if not any(names[k]["module"]==MODULE for k in counts):
                raise ValueError("missing zram traces "+job)
            signals[job]=counts
        stats=list(map(int,take("Z_STATS",9)))
        io=list(map(int,take("Z_IO",4)))
        if (min(stats)<0 or min(io)<0 or any(io[:3]) or stats[0]!=size or
                stats[5]!=info["same"] or stats[1]>size or
                (stats[1]==0)!=(info["same"]==info["pages"])):
            raise ValueError(f"inconsistent zram accounting {job} {stats} {io}")
        if job=="volume":
            require(f"Z_FILES {metrics['files']} {metrics['checksums']}")
        require("Z_END "+job)
        checks[job]=dict(bytes=size,compressed=stats[1],uniform=stats[5],
                         huge=stats[7],io_errors=io[:3],sha256=info["sha256"])
    for name in reversed(PATHS):
        require("Z_DROP "+name)
    require("Z_COMPLETE")
    if lines:
        raise ValueError("trailing markers")
    return dict(cases=cases,checks=checks,calls=signals)


class Guest:
    def __init__(self,root=ROOT,programs=None):
        self.root=root
        self.manifest=read(root/zd.MANIFEST)
        self.inputs=zd.load(root)
        self.programs=programs
        self.env=read(root/TOOLS)
        validate_tools(self.env,root)
        self.builds={k:module_set(k,root) for k in [CONTROL,KEY]}
        a,b=[self.builds[k] for k in [CONTROL,KEY]]
        if a[0]!=b[0] or [name for name in PATHS if a[1][name]!=b[1][name]]!=["zram"]:
            raise ValueError("only the zram module should differ")

    def visit(self,key,label,jobs,trace=False):
        root=self.root
        image,modules,names=self.builds[key]
        path=root/"logs"/KEY/label
        log=path/"serial.txt"
        counters=path/"counters.csv"
        output=path/"trial.json"
        runtime=self.programs
        metadata=dict(schema=1,build=key,image=image,modules=modules,environment=tag(self.env),
                      cpus=1,jobs=list(jobs),mode="zram-trace" if trace else "zram",
                      panel=tag(self.manifest),suite="zram",functions=tag(names) if trace else None)
        if not output.exists():
            if runtime is None:
                raise FileNotFoundError(output)
            if path.exists() and any(path.iterdir()):
                raise FileExistsError("do not replace interrupted zram guest "+str(path))
            path.mkdir(exist_ok=True,parents=True)
            cpio=ramfs(root,runtime,key,names,self.inputs,jobs,trace)
            save(path/"inputs.json",dict(**metadata,cpio=sha(cpio)))
            with TemporaryDirectory() as tmp:
                boot=Path(tmp)/"boot.cpio"
                boot.write_bytes(cpio)
                fw=runtime["fw"]
                cmd=[runtime["qemu"],"-nodefaults","-no-user-config","-display","none","-monitor","none",
                     "-serial","stdio","-nic","none","-no-reboot","-machine","pc,accel=tcg",
                     "-cpu","max","-smp","1","-m","1024M","-L",fw,"-bios",fw/"qboot.rom",
                     "-rtc","base=2026-12-24T00:00:00,clock=vm","-kernel",root/"builds"/key/"bzImage",
                     "-initrd",boot,"-append","console=ttyS0,115200 panic=1 kunit.enable=0 loglevel=4",
                     "-icount","shift=1,align=off,sleep=off"]
                if not trace:
                    cmd+=["-plugin",str(runtime["counter"])+",log="+str(counters.resolve())]
                with log.open("xb") as f:
                    subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=5400,check=True)
        receipt=read(path/"inputs.json")
        if ({k:v for k,v in receipt.items() if k!="cpio"}!=metadata or
            not re.fullmatch("[0-9a-f]{64}",receipt["cpio"]) or counters.exists()==trace):
            raise ValueError("different compressed-RAM inputs")
        rows=None
        files={"serial.txt":digest(log),"inputs.json":tag(receipt)}
        if not trace:
            with counters.open() as f:
                rows=[list(map(int,r)) for r in csv.reader(f)]
            files["counters.csv"]=digest(counters)
        doc=dict(**metadata,trial=label,artifacts=files,
                 **parse(log.read_text(errors="replace"),jobs,self.manifest,names,rows))
        if runtime:
            save(output,doc)
        if read(output)!=doc:
            raise ValueError("different zram observations "+label)
        return doc
