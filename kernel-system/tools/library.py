#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Recompress the exact upstream TAR as a seekable multi-member gzip stream.

GNU tar can extract it normally. The local browser only reads the members
spanning a requested path. Every source is checked against the release table.
"""
import argparse
import gzip
import hashlib
import json
import lzma
from pathlib import Path
import tarfile
from provenance import ROOT, RELEASE, ARCHIVE_SHA, digest, load_gz, write_gz

BLOCK = 262144
NAME = RELEASE + ".tar.gz"


class Writer:
    def __init__(self, src, dest):
        self.src, self.dest = src, dest
        self.table = [0]
        self.running = hashlib.sha256()
        self.block = bytearray()
        self.bytes = 0

    def drain(self):
        if self.block:
            self.dest.write(gzip.compress(bytes(self.block), compresslevel=6, mtime=0))
            self.table.append(self.dest.tell())
            self.block.clear()

    def read(self, n):
        data = self.src.read(n)
        self.running.update(data)
        self.bytes += len(data)
        pos = 0
        while pos < len(data):
            length = min(len(data)-pos, BLOCK-len(self.block))
            self.block.extend(data[pos:pos+length])
            if len(self.block) == BLOCK:
                self.drain()
            pos += length
        return data


def release_index(root=ROOT):
    expected = dict(load_gz(root/"config/release.json.gz")["files"])
    links = json.loads((root/"config/release-links.json").read_text())
    expected.update({p:["link",target] for p,target in links.items()})
    return expected


def create(archive, root=ROOT):
    if digest(archive) != ARCHIVE_SHA:
        raise ValueError("different upstream archive")
    output = root / NAME
    partial = output.with_name(NAME+".part")
    expected = release_index(root)
    files, links = {}, {}
    with lzma.open(archive, "rb") as raw, partial.open("xb") as target:
        writer = Writer(raw, target)
        with tarfile.open(mode="r|", fileobj=writer, bufsize=65536) as tar:
            for entry in tar:
                if entry.isdir():
                    continue
                if not entry.name.startswith(RELEASE+"/"):
                    raise ValueError("unexpected archive root")
                name = entry.name[len(RELEASE)+1:]
                if entry.isfile():
                    body = tar.extractfile(entry).read()
                    actual = [len(body), hashlib.sha256(body).hexdigest()]
                    files[name] = [entry.offset_data, *actual]
                elif entry.issym():
                    actual = ["link",entry.linkname]
                    links[name] = entry.linkname
                else:
                    raise ValueError("unexpected source archive entry")
                if expected.pop(name) != actual:
                    raise ValueError("different bytes for "+name)
                if (len(files)+len(links)) % 20000 == 0:
                    print("Packed",len(files)+len(links),"entries", flush=True)
        while writer.read(65536):
            pass
        writer.drain()
    if expected:
        raise ValueError("incomplete archive")
    with partial.open("rb") as f:
        first = hashlib.sha256(f.read(65536)).hexdigest()
    meta = dict(file=NAME, source=ARCHIVE_SHA, tar=writer.running.hexdigest(),
                gzip=digest(partial), size=partial.stat().st_size, prefix=first,
                raw_size=writer.bytes, files=len(files), links=len(links), block=BLOCK)
    data = dict(meta=meta, offsets=writer.table, files=files, links=links)
    save = root / "config/library.json.gz"
    write_gz(save,data)
    partial.rename(output)
    print(json.dumps(meta),flush=True)


def accepted(archive, root=ROOT):
    fingerprint = digest(archive)
    if fingerprint == ARCHIVE_SHA:
        return "xz"
    file = root / "config/library.json.gz"
    if file.exists():
        meta = load_gz(file)["meta"]
        if meta["source"] == ARCHIVE_SHA and meta["gzip"] == fingerprint:
            return "gz"
    raise ValueError("unrecognized release archive")


def verify(archive, root=ROOT, original=None):
    info = load_gz(root/"config/library.json.gz")
    meta = info["meta"]
    if accepted(archive, root) != "gz":
        raise ValueError("use the included .tar.gz")
    expected = release_index(root)
    if original and (digest(original) != ARCHIVE_SHA or
                     hashlib.file_digest(lzma.open(original,"rb"),"sha256").hexdigest() != meta["tar"]):
        raise ValueError("different uncompressed tar stream")
    offsets, block = info["offsets"], meta["block"]
    if offsets[0] or offsets[-1] != archive.stat().st_size or meta["size"] != offsets[-1]:
        raise ValueError("wrong gzip offsets")
    if len(info["files"]) != meta["files"] or len(info["links"]) != meta["links"]:
        raise ValueError("entry count mismatch")
    for path, target in info["links"].items():
        if expected.pop(path) != ["link",target]:
            raise ValueError(path)
    runs = hashlib.sha256()
    previous = -1
    curbytes = b""
    with archive.open("rb") as f:
        if hashlib.sha256(f.read(65536)).hexdigest() != meta["prefix"]:
            raise ValueError("source archive signature differs")
        f.seek(0)
        def advance():
            nonlocal previous,curbytes
            previous += 1
            curbytes = gzip.decompress(f.read(offsets[previous+1]-offsets[previous]))
            if len(curbytes) != min(block,meta["raw_size"]-previous*block):
                raise ValueError("archive member size differs")
            runs.update(curbytes)
        for path,(start,size,sha) in sorted(info["files"].items(),key=lambda x:x[1][0]):
            if expected.pop(path) != [size,sha]:
                raise ValueError(path)
            h = hashlib.sha256()
            pos = start
            while pos < start+size:
                while previous < pos//block:
                    advance()
                if previous != pos//block:
                    raise ValueError("invalid file position")
                length = min(block-pos%block,start+size-pos)
                h.update(curbytes[pos%block:pos%block+length])
                pos += length
            if h.hexdigest() != sha:
                raise ValueError(path)
        while previous < len(offsets)-2:
            advance()
    if expected or runs.hexdigest() != meta["tar"]:
        raise ValueError("different contents or missing files")
    print("Verified",meta["files"],"regular files,",meta["links"],"links and the TAR stream.",flush=True)


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--create",type=Path,metavar="ORIGINAL_XZ")
    p.add_argument("--original",type=Path,help="also compare complete uncompressed upstream TAR")
    p.add_argument("--archive",type=Path,default=ROOT/NAME)
    args=p.parse_args()
    if args.create:
        create(args.create)
    verify(args.archive,original=args.original)
