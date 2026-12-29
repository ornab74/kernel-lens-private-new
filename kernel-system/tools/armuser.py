# SPDX-License-Identifier: GPL-2.0-only
"""Populate the common guest with AArch64 or RISC-V ports, without executing them."""
from pathlib import Path
import re
import subprocess as sp

PORTS={"aarch64":(183,"ld-linux-aarch64.so.1"),"riscv64":(243,"ld-linux-riscv64-lp64d.so.1")}
missing=set()


def configure(arch):
    global ident,loader,triplet,lib
    ident,loader=PORTS[arch]
    triplet=arch+"-linux-gnu"
    lib="usr/lib/"+triplet
    missing.clear()


configure("aarch64")

def executable(root, add, files, dest):
    path = dest.lstrip("/")
    if path in files:
        return
    p = root / path
    if not p.is_file() or not p.resolve().is_relative_to(root):
        missing.add(path)
        return
    blob = p.read_bytes()
    if blob[:4]!=b"\x7fELF" or int.from_bytes(blob[18:20],"little") != ident:
        raise ValueError("wrong architecture "+path+" for "+triplet)
    add(path,blob,0o100755)
    raw = sp.check_output(["readelf","-d",p], text=True)
    for name in re.findall(r"\(NEEDED\).*?\[([^]]+)\]",raw):
        executable(root,add,files,lib + "/" + name)


def software(root, add, files):
    add("lib","usr/lib",0o120777)
    add("usr/lib/"+loader,triplet+"/"+loader,0o120777)
    executable(root,add,files,lib+"/"+loader)
    home = root / "usr/lib/python3.13"
    for p in sorted(home.rglob("*.py")):
        if not any(x in p.parts for x in ("test","tests","idlelib","turtledemo","venv")):
            add(p.relative_to(root),p.read_bytes())
    for p in sorted((home/"lib-dynload").glob("*.so")):
        if p.name.split(".")[0] not in ("_tkinter","_dbm","_gdbm","_curses","_curses_panel",
                                       "_uuid","_ctypes","_ctypes_test","_decimal","readline"):
            executable(root,add,files,str(p.relative_to(root)))
    for name in ("cc1","collect2"):
        executable(root,add,files,"usr/libexec/gcc/"+triplet+"/14/"+name)
    gcc = root / "usr/lib/gcc" / triplet / "14"
    for name in ("crtbeginS.o","crtendS.o","libgcc.a","libgcc_s.so","liblto_plugin.so"):
        p = gcc / name
        add(p.relative_to(root),p.read_bytes())
    for name in ("Scrt1.o","crti.o","crtn.o","libc_nonshared.a","libc.so"):
        p = root / lib / name
        add(p.relative_to(root),p.read_bytes())
    executable(root,add,files,lib+"/libgcc_s.so.1")
    includes = root/"usr/include"
    for p in includes.glob("*.h"):
        add(p.relative_to(root),p.read_bytes())
    for folder in [includes / sub for sub in (triplet, "linux", "asm-generic", "net", "netinet",
                                              "arpa","rpc")] + [gcc/"include"]:
        for p in folder.rglob("*.h"):
            if p.is_file() and p.resolve().is_relative_to(root):
                add(p.relative_to(root),p.read_bytes())
    if missing:
        raise ValueError("Missing dependencies " + str(sorted(missing)))
