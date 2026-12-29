#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Select unsigned decimal fields from the guest's ordered aggregate snapshots."""
from hashlib import sha256
from pathlib import Path
import re
import struct

from surface import ROOT, digest, load_gz
from report_samples import BUILD, STAGES, collect

NOTES=Path("notes/counter-samples")
SEQ="fs/seq_file.c"
VS="lib/vsprintf.c"
MEM="fs/proc/meminfo.c"
CALLERS=(MEM,"fs/proc/stat.c","mm/vmstat.c")
NET="net/ipv4/proc.c"
PACK=struct.Struct("<QI36s")
NAMES=("vmstat","stat","memory","snmp","netstat")
SKIP={"Ip":{"Forwarding","DefaultTTL"},"Tcp":{"MaxConn"}}
GROUPS={"net/snmp":("Ip","Tcp","Udp","UdpLite"),"net/netstat":("TcpExt","IpExt")}


def source(root=ROOT):
    folder=root/NOTES
    release=load_gz(root/"config/release.json.gz")["files"]
    for name in (SEQ,VS,*CALLERS):
        if digest(folder/name)!=release[name][1]:
            raise ValueError("different Linux file "+name)
    mem=(folder/MEM).read_text()
    if 'seq_put_decimal_ull_width(m, s, num << (PAGE_SHIFT - 10), 8);' not in mem:
        raise ValueError("unrecognized memory formatting")
    # Include only the literal delimiters sent through show_val_kb().
    names=re.findall(r'show_val_kb\(m,\s*"([^"]+)"',mem)
    prefixes={p.split(":")[0]:p for p in names}
    if len(prefixes)!=len(names) or any(":" not in v for v in names):
        raise ValueError("ambiguous delimiter")
    return prefixes


def unsigned(s):
    if not re.fullmatch(r"0|[1-9][0-9]{0,19}",s) or int(s)>=2**64:
        raise ValueError("out of range counter")
    return int(s)


def network(path,lines):
    if len(lines)%2:
        raise ValueError("missing value row")
    seen=set()
    result=[]
    for header,values in zip(lines[::2],lines[1::2]):
        names=header.split()
        row=values.split()
        if (not names or not names[0].endswith(":") or len(row)!=len(names)
                or row[0]!=names[0] or len(set(names))!=len(names)):
            raise ValueError("misaligned network counters")
        family=names[0][:-1]
        if family not in GROUPS[path]:
            continue
        skip=SKIP.get(family,set())
        if family in seen or not skip.issubset(names):
            raise ValueError("unexpected field identity")
        seen.add(family)
        for label,x in zip(names[1:],row[1:]):
            if label not in skip:
                result.append((unsigned(x),0," "))
    if seen!=set(GROUPS[path]):
        raise ValueError("missing required network group")
    return result


def records(block,prefixes):
    vm=[]
    for entry in block["vmstat"]:
        label,x=entry.split()
        if label!="nr_unstable":  # fixed string in vmstat_show, outside conversion
            vm.append((unsigned(x),0," "))
    stats=[]
    if [s.split()[0] for s in block["stat"]]!=["cpu","cpu0","softirq"]:
        raise ValueError("unexpected CPU list")
    for s,delim,count in zip(block["stat"],("cpu  "," ","softirq "),(10,10,11)):
        values=s.split()[1:]
        if len(values)!=count:
            raise ValueError("unknown CPU layout")
        stats.extend((unsigned(x),0,delim if pos==0 else " ") for pos,x in enumerate(values))
    memory=[]
    seen=set()
    for row in block["meminfo"]:
        name=row.partition(":")[0]
        if name not in prefixes:
            continue
        s=prefixes[name]
        value=unsigned(row.split()[-2])
        if row!=s+f"{value:8d} kB" or name in seen:
            raise ValueError("unexpected meminfo bytes "+name)
        memory.append((value,8,s))
        seen.add(name)
    sets=dict(vmstat=vm,stat=stats,memory=memory,
              snmp=network("net/snmp",block["net/snmp"]),
              netstat=network("net/netstat",block["net/netstat"]))
    if any(not group for group in sets.values()):
        raise ValueError("empty counter group")
    return sets


def pack(fields):
    raw=bytearray()
    expected=bytearray()
    for n,width,delimiter in fields:
        text=delimiter.encode("ascii")
        if b"\0" in text or len(text)>35 or not 0<=width<=24 or not 0<=n<2**64:
            raise ValueError("invalid native harness request")
        raw.extend(PACK.pack(n,width,text))
        expected.extend(text)
        expected.extend(str(n).rjust(width).encode("ascii"))
    if not 0<len(fields)<=8192:
        raise ValueError("unexpected group size")
    return bytes(raw),bytes(expected)


def describe(fields):
    data,expected=pack(fields)
    n=len(fields)
    small=sum(v<10 for v,_,_ in fields)
    one=sum(len(p)==1 and w<=1 and v<10 for v,w,p in fields)
    return dict(count=n,small=small,fast=one,padded=sum(w>1 for _,w,_ in fields),
                digits=sum(len(str(v)) for v,_,_ in fields),
                bytes=len(expected),inputs=sha256(data).hexdigest(),
                expected=sha256(expected).hexdigest())


def split(name):
    if name.startswith("control/"):
        return "control"
    config,stage,group=name.split("/")
    if config=="base" and stage!="network" and group!="netstat":
        return "train"
    if config not in BUILD or stage not in STAGES or group not in NAMES:
        raise ValueError("unexpected group")
    return "reserved"


def cases(root=ROOT):
    prefixes=source(root)
    out={}
    for config in BUILD:
        samples=collect(config,root=root)
        for stage in STAGES:
            for label,rows in records(samples[stage],prefixes).items():
                out["/".join([config,stage,label])]=rows
    out["control/one"]=[(i%10,0," ") for i in range(200)]
    out["control/wide"]=[(1000000001+i*23456789,0," ") for i in range(200)]
    out["control/padded"]=[(i%10,8,"Bytes:          ") for i in range(200)]
    out["control/mixed"]=[((v if j%2 else v%10),0," ")
                          for j,v in enumerate(range(11991,12191))]
    return out
