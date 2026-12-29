#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run a checked workload on loadable drivers and filesystems inside a fresh x86-64 guest."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from surface import ROOT,tag,digest,read,save,load_gz

DRIVERS={"brd":"drivers/block/brd.ko","dummy":"drivers/net/dummy.ko","minix":"fs/minix/minix.ko",
         "cramfs":"fs/cramfs/cramfs.ko","bfs":"fs/bfs/bfs.ko","mtd":"drivers/mtd/mtd.ko"}
# CramFS also links to MTD. The fixture uses its block-device path.
WORKLOAD=set(DRIVERS)-{"mtd"}
FILESYSTEMS=("minix","cramfs","bfs")
NAMES={p:k for k,p in DRIVERS.items()}
TEMPLATE="notes/devices"
INIT="guest/module-init"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inputs(root):
    release=load_gz(root/"config/release.json.gz")["files"]
    selected=[]
    for subsystem in ("block","drivers/block","drivers/net","fs","lib","mm","net","kernel"):
        eligible=[p for p in sorted(release) if p.startswith(subsystem+"/") and p.endswith(".c")
                  and isinstance(release[p][0],int) and 2048<=release[p][0]<=48000]
        selected.extend(eligible[:12])
    if len(set(selected))!=96:
        raise ValueError("different kernel source fixture")
    files={f"tree/{i:03d}.c":dict(path=p,bytes=release[p][0],sha256=release[p][1])
           for i,p in enumerate(selected)}
    text="".join(d["sha256"]+"  "+name+"\n" for name,d in files.items())
    return files,text.encode()


def prepare(src,prefix,root=ROOT):
    """Create new unmounted files, using only the published release payload."""
    files,sums=inputs(root)
    dest=root/TEMPLATE
    if (dest/"manifest.json").exists():
        return fixtures(root)
    dest.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory() as t:
        d=Path(t)
        data=d/"corpus"
        (data/"tree").mkdir(parents=True)
        for name,v in files.items():
            b=(src/v["path"]).read_bytes()
            if sha(b)!=v["sha256"]:
                raise ValueError("source data differs "+v["path"])
            (data/name).write_bytes(b)
        (data/"sums").write_bytes(sums)
        for p in (data,*data.rglob("*")):
            p.chmod(0o755 if p.is_dir() else 0o644)
        commands={"minix":["-3","-i","512"],"bfs":["-N","128"],"cramfs":["-b","4096",str(data)]}
        images={}
        for kind,opts in commands.items():
            mkfs=prefix/"usr/sbin"/("mkfs."+kind)
            path=d/kind
            if kind!="cramfs":
                with path.open("xb") as f:
                    f.truncate(8*1024*1024)
            subprocess.run([mkfs,*opts,path],check=True,env=dict(os.environ,LC_ALL="C"))
            if not 0<path.stat().st_size<=8*1024*1024:
                raise ValueError("invalid RAM disk size")
            payload=path.read_bytes()
            zipped=gzip.compress(payload,compresslevel=7,mtime=0)
            (dest/(kind+".gz")).write_bytes(zipped)
            images[kind]=dict(tool=digest(mkfs),gzip=sha(zipped),length=len(payload),raw=sha(payload))
        save(dest/"manifest.json",dict(images=images,files=files,sums=sha(sums),
                                       packages=digest(root/"config/debian-filesystems.json")))
    return fixtures(root)


def fixtures(root):
    folder=root/TEMPLATE
    data=read(folder/"manifest.json")
    files,sums=inputs(root)
    if (data["files"]!=files or data["sums"]!=sha(sums) or set(data["images"])!=set(FILESYSTEMS)
        or data["packages"]!=digest(root/"config/debian-filesystems.json")):
        raise ValueError("different filesystem fixture")
    for key,row in data["images"].items():
        b=(folder/(key+".gz")).read_bytes()
        raw=gzip.decompress(b)
        if (sha(b),sha(raw),len(raw))!=(row["gzip"],row["raw"],row["length"]):
            raise ValueError("fixture changed "+key)
    return data


def locations(symbols):
    # Linux's function profiler displays at most 30 characters. A second
    # possible definition in the linked kernel or any loaded module rules
    # out a source attribution for that prefix.
    known=defaultdict(list)
    for name,path,line,_,_,image in symbols:
        if not image or image in NAMES:
            known[name[:30]].append((image,name,path,line))
    return {s:dict(driver=NAMES[v[0][0]],name=v[0][1],path=v[0][2],line=v[0][3])
            for s,v in sorted(known.items()) if len(v)==1 and v[0][0] in NAMES and v[0][2] and v[0][3]}


def image_data(root,key):
    build=root/"builds"/key
    m=read(build/"build.json")
    if m["config"]!=digest(root/"config/broad.config") or digest(build/"bzImage")!=m["image"]:
        raise ValueError("different module demonstration kernel")
    modules={k:m["modules"][v]["sha256"] for k,v in DRIVERS.items()}
    for k,p in DRIVERS.items():
        if digest(build/"modules"/p)!=modules[k]:
            raise ValueError("wrong module "+k)
    table=load_gz(build/"index.json.gz")
    if tag(table)!=m["index_hash"]:
        raise ValueError("wrong build index")
    return m,modules,locations(table["symbols"])


def encode(files):
    """Small deterministic newc initramfs."""
    buf=io.BytesIO()
    devices={"dev/console":(5,1),"dev/null":(1,3)}
    for i,(name,(mode,raw)) in enumerate(sorted(files.items())+[("TRAILER!!!",(0,b""))],1):
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("bad archive name")
        path=name.encode()+b"\0"
        header=(i,mode,0,0,2 if mode==0o40755 else 1,1798070400,len(raw),0,0,
                *devices.get(name,(0,0)),len(path),0)
        buf.write(b"070701"+"".join(f"{x:08x}" for x in header).encode()+path)
        buf.write(b"\0"*(-buf.tell()%4))
        buf.write(raw)
        buf.write(b"\0"*(-buf.tell()%4))
    buf.write(b"\0"*(-buf.tell()%512))
    return buf.getvalue()


def ramfs(root,key,busybox,names):
    b=busybox.read_bytes()
    if sha(b)!=read(root/"config/manifest.json")["bin/busybox"][2]:
        raise ValueError("expected measured BusyBox binary")
    files={k:(0o40755,b"") for k in "bin dev sys proc tmp mods images archive files backup".split()}
    files.update({"dev/console":(0o20600,b""),"dev/null":(0o20666,b""),
                  "bin/busybox":(0o100755,b),"init":(0o100755,(root/INIT).read_bytes()),
                  "functions":(0o100644,("\n".join(sorted(names))+"\n").encode()),
                  "expected":(0o100644,("\n".join(sorted(DRIVERS))+"\n").encode())})
    for k,p in DRIVERS.items():
        files["mods/"+k+".ko"]=0o100644,(root/"builds"/key/"modules"/p).read_bytes()
    for k in FILESYSTEMS:
        files["images/"+k]=0o100644,gzip.decompress((root/TEMPLATE/(k+".gz")).read_bytes())
    return encode(files)


def parse(text,inputs,names):
    rows=text.splitlines()
    for token in ["MODULES_BEGIN 6.12.123","MODULES_COMPLETE","MODULE_LINKS 32 24",
                  f"MODULE_FILES {len(inputs['files'])} {inputs['sums']}"]:
        if rows.count(token)!=1:
            raise ValueError("missing successful guest check "+token)
    if any(part in text for part in ("MODULES_INCOMPLETE","Kernel panic","WARNING: CPU:","Oops:","BUG:")):
        raise ValueError("guest diagnostic")
    phases={"MODULES_BEGIN":0,"MODULE_LOADED":1,"MODULE_FILES":2,"MODULE_LINKS":3,
            "MODULE_HITS":4,"MODULE_REMOVED":5,"MODULES_COMPLETE":6}
    markers=[r.split()[0] for r in rows if r.startswith(("MODULE_","MODULES_"))]
    if set(markers)!=set(phases) or markers!=sorted(markers,key=phases.get):
        raise ValueError("module check order differs")
    for phase in ("MODULE_LOADED","MODULE_REMOVED"):
        if Counter(r for r in rows if r.startswith(phase+" "))!=Counter(phase+" "+n for n in DRIVERS):
            raise ValueError("module load/unload evidence differs")
    observed={}
    counts=Counter()
    for line in rows:
        if line.startswith("MODULE_HITS "):
            _,s,n=line.split()
            if s not in names or s in observed or int(n)<1:
                raise ValueError("unexpected or repeated function name")
            observed[s]={**names[s],"calls":int(n)}
            counts[names[s]["driver"]]+=int(n)
    if not WORKLOAD.issubset(counts) or set(counts)-set(DRIVERS):
        raise ValueError("missing profiler evidence for "+repr(WORKLOAD-set(counts)))
    return dict(loaded=DRIVERS,calls={k:counts[k] for k in DRIVERS},functions=observed,observed=len(observed),
                paths=len({v["path"] for v in observed.values()}),files=len(inputs["files"]),
                source_bytes=sum(f["bytes"] for f in inputs["files"].values()),devices=32,snapshots=24)


def record(key,busybox=None,root=ROOT,timeout=3600):
    data=fixtures(root)
    m,mods,names=image_data(root,key)
    log=root/"logs/loadable"/key
    result=root/"results/loadable"/(key+".json")
    receipt=log/"inputs.json"
    firmware=read(root/"logs/base/m01/trial.json")
    base=dict(image=m["image"],modules=mods,fixture=tag(data),locations=tag(names),
              init=digest(root/INIT),busybox=read(root/"config/manifest.json")["bin/busybox"][2],
              qemu=firmware["qemu_sha256"],rom=firmware["firmware"])
    serial=log/"serial.txt"
    if busybox:
        qemu=Path(shutil.which("qemu-system-x86_64"))
        fw=Path(os.environ["QEMU_DATA"])
        if digest(qemu)!=base["qemu"] or digest(fw/"qboot.rom")!=base["rom"]:
            raise ValueError("use the tested QEMU toolchain and ROM")
        guest=ramfs(root,key,busybox,names)
        save(receipt,dict(base,cpio=sha(guest)))
        if not serial.exists():
            with TemporaryDirectory() as d:
                init=Path(d)/"guest.cpio"
                init.write_bytes(guest)
                cmd=[qemu,"-nodefaults","-no-user-config","-display","none","-monitor","none",
                     "-serial","stdio","-nic","none","-no-reboot","-machine","pc,accel=tcg",
                     "-cpu","max","-smp","1","-m","1024M","-L",fw,"-bios",fw/"qboot.rom",
                     "-rtc","base=2026-12-24T00:00:00,clock=vm","-kernel",root/"builds"/key/"bzImage",
                     "-initrd",init,"-append","console=ttyS0,115200 panic=1 kunit.enable=0 loglevel=4"]
                with serial.open("xb") as f:
                    subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=timeout,check=True)
    locked=read(receipt)
    if {k:v for k,v in locked.items() if k!="cpio"}!=base or not re.fullmatch("[a-f0-9]{64}",locked["cpio"]):
        raise ValueError("incorrect module workload manifest")
    observed=parse(serial.read_text(errors="replace"),data,names)
    doc=dict(build=key,trial=tag(locked),serial=digest(serial),image=m["image"],**observed)
    if busybox:
        save(result,doc)
    if read(result)!=doc:
        raise ValueError("different module results")
    return doc


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("key",choices=["fixtures","broadbase","broadstack","broadopt"])
    ap.add_argument("--source",type=Path)
    ap.add_argument("--prefix",type=Path)
    ap.add_argument("--busybox",type=Path)
    a=ap.parse_args()
    if a.key=="fixtures":
        data=prepare(a.source,a.prefix)
        print("Source files",len(data["files"]),"bytes",sum(f["bytes"] for f in data["files"].values()))
    else:
        doc=record(a.key,a.busybox)
        print(a.key,doc["observed"],"unambiguous function hits",doc["calls"])
