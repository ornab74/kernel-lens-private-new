#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build two orders of the original, repeat and candidate decimal helpers."""
import hashlib
import platform
import runpy
import subprocess

from counter_rows import NOTES, SEQ, VS, NET, source, pack
from surface import ROOT, digest, read

NAMES=("original","control","digits","pairwrite")
ORDERS=("forward","reverse")
FLAGS=["-std=gnu11","-O2","-Wall","-Werror","-fno-strict-aliasing",
       "-fno-tree-vectorize","-fno-ipa-icf","-fno-toplevel-reorder","-no-pie","-fno-pie"]
SCHEDULE=((0,1,3,2),(1,2,0,3),(2,3,1,0),(3,0,2,1))
PREFIX="void seq_put_decimal_ull_width("
HARNESS="tests/counter-host.c"
CHECKS="tests/decimal_cases.py"


def hashed(data):
    return hashlib.sha256(data).hexdigest()


def material(root=ROOT):
    source(root)
    lib=runpy.run_path(str(root/CHECKS))
    body=lib["body"]
    original=(root/NOTES/SEQ).read_text()
    vs=(root/NOTES/VS).read_text()
    base=body(original,PREFIX)
    start=vs.index("static const u16 decpair")
    common=lib["HEADER"]+vs[start:vs.index("#elif BITS_PER_LONG == 32",start)]+"#endif\n"
    common+=body(vs,"int num_to_str(")
    for sig in ("static void seq_set_overflow(","int seq_write(","void seq_putc(","void __seq_puts("):
        common+=body(original,sig)
    common+="#define seq_puts __seq_puts\n"
    functions={"original":base,"control":base}
    stack=root/"builds/stack"
    for key,target in (("digits",root/"builds/digits/source"/SEQ),("pairwrite",root/NOTES/"pairwrite.c")):
        s=target.read_text()
        current=body(s,PREFIX)
        if current==base or original.replace(base,current)!=s:
            raise ValueError("formatting edit outside requested routine")
        functions[key]=current
    if digest(stack/"source"/SEQ)!=digest(root/"builds/digits/source"/SEQ):
        raise ValueError("digits and combined source disagree")
    if digest(stack/"source"/NET)!=read(stack/"build.json")["delta"][NET]:
        raise ValueError("different IPv4 formatting source")
    return common,functions


def program(order,root=ROOT):
    if order not in ORDERS:
        raise ValueError("unknown code order")
    c,functions=material(root)
    for key in (NAMES if order=="forward" else NAMES[::-1]):
        c+="\n__attribute__((noinline, noclone, aligned(64)))\n"
        c+=functions[key].replace("seq_put_decimal_ull_width",key,1)
    return (c+"\n"+(root/HARNESS).read_text()).encode()


def compare_patch(folder,root=ROOT):
    path=folder/SEQ
    path.parent.mkdir(parents=True,exist_ok=True)
    for k,f in (("digits",root/"builds/digits/source"/SEQ),("pairwrite",root/NOTES/"pairwrite.c")):
        path.write_bytes((root/NOTES/SEQ).read_bytes())
        subprocess.run(["patch","--batch","--forward","--fuzz=0","-s","-p1",
                        "-i",str((root/"patches"/(k+".patch")).resolve())],cwd=folder,check=True)
        if path.read_bytes()!=f.read_bytes():
            raise ValueError("patch mismatch for "+k)


def build(out,order,root=ROOT):
    if platform.system()!="Linux" or platform.machine()!="x86_64":
        raise ValueError("this test requires Linux x86-64")
    folder=out/order
    folder.mkdir(parents=True)
    code=program(order,root)
    (folder/"counter.c").write_bytes(code)
    subprocess.run(["gcc",*FLAGS,"counter.c","-o","measure"],cwd=folder,check=True)
    binary=folder/"measure"
    nm=subprocess.check_output(["nm","-Sn",binary],text=True)
    rows=[l.split() for l in nm.splitlines() if l.split()[-1] in NAMES]
    order_seen=[r[-1] for r in rows]
    sizes={r[-1]:int(r[1],16) for r in rows}
    if (tuple(order_seen)!=(NAMES if order=="forward" else NAMES[::-1])
          or len({r[0] for r in rows})!=4 or any(int(r[0],16)%64 for r in rows)
          or any(r[2]!="T" for r in rows) or sizes["original"]!=sizes["control"]):
        raise ValueError("unexpected compiler ordering or code folding")
    note=dict(code=hashed(code),binary=digest(binary),sizes=sizes,order=order_seen,
              compiler=subprocess.check_output(["gcc","--version"],text=True).splitlines()[0],
              target=subprocess.check_output(["gcc","-dumpmachine"],text=True).strip(),flags=FLAGS)
    return binary,note


def run(binary,case,start,calls,groups):
    raw,expected=pack(case)
    proc=subprocess.run([binary,str(start),str(calls),str(groups)],input=raw,capture_output=True,
                        check=True,timeout=600)
    if proc.stdout!=expected*(4+4*groups):
        raise ValueError("different formatted bytes")
    return dict(raw=proc.stderr.decode("ascii"),output=hashed(proc.stdout))


def parse(data,case,start,calls,groups):
    _,expected=pack(case)
    if data["output"]!=hashed(expected*(4+4*groups)):
        raise ValueError("incorrect output digest")
    rows=data["raw"].splitlines()
    if len(rows)!=groups*4:
        raise ValueError("incomplete matched series")
    n=len(case)
    trials=[]
    for pos,line in enumerate(rows):
        group,step,key,count,ns,evicted,switched=map(int,line.split())
        if (group!=pos//4 or step!=pos%4 or key!=SCHEDULE[(start+group)%4][step]
                or count!=((calls+n-1)//n)*n or min(ns,evicted+1,switched+1)<1):
            raise ValueError("unexpected timing block")
        if not step:
            trials.append({})
        trials[-1][NAMES[key]]=dict(calls=count,ns=ns,voluntary=evicted,involuntary=switched)
    return trials
