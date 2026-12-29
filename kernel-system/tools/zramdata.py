#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build and verify file, database, filesystem, calibration and control inputs for zram."""
import argparse
import gzip
import os
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from modules import encode, inputs, sha
from surface import ROOT,read,save,tag,digest,load_gz

SCOPE="notes/zpages"
MANIFEST=SCOPE+"/manifest.json"
PAGE=4096
PROBES={
    "edges":("lzo-rle","Different last word"),
    "early":("lzo-rle","First interior word differs"),
    "middle":("lzo-rle","Middle word differs"),
    "empty":("lzo-rle","Zero pages")}
REAL={
    "tree":("lz4hc","Kernel source archive"),
    "catalog":("lzo","SQLite release catalog"),
    "pruned":("lzo","Overwrite after a bulk deletion"),
    "volume":("lz4","Ext4 source volume"),
    "packed":("zstd","Compressed CramFS archive"),
    "erofs":("842","Compressed EROFS archive")}
CHECKS={
    "offsets":("deflate","One different word per page"),
    "nonzero":("lz4hc","Uniform nonzero pages")}
JOBS={**PROBES,**REAL,**CHECKS}
PROTOCOL="config/zram.json"


def design():
    return dict(schema=1,builds=["broadbase","zpages"],probe_pairs=3,pairs=7,
                page_bytes=PAGE,word_bytes=8,transfer_bytes=65536,
                jobs={k:dict(codec=c,title=t) for k,(c,t) in JOBS.items()},
                training=list(PROBES),applications=list(REAL),controls=list(CHECKS),
                primary="Median percentage change in total kernel instructions during direct writes for the six real images. Pair totals within each boot group.",
                checks="Keep the same boot image and module dependencies. Read back every byte. Confirm the number of uniform pages and stored bytes, a clean device status and the restored Ext4 files.",
                forecast="Fit per-page event savings to the three frozen input features using the probe pairs. Use a separate original-only run to convert to percentages. Freeze before any candidate runs on the new panel.",
                limitations="One author-selected workload mix. An Ext4 image can contain many unused pages. Report dense files, the complete real group without Ext4, readback and synthetic controls separately. No native-time claims.")


def page_fields(raw):
    """Count actual interior scalar checks in input order. No timing labels."""
    if not raw or len(raw)%PAGE:
        raise ValueError("whole pages required")
    x=np.frombuffer(raw,dtype="<u8").reshape(-1,PAGE//8)
    enters=x[:,0]==x[:,-1]
    inside=x[enters,1:-1]!=x[enters,:1]
    mismatches=inside.any(axis=1)
    words=np.where(mismatches,inside.argmax(axis=1)+1,inside.shape[1])
    # The four-word loop has a scalar tail of two, so neither tail
    # word contributes to the estimate of eliminated group boundaries.
    n=(inside.shape[1]//4)*4
    grouped=np.minimum(words,n)
    turns=(grouped-((grouped+3)//4)).sum()
    return dict(pages=len(x),entered=int(enters.sum()),same=int((~mismatches).sum()),
                scalar=int(words.sum()),saved_steps=int(turns))


def synthetic(name):
    if name in PROBES:
        page=bytearray(PAGE)
        if name!="empty":
            page[{"edges":PAGE-8,"early":8,"middle":PAGE//2}[name]]=1
        return bytes(page)*1024
    if name=="nonzero":
        return b"".join((i*31+1).to_bytes(8,"little")*(PAGE//8) for i in range(1024))
    if name=="offsets":
        data=bytearray(PAGE*(PAGE//8))
        for j in range(PAGE//8):
            data[j*PAGE+8*j]=1
        return bytes(data)
    raise KeyError(name)


def catalog_rows(root=ROOT):
    entries=load_gz(root/"config/release.json.gz")["files"]
    return [(k,v[0],v[1]) for k,v in sorted(entries.items()) if type(v[0]) is int]


def database(file,rows):
    with sqlite3.connect(file) as db:
        db.execute("pragma page_size=4096")
        db.execute("pragma secure_delete=ON")
        db.execute("create table files(path text not null, bytes integer, sha256 text not null)")
        db.executemany("insert into files values(?,?,?)",rows)
        db.execute("create index bysize on files(bytes)")
        db.commit()
        full=file.read_bytes()
        db.execute("delete from files where rowid > ?",(len(rows)//4,))
        db.commit()
        reduced=file.read_bytes()
    db.close()
    if len(full)!=len(reduced):
        raise ValueError("overwrite must reuse the exact device length")
    return full,reduced


def query(raw,rows):
    # Operate on a private copy. Verify all retained rows and the real index query.
    with sqlite3.connect(":memory:") as db:
        db.deserialize(raw)
        db.execute("pragma query_only=ON")
        if db.execute("pragma integrity_check").fetchall()!=[("ok",)]:
            raise ValueError("incorrect SQLite page structure")
        if db.execute("select * from files order by rowid").fetchall()!=rows:
            raise ValueError("catalog content mismatch")
        tested=db.execute("select count(*), sum(bytes) from files indexed by bysize where bytes >= 4096").fetchone()
        good=[n for _,n,_ in rows if n>=4096]
        if tested!=(len(good),sum(good)):
            raise ValueError("catalog aggregate mismatch")
        free=db.execute("pragma freelist_count").fetchone()[0]
    db.close()
    return dict(rows=len(rows),indexed_count=tested[0],indexed_bytes=tested[1],free_pages=free)


def corpus(src,folder,root):
    files,sums=inputs(root)
    values={"tree":(0o40755,b""),"sums":(0o100644,sums)}
    for name,item in files.items():
        raw=(src/item["path"]).read_bytes()
        if sha(raw)!=item["sha256"] or len(raw)!=item["bytes"]:
            raise ValueError(name)
        values[name]=(0o100644,raw)
    (folder/"tree").mkdir(parents=True)
    for name,(mode,data) in values.items():
        if mode==0o100644:
            (folder/name).write_bytes(data)
            (folder/name).chmod(0o644)
    for file in sorted([folder,*folder.rglob("*")],reverse=True):
        os.utime(file,(1798070400,1798070400))
    return encode(values)


def volume(prefix,folder,output):
    uid="11111111-1111-4111-8111-111111111111"
    env=dict(os.environ,MKE2FS_CONFIG=str(prefix/"etc/mke2fs.conf"),
             LD_LIBRARY_PATH=str(prefix/"usr/lib/x86_64-linux-gnu"),E2FSPROGS_FAKE_TIME="1798070400")
    with output.open("xb") as f:
        f.truncate(16*1024*1024)
    subprocess.run([prefix/"usr/sbin/mke2fs","-q","-F","-t","ext4","-b","4096","-m","0","-d",folder,
                    "-O","^has_journal","-U",uid,"-E","lazy_itable_init=0,hash_seed="+uid,output],
                   env=env,check=True)
    return output.read_bytes()


def full_pages(raw):
    return raw+bytes(-len(raw)%PAGE)


def descriptions(raw,root):
    files,sums=inputs(root)
    rows=catalog_rows(root)
    if set(raw)!=set(JOBS):
        raise ValueError("different images")
    values={k:dict(**page_fields(v),bytes=len(v),sha256=sha(v),codec=JOBS[k][0]) for k,v in raw.items()}
    if not (values["empty"]["same"]==values["nonzero"]["same"]==1024 and
            values["offsets"]["same"]==0 and values["pruned"]["same"]>values["catalog"]["same"]):
        raise ValueError("unexpected calibration or database page classes")
    return dict(design=tag(design()),corpus=tag(files),checksums=sha(sums),files=len(files),images=values,
                catalog=query(raw["catalog"],rows),pruned=query(raw["pruned"],rows[:len(rows)//4]))


def originals(root):
    return {n:full_pages(gzip.decompress((root/rel).read_bytes())) for n,rel in
             (("packed","notes/devices/cramfs.gz"),("erofs","notes/volumes/erofs.gz"))}


def create(src,prefix,root=ROOT):
    save(root/PROTOCOL,design())
    dest=root/SCOPE
    dest.mkdir(exist_ok=False,parents=True)
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        raw=dict(tree=full_pages(corpus(src,folder/"source",root)))
        raw["volume"]=volume(prefix,folder/"source",folder/"volume.img")
        raw["catalog"],raw["pruned"]=database(folder/"release.db",catalog_rows(root))
    for n,data in raw.items():
        (dest/(n+".gz")).write_bytes(gzip.compress(data,compresslevel=5,mtime=0))
    raw.update(originals(root))
    raw.update({k:synthetic(k) for k in [*PROBES,*CHECKS]})
    save(root/MANIFEST,descriptions(raw,root))
    return load(root)


def load(root=ROOT):
    if read(root/PROTOCOL)!=design():
        raise ValueError("different zram plan")
    raw=originals(root)
    for name in ["tree","volume","catalog","pruned"]:
        raw[name]=gzip.decompress((root/SCOPE/(name+".gz")).read_bytes())
    raw.update({k:synthetic(k) for k in [*PROBES,*CHECKS]})
    if descriptions(raw,root)!=read(root/MANIFEST):
        raise ValueError("different zram input fields")
    return raw


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path)
    p.add_argument("--prefix",type=Path)
    args=p.parse_args()
    if args.source and not args.prefix:
        p.error("provide the guest utilities prefix")
    raw=create(args.source.resolve(),args.prefix.resolve()) if args.source else load()
    d=read(ROOT/MANIFEST)
    for key in JOBS:
        v=d["images"][key]
        print(key,v["pages"],"pages,",v["same"],"uniform")
    print(d["catalog"],d["pruned"])
