#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Create small compressed images in the workspace. Only QEMU mounts them."""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from surface import ROOT,read,save,digest,load_gz,tag
from modules import sha
PACKAGES="config/debian-storage.json"
DEST="notes/volumes"
EXT="ext4"
WRITABLE={"xfs":"fs/xfs/xfs.ko","f2fs":"fs/f2fs/f2fs.ko","btrfs":"fs/btrfs/btrfs.ko"}
COMPRESSED={"erofs":"fs/erofs/erofs.ko","squashfs":"fs/squashfs/squashfs.ko"}
TARGETS={EXT:"",**WRITABLE,**COMPRESSED}
MIB=1024*1024


def corpus(root):
    all_files=read(root/"config/manifest.json")
    release=load_gz(root/"config/release.json.gz")["files"]
    prefix="fixture/project/"
    files={}
    for name,(mode,size,checksum) in sorted(all_files.items()):
        if not name.startswith(prefix) or mode.startswith("0o4"):
            continue
        p=name[len(prefix):]
        if mode!="0o100644" or [size,checksum]!=release[p] or " " in p or ".." in Path(p).parts:
            raise ValueError("different or missing corpus file "+p)
        files[p]=[size,checksum]
    if len(files)!=346 or sum(r[0] for r in files.values())!=2401387:
        raise ValueError("wrong number of corpus files or bytes")
    sums="".join(v[1]+"  "+p+"\n" for p,v in files.items()).encode()
    return files,sums


def prepare(source,prefix,root=ROOT):
    files,sums=corpus(root)
    out=root/DEST
    if (out/"manifest.json").is_file():
        return verify(root)
    out.mkdir(parents=True,exist_ok=True)
    programs={"xfs":"sbin/mkfs.xfs","btrfs":"sbin/mkfs.btrfs","f2fs":"sbin/mkfs.f2fs",
              "squashfs":"bin/mksquashfs","erofs":"bin/mkfs.erofs"}
    usr=prefix.resolve()/"usr"
    env=dict(os.environ,LD_LIBRARY_PATH=str(usr/"lib/x86_64-linux-gnu"),LC_ALL="C")
    items={}
    with TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        data=tmp/"project"
        for path,(_,h) in files.items():
            raw=(source/path).read_bytes()
            if sha(raw)!=h:
                raise ValueError("different kernel payload "+path)
            (data/path).parent.mkdir(parents=True,exist_ok=True)
            (data/path).write_bytes(raw)
        for item in [data,*data.rglob("*")]:
            item.chmod(0o755 if item.is_dir() else 0o644)
            os.utime(item,(1798070400,1798070400))
        for name,rel in programs.items():
            path=tmp/(name+".raw")
            # Each formatting utility receives a fresh regular file in this
            # temporary directory. Nothing is mounted on the build host.
            if name in WRITABLE:
                with path.open("xb") as f:
                    f.truncate(384*MIB)
                if not path.is_file() or path.is_symlink():
                    raise ValueError("expected a new scratch file")
            opts={"btrfs":["-q","-K",path],"xfs":["-q","-K",path],"f2fs":["-q","-t","0",path],
                  "erofs":["-zlz4","-T","1798070400",path,data],
                  "squashfs":[data,path,"-comp","zstd","-noappend","-no-progress","-quiet","-processors","1","-all-root",
                              "-mkfs-time","1798070400"]}[name]
            subprocess.run([usr/rel,*opts],check=True,env=env)
            if not path.is_file() or not 0<path.stat().st_size<=384*MIB or path.stat().st_size%512:
                raise ValueError("wrong fixture size "+name)
            archive=out/(name+".gz")
            with path.open("rb") as src,archive.open("xb") as parent:
                with gzip.GzipFile(filename="",mode="wb",fileobj=parent,mtime=0,compresslevel=4) as dst:
                    shutil.copyfileobj(src,dst,length=2**20)
            items[name]=dict(tool=digest(usr/rel),gz=digest(archive),size=path.stat().st_size,raw=digest(path))
            print(name,items[name]["size"],"bytes before compression,",archive.stat().st_size,"archived",flush=True)
    save(out/"manifest.json",dict(packages=digest(root/PACKAGES),volumes=items,contents=tag(files),
                                  sums=sha(sums),base=read(root/"config/runtime.json")["ext4.raw"]))
    return verify(root,full=True)


def verify(root,full=False):
    out=root/DEST
    doc=read(out/"manifest.json")
    files,sums=corpus(root)
    if (set(doc["volumes"])!=set(TARGETS)-{EXT} or doc["packages"]!=digest(root/PACKAGES)
        or doc["contents"]!=tag(files) or doc["sums"]!=sha(sums)
        or doc["base"]!=read(root/"config/runtime.json")["ext4.raw"]):
        raise ValueError("different volume manifest")
    for k,rec in doc["volumes"].items():
        archived=out/(k+".gz")
        if digest(archived)!=rec["gz"]:
            raise ValueError("different volume "+k)
        if full:
            with gzip.open(archived,"rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=rec["raw"] or f.tell()!=rec["size"]:
                    raise ValueError("different expanded volume "+k)
    return doc


def materialize(root,name,tmp,runtime):
    doc=verify(root)
    if name==EXT:
        path=runtime/"ext4.raw"
        if digest(path)!=doc["base"]:
            raise ValueError("different runtime volume")
        return path.resolve()
    rec=doc["volumes"][name]
    path=tmp/(name+".raw")
    # Expand zero regions as sparse extents, so the file consumes little disk.
    with gzip.open(root/DEST/(name+".gz"),"rb") as f,path.open("xb") as dst:
        while block:=f.read(65536):
            if block.count(b"\0")==len(block):
                dst.seek(len(block),1)
            else:
                dst.write(block)
        dst.truncate()
    if path.stat().st_size!=rec["size"] or digest(path)!=rec["raw"]:
        raise ValueError("expanded volume differs "+name)
    return path.resolve()


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source",type=Path)
    ap.add_argument("--prefix",type=Path)
    opts=ap.parse_args()
    print(tag(prepare(opts.source,opts.prefix) if opts.source else verify(ROOT,full=True)))
