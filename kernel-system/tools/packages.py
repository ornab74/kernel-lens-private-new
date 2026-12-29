#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fetch only the recorded Debian packages and unpack without host installation."""
from pathlib import Path
import subprocess as sp
import lzma
import json
import sys
import argparse
import re
import concurrent.futures
from provenance import digest, ROOT

def materialize(packages, dest):
    downloads = dest / "debs"
    downloads.mkdir(parents=True,exist_ok=True)
    def fetch(v):
        name, pkg = v
        if (not re.fullmatch(r"[a-z0-9+.-]+",name) or
                not re.fullmatch(r"pool/main/[\w.+~/-]+\.deb",pkg["file"]) or
                ".." in Path(pkg["file"]).parts):
            raise ValueError(name)
        target = downloads / (name + ".deb")
        if not target.is_file():
            sp.run(["curl","--retry","3","-fsSL","https://deb.debian.org/debian/" + pkg["file"],
                    "-o",str(target)],check=True)
        if digest(target)!=pkg["sha256"]:
            raise ValueError("wrong package " + name)
        return target
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for p in pool.map(fetch,sorted(packages.items())):
            sp.run(["dpkg-deb","-x",p,dest/"local"],check=True)
            print(p.stem,flush=True)

def register(arch, names, release, packages):
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        verified=Path(tmp)/"verified"
        sp.run(["sqv","--keyring","/usr/share/keyrings/debian-archive-keyring.gpg",
                "--cleartext","--output",verified,release],check=True)
        clear=verified.read_text()
    if not re.search("^ "+digest(packages)+r"\s+\d+ main/binary-"+arch+r"/Packages.xz$",clear,re.M):
        raise ValueError("wrong Debian index")
    selected = {}
    for entry in lzma.open(packages,"rt").read().split("\n\n"):
        name=entry.split("\n",1)[0].removeprefix("Package: ")
        if name not in names:
            continue
        fields=dict(x.split(": ",1) for x in entry.splitlines() if ": " in x and not x.startswith(" "))
        selected[name]=dict(file=fields["Filename"],version=fields["Version"],sha256=fields["SHA256"])
    if set(selected)!=names:
        raise ValueError("unknown package names " + str(names - set(selected)))
    return selected

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("lock",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--arch",choices=["amd64","arm64","riscv64"])
    parser.add_argument("--index",type=Path)
    parser.add_argument("--release",type=Path)
    parser.add_argument("--names",nargs="+")
    parser.add_argument("--only-register",action="store_true")
    args=parser.parse_args()
    lock=json.loads(args.lock.read_text()) if args.lock.exists() else {}
    if args.names:
        items=register(args.arch,set(args.names),args.release,args.index)
        for n,info in items.items():
            if n in lock and lock[n] != info:
                raise ValueError("already registered " + n)
            lock[n]=info
        args.lock.write_text(json.dumps(lock,sort_keys=True,indent=2)+"\n")
    if not lock:
        raise ValueError("empty lock")
    if not args.only_register:
        materialize(lock,args.destination)
