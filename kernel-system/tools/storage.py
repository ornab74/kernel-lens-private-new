#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Git, tar and SQLite on disposable Virtio disk snapshots, with filesystem traces."""
import argparse
from collections import defaultdict
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from surface import ROOT,load_gz,read,save,tag,digest
from modules import encode,sha
from volumes import TARGETS,COMPRESSED,materialize,corpus,verify as verified

INIT="guest/storage-init"
CHECK="guest/storage-check.py"
PATH=Path("results/storage")
LOG=Path("logs/storage")
WIDE=("broadbase","broadstack","broadopt")
GROUPS={"base":["ext4"],"tuned":["ext4"],"adapted":["ext4"],**{k:list(TARGETS) for k in WIDE}}


def single(text,name):
    items=re.findall(r"\]\s+"+name+r"=([^\s]*)",text)
    if len(items)!=1:
        raise ValueError("expected a single module metadata field "+name)
    return items[0]


def driver_order(root,key,meta,path):
    if not path:
        return []
    paths=defaultdict(list)
    for p in meta["modules"]:
        paths[Path(p).stem.replace("-","_")].append(p)
    order=[]
    seen=set()
    pending=set()
    def visit(p):
        if p in seen:
            return
        if p in pending:
            raise ValueError("circular module list")
        pending.add(p)
        binary=root/"builds"/key/"modules"/p
        sha=meta["modules"][p]["sha256"]
        if digest(binary)!=sha:
            raise ValueError("different backend "+p)
        data=subprocess.check_output(["readelf","-p",".modinfo",binary],text=True,errors="replace")
        name=single(data,"name")
        if name!=Path(p).stem.replace("-","_") or not re.fullmatch("[A-Za-z0-9_]+",name):
            raise ValueError("unexpected module name")
        deps=[v for v in single(data,"depends").split(",") if v]
        for n in deps:
            if len(paths[n])!=1:
                raise ValueError("ambiguous dependency "+n)
            visit(paths[n][0])
        pending.remove(p)
        seen.add(p)
        order.append(dict(name=name,path=p,sha256=sha,dependencies=deps))
    # F2FS asks for CRC32 by algorithm name at mount time. This does not
    # appear in the static module dependency list. The diskless guest has
    # no system module loader, so explicitly preload this verified provider.
    if path==TARGETS["f2fs"]:
        visit("crypto/crc32_generic.ko")
    visit(path)
    return order


def mount_evidence(root=ROOT):
    """A failed preflight is neither a completed workload nor a performance label."""
    directory=root/"rejected/f2fs-mount-01"
    if not directory.exists():
        return []
    old=read(directory/"inputs.json")
    new=read(root/LOG/"broadbase/f2fs/inputs.json")
    bad=(directory/"serial.txt").read_text(errors="replace")
    good=(root/LOG/"broadbase/f2fs/serial.txt").read_text(errors="replace")
    different={k for k in set(old)|set(new) if old.get(k)!=new.get(k)}
    provider="crypto/crc32_generic.ko"
    if (different-{"drivers","extra","functions"} or
            [d for d in new["drivers"] if d["path"]!=provider]!=old["drivers"] or
            [d["path"] for d in new["drivers"]].count(provider)!=1 or
            new["drivers"][0]["path"]!=provider or "Cannot load crc32 driver." not in bad or
            "STORAGE_ERROR" not in bad or "STORAGE_TREE" in bad or "STORAGE_COMPLETE" in bad or
            "STORAGE_LOAD crc32_generic" not in good or "STORAGE_COMPLETE f2fs" not in good):
        raise ValueError("unexpected F2FS startup evidence")
    retained=[str(p.relative_to(root)) for p in sorted(directory.iterdir()) if p.is_file()]
    directory=root/"rejected/erofs-copy-01"
    if directory.is_dir():
        old=read(directory/"inputs.json")
        new=read(root/LOG/"broadbase/erofs/inputs.json")
        bad=(directory/"serial.txt").read_text(errors="replace")
        good=(root/LOG/"broadbase/erofs/serial.txt").read_text(errors="replace")
        if ({k for k in set(old)|set(new) if old.get(k)!=new.get(k)}!={"init","extra"} or
                old["init"]!=digest(root/INIT) or new["init"]!=sha(init_bytes(root,"erofs")) or
                "dubious ownership" not in bad or "STORAGE_ERROR" not in bad or
                "STORAGE_COMPLETE" in bad or "STORAGE_COMPLETE erofs" not in good):
            raise ValueError("unexpected EROFS replay")
        retained.extend(str(p.relative_to(root)) for p in sorted(directory.iterdir()) if p.is_file())
    return retained


def resolve(symbols,kind,drivers):
    """Withhold all 30-character collisions across the kernel and loaded objects."""
    active={mod["path"] for mod in drivers}
    names={}
    for name,path,line,_,_,module in symbols:
        if module and module not in active:
            continue
        prefix=name[:30]
        if prefix in names:
            names[prefix]=None
        elif ((path and line) and ((module==TARGETS[kind] and module) or
                                    (not TARGETS[kind] and not module and path.startswith("fs/ext4/")))):
            names[prefix]=dict(name=name,path=path,line=line,module=module)
        else:
            names[prefix]=None
    return {n:v for n,v in names.items() if v}


def parse(serial,kind,mods,locations,truth,sums,files):
    lines=serial.splitlines()
    if any(x in serial for x in ("STORAGE_ERROR","Kernel panic","WARNING: CPU:","Oops:","BUG:","Call Trace:")):
        raise ValueError("guest diagnostic in storage check")
    tree=truth["gitindex"]
    tokens=["STORAGE_BEGIN "+kind+" 6.12.123"]+["STORAGE_LOAD "+m["name"] for m in mods]
    tokens+=["STORAGE_FILES "+str(files)+" "+sha(sums),"STORAGE_TREE "+tree]
    if kind not in COMPRESSED:
        tokens+=["CHECK prepare "+truth["prepare"],"CHECK sqlwal "+truth["sqlwal"],
                 "STORAGE_STORED "+tree,"CHECK sqlread "+truth["sqlread"],
                 "STORAGE_WAL "+str(sum(i%11!=0 for i in range(2048)))+" "+truth["sqlwal"]]
    tokens+=["STORAGE_REMOUNT "+kind]
    hits={}
    for line in lines:
        if line.startswith("STORAGE_HIT "):
            _,name,n=line.split()
            if name not in locations or name in hits or not n.isdigit() or not int(n):
                raise ValueError("unexpected trace entry "+name)
            hits[name]=dict(calls=int(n),**locations[name])
            tokens.append(line)
    tokens+=["STORAGE_UNLOAD "+m["name"] for m in reversed(mods)]
    tokens+=["STORAGE_COMPLETE "+kind]
    actual=[r for r in lines if r.startswith(("STORAGE_","CHECK "))]
    if actual!=tokens:
        miss=next(((got,need) for got,need in zip(actual,tokens) if got!=need),(len(actual),len(tokens)))
        raise ValueError("storage guest checks differ "+str(miss))
    if not hits:
        raise ValueError("no uniquely traced functions for "+kind)
    return dict(files=files,tree=tree,writable=kind not in COMPRESSED,wal=truth["sqlwal"] if kind not in COMPRESSED else None,
                traces=hits,functions=len(hits),paths=len({r["path"] for r in hits.values()}),
                calls=sum(r["calls"] for r in hits.values()))


def init_bytes(root,kind):
    script=(root/INIT).read_bytes()
    if kind in COMPRESSED:
        # Files copied from the read-only disk retain their bytes and mode.
        # The new working tree belongs to its creator in the private tmpfs.
        line=b"/usr/bin/cp -a /data /tmp/project"
        if script.count(line)!=1:
            raise ValueError("unexpected read-only fixture")
        script=script.replace(line,b"/usr/bin/cp -a --no-preserve=ownership /data /tmp/project")
    return script


def append_image(root,key,kind,drivers,locations,sums):
    names=[m["name"] for m in drivers]
    def listing(lines):
        return "".join(name+"\n" for name in lines).encode()
    files={"vol":(0o40755,b""),"storage-init":(0o100755,init_bytes(root,kind)),
           "vol/check.py":(0o100644,(root/CHECK).read_bytes()),
           "vol/order":(0o100644,listing(names)),"vol/reverse":(0o100644,listing(reversed(names))),
           "vol/expected":(0o100644,listing(sorted(names))),"vol/name":(0o100644,(kind+"\n").encode()),
           "vol/symbols":(0o100644,listing(sorted(locations))),"vol/sums":(0o100644,sums)}
    for mod in drivers:
        files["vol/"+mod["name"]+".ko"]=(0o100644,(root/"builds"/key/"modules"/mod["path"]).read_bytes())
    return encode(files)


def run(image,init,disk,log,qemu,fw,timeout):
    command=[qemu,"-nodefaults","-no-user-config","-display","none","-monitor","none",
             "-serial","stdio","-nic","none","-no-reboot","-machine","pc,accel=tcg","-cpu","max",
             "-smp","1","-m","1536M","-L",fw,"-bios",fw/"qboot.rom","-kernel",image,
             "-rtc","base=2026-12-24T00:00:00,clock=vm","-initrd",init,
             "-drive","if=virtio,format=raw,snapshot=on,file="+str(disk),
             "-append","console=ttyS0,115200 panic=1 loglevel=4 kunit.enable=0 rdinit=/storage-init",
             "-icount","shift=1,align=off,sleep=off"]
    with log.open("xb") as out:
        subprocess.run(command,check=True,timeout=timeout,stdout=out,stderr=subprocess.STDOUT)

def record(key,runtime=None,only=None,root=ROOT,timeout=5400):
    kinds=GROUPS[key]
    if only and only not in kinds:
        raise ValueError("wrong storage build")
    prefix=root/"builds"/key
    meta=read(prefix/"build.json")
    table=load_gz(prefix/"index.json.gz")
    image=prefix/"bzImage"
    if tag(table)!=meta["index_hash"] or digest(image)!=meta["image"]:
        raise ValueError("different kernel")
    basic=read(root/"logs/base/m01/trial.json")
    runtime_info=read(root/"config/runtime.json")
    if basic["runtime"]!=runtime_info or digest(root/"config/manifest.json")!=runtime_info["manifest.json"]:
        raise ValueError("wrong guest file manifest")
    if runtime:
        qemu=Path(shutil.which("qemu-system-x86_64"))
        fw=Path(os.environ["QEMU_DATA"])
        if (digest(qemu)!=basic["qemu_sha256"] or digest(fw/"qboot.rom")!=basic["firmware"] or
            digest(runtime/"guest.cpio")!=runtime_info["guest.cpio"]):
            raise ValueError("different VM or initramfs")
    fixtures=verified(root)
    files,sums=corpus(root)
    docs={}
    for kind in ([only] if only else kinds):
        path=root/LOG/key/kind
        drivers=driver_order(root,key,meta,TARGETS[kind])
        names=resolve(table["symbols"],kind,drivers)
        suffix=append_image(root,key,kind,drivers,names,sums)
        receipt=dict(key=key,kind=kind,image=meta["image"],index=meta["index_hash"],
                    qemu=basic["qemu_sha256"],bios=basic["firmware"],drivers=drivers,functions=tag(names),
                    fixture=tag(fixtures),runtime=runtime_info["guest.cpio"],extra=sha(suffix),
                    init=sha(init_bytes(root,kind)),checker=digest(root/CHECK))
        logs=path/"serial.txt"
        result=root/PATH/key/(kind+".json")
        if runtime:
            save(path/"inputs.json",receipt)
            if not logs.exists():
                with TemporaryDirectory() as tmp:
                    vol=materialize(root,kind,Path(tmp),runtime)
                    init=Path(tmp)/"storage.cpio"
                    with init.open("xb") as out,(runtime/"guest.cpio").open("rb") as src:
                        shutil.copyfileobj(src,out,length=2**20)
                        out.write(suffix)
                    run(image,init,vol,logs,qemu,fw,timeout)
        if read(path/"inputs.json")!=receipt:
            raise ValueError("different workload definition")
        data=parse(logs.read_text(errors="replace"),kind,drivers,names,basic["checks"],sums,len(files))
        doc=dict(build=key,image=meta["image"],kind=kind,receipt=tag(receipt),serial=digest(logs),
                 drivers=drivers,**data)
        if runtime:
            save(result,doc)
        if read(result)!=doc:
            raise ValueError("different filesystem workload receipt")
        print(key,kind,doc["functions"],"traced entries,",doc["paths"],"files,",
              doc["calls"],"mapped calls, git tree",doc["tree"][:12],flush=True)
        docs[kind]=doc
    return docs


def review(root,records):
    rows=[]
    for row in records:
        key=row["build"]
        if key not in GROUPS:
            continue
        directory=root/PATH/key
        if not directory.is_dir():
            continue
        if {p.stem for p in directory.glob("*.json")}!=set(GROUPS[key]):
            raise ValueError("incomplete storage suite")
        for name in GROUPS[key]:
            doc=read(directory/(name+".json"))
            if (doc["image"]!=row["update"]["image"] or doc["build"]!=key or doc["kind"]!=name
                or tag(read(root/LOG/key/name/"inputs.json"))!=doc["receipt"]
                or digest(root/LOG/key/name/"serial.txt")!=doc["serial"]):
                raise ValueError("different storage evidence")
            if key in WIDE and row["update"].get("storage",{}).get(name)!=tag(doc):
                raise ValueError("different module workload in ledger")
            rows.append(doc)
    return rows


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("key",choices=sorted(GROUPS))
    p.add_argument("--runtime",type=Path)
    p.add_argument("--only",choices=list(TARGETS))
    a=p.parse_args()
    record(a.key,a.runtime,a.only)
