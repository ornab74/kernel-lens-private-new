#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Write a checked, locally readable release ZIP and optionally a debug archive."""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import stat
import subprocess as sp
import tarfile
import tempfile
import zipfile
from library import accepted, NAME
from surface import ROOT, read, digest
from learn import ledger

PREFIX = "kernel-system/"
SUMS = "SHA256SUMS"
TOOLS = {"tools/feedback-cc","tools/replay-cc", "tools/locality-cc", "tools/run-lab.sh", "tools/configure.sh"}
STAMP = (2026, 12, 24, 0, 0, 0)  # KBUILD_BUILD_TIMESTAMP


def inventory(root):
    records = {}
    for path in sorted(root.rglob("*")):
        key = path.relative_to(root).as_posix()
        if key == SUMS or "__pycache__" in path.parts or key.endswith(".pyc"):
            continue
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError("non-regular entry " + key)
        if path.is_dir():
            continue
        if any(c in key for c in "\r\n\\") or path.suffix in (".raw", ".tmp", ".partial"):
            raise ValueError("unexpected work file " + key)
        records[key] = digest(path)
    return records


def check_zip(file, expected):
    names = [NAME] + [k for k in sorted(expected) if k != NAME]
    with zipfile.ZipFile(file) as source:
        entries = source.infolist()
        if [z.filename for z in entries] != [PREFIX+n for n in names]:
            raise ValueError("archive path mismatch")
        first = entries[0]
        if first.header_offset or first.compress_type or first.flag_bits & 8:
            raise ValueError("the release must be directly readable")
        for item, name in zip(entries, names):
            with source.open(item) as data:
                if hashlib.file_digest(data,"sha256").hexdigest() != expected[name]:
                    raise ValueError("archive mismatch for " + name)
    print("ZIP read back and verified", len(names), "entries", flush=True)


def pack(root, output, items):
    if accepted(root/NAME, root) != "gz":
        raise ValueError("need the indexed release archive")
    if output.exists() or root in output.resolve().parents:
        raise ValueError("choose a new destination outside this lab")
    content = "".join(f"{items[k]}  {k}\n" for k in sorted(items))
    (root/SUMS).write_text(content, encoding="utf-8")
    expected = {**items, SUMS:digest(root/SUMS)}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        bundle = Path(tmp)/"release.zip"
        with zipfile.ZipFile(bundle,"x") as dst:
            for name in [NAME] + [k for k in sorted(expected) if k != NAME]:
                entry = zipfile.ZipInfo(PREFIX+name,STAMP)
                entry.file_size = (root/name).stat().st_size
                entry.create_system = 3
                mode = 0o755 if name in TOOLS or name.endswith((".py",".sh")) or name=="ask.js" else 0o644
                entry.external_attr = (stat.S_IFREG | mode) << 16
                entry.compress_type = (zipfile.ZIP_STORED if name.endswith((".gz",".xz",".zst","bzImage"))
                                       else zipfile.ZIP_DEFLATED)
                with (root/name).open("rb") as f, dst.open(entry,"w") as z:
                    shutil.copyfileobj(f,z,2**20)
        check_zip(bundle,expected)
        os.link(bundle,output)
    return digest(output)


def debug_pack(root, images, output, keys):
    expected = {"images/"+n:read(root/"builds"/n/"build.json")["elf"] for n in keys}
    if output.exists() or root in output.resolve().parents:
        raise ValueError("choose a new destination outside this lab")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        bundle = Path(tmp)/"debug.tar.zst"
        with sp.Popen(["zstd","-q","-T2","--long=28","-8","-o",bundle],stdin=sp.PIPE) as proc:
            with tarfile.open(fileobj=proc.stdin,mode="w|",bufsize=2**20) as tar:
                for path,sha in expected.items():
                    orig = images/Path(path).name
                    if orig.is_symlink() or digest(orig)!=sha:
                        raise ValueError("debug input mismatch "+path)
                    info=tarfile.TarInfo(path)
                    info.size=orig.stat().st_size
                    info.mode=0o644
                    with orig.open("rb") as f:
                        tar.addfile(info,f)
            proc.stdin.close()
            if proc.wait():
                raise ValueError("debug compression failed")
        with sp.Popen(["zstd","-qdc","--long=28",bundle],stdout=sp.PIPE) as proc:
            with tarfile.open(fileobj=proc.stdout,mode="r|",bufsize=2**20) as tar:
                for member in tar:
                    if not member.isfile() or member.name not in expected:
                        raise ValueError("unexpected debug entry")
                    with tar.extractfile(member) as f:
                        if hashlib.file_digest(f,"sha256").hexdigest()!=expected.pop(member.name):
                            raise ValueError("debug archive mismatch")
            while proc.stdout.read(2**20):
                pass
            if proc.wait() or expected:
                raise ValueError("debug archive incomplete")
        os.link(bundle,output)
    print("Debug archive read back and verified",len(keys),"files",flush=True)
    return digest(output)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("out",type=Path)
    p.add_argument("--debug",type=Path,help="input folder with matching ELF files named by build ID")
    args=p.parse_args()
    rows=ledger(ROOT)
    ids=[r["build"] for r in rows]
    if set(ids)!={p.name for p in (ROOT/"builds").iterdir() if p.is_dir()}:
        raise ValueError("cannot publish unregistered builds")
    required=["README.md","REPORT.md","METHODS.md","Kernel-Lens-Systems.html",NAME]
    if any(not (ROOT/k).is_file() for k in required):
        raise ValueError("incomplete distribution")
    checks={}
    output=args.out/"Kernel-Lens-Systems-complete.zip"
    checks[output.name]=pack(ROOT,output,inventory(ROOT))
    if args.debug:
        debug=args.out/"kernel-debug.tar.zst"
        checks[debug.name]=debug_pack(ROOT,args.debug,debug,ids)
    (args.out/"bundle-sha256.txt").write_text("".join(h+"  "+k+"\n" for k,h in checks.items()))
    for k,h in checks.items():
        print(h,k,(args.out/k).stat().st_size,flush=True)


if __name__=="__main__":
    main()
