#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Ask Kbuild for preprocessor output when a module's primary C text is inconclusive.

Use only named modules from the two verified lab builds. Selection receives
ELF names, sizes and bindings, Kbuild membership and C tokens. The DWARF
file and line for each symbol are opened separately to score the answers.
"""
from collections import Counter,defaultdict
from pathlib import Path
from hashlib import sha256
import io
import os
import posixpath
import re
import subprocess
import tarfile
import tempfile

from surface import ROOT,read,load_gz,tag,digest,save
from provenance import RELEASE,write_gz
from components_map import path as mod_path,norm
from neighbors import sections,stem
from localizer import COMMENT,lexical
from verify import stream

TRAIN="broadbase"
TEST="armplus"
CONFIG={TRAIN:"broad.config",TEST:"armplus.config"}
FOLDER=Path("analysis/source-probes")
TRAINING=192
BUDGET=32
C_FILE=re.compile(r"[A-Za-z0-9][A-Za-z0-9./_+-]*\.c$")
TOKEN=re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*$")
MARKER=re.compile(rb'(?m)^#[ \t]+([0-9]+)[ \t]+"([^"\r\n]+)"[^\n]*\n')
FEATURES=["constant","unresolved_count","unresolved_fraction","module_functions","c_includes",
          "trace_file","trace_names","aliases","generated_pairs","local","clones","short_functions",
          "references_only","no_token","long_names","shared_prefix","lowercase_driver_macro","source_size"]


def unit(p):
    if not C_FILE.fullmatch(p) or ".." in p.split("/") or posixpath.normpath(p)!=p:
        raise ValueError("expected a relative primary C file")
    return p[:-2]+".i"


def directory(k,root=ROOT):
    if k not in CONFIG:
        raise ValueError("not a probe build")
    return root/FOLDER/k


def earlier_modules(entries,root,k):
    previous=set()
    for entry in entries:
        key=entry["build"]
        if key==k:
            return previous,entry
        previous.update(read(root/"builds"/key/"build.json")["modules"])
    raise ValueError("register "+k+" first")


def eligible(root,k,entry,seen):
    folder=root/"builds"/k
    meta=read(folder/"build.json")
    header=read(root/"dependencies"/(k+".json"))
    m=load_gz(mod_path(root,k))
    if (m["key"]!=k or m["lists"]!=tag(m["parts"]) or m["modules"]!=tag(meta["modules"])
          or m["graph"]!=header["graph"] or m["index"]!=entry["update"]["index"]
          or m["image"]!=entry["update"]["image"] or meta["image"]!=m["image"]
          or meta["config"]!=digest(root/"config"/CONFIG[k]) or meta["changed"]
          or set(m["parts"])!=set(meta["modules"])):
        raise ValueError("different Kbuild membership or source version")
    graph=load_gz(root/"dependencies"/(m["graph"]+".json.gz"))
    if tag(graph)!=m["graph"]:
        raise ValueError("different Kbuild graph")
    objects={norm(name):(i,s) for i,(name,s) in enumerate(zip(graph["objects"],graph["sources"],strict=True))}
    retained={}
    for module,parts in sorted(m["parts"].items()):
        names=parts.split()
        if module in seen or len(names)!=1:
            continue
        obj=norm(names[0])
        if obj not in objects:
            continue
        i,src=objects[obj]
        if (not C_FILE.fullmatch(src) or src[:-2]+".o"!=obj or src not in graph["paths"]
                or i not in graph["readers"][graph["paths"][src]]):
            continue
        unit(src)
        retained[module]=(i,src,meta["modules"][module]["sha256"])
    counts=Counter(v[1] for v in retained.values())
    retained={k:v for k,v in retained.items() if counts[v[1]]==1}
    return retained,graph


def names_for(artifact,sha):
    # objdump -tw reads the ELF symbol table without resolving any source line.
    rows=[r for block in sections(artifact,sha,{}) for r in block]
    multiplicity=Counter(r[0] for r in rows)
    return {n:(size,binding) for n,size,binding,_ in rows
            if multiplicity[n]==1 and TOKEN.fullmatch(stem(n))}


def describe(src,raw,symbols):
    if not symbols:
        return None
    info=lexical(raw)
    unanchored={n:v for n,v in symbols.items() if not (info.get(stem(n),(0,))[0]&8)}
    if not unanchored:
        return None
    count=len(unanchored)
    keys=[stem(n) for n in unanchored]
    div=lambda x:round(x/count,7)
    primary=COMMENT.sub(lambda m:b" "*len(m[0]),raw)
    includes=len(re.findall(rb'(?m)^\s*#\s*include\s*[<"][^>"\n]+\.c[>"]',raw))
    trace=bool(re.search(rb'CREATE_TRACE_POINTS|#\s*include\s*["<][^"\n>]*trace',primary))
    trace_count=sum(n.startswith(("perf_trace_","trace_event_","__traceiter_","__bpf_trace_","trace_raw_output_")) for n in keys)
    aliases=sum(n in ("init_module","cleanup_module") for n in keys)
    repeats=sum(n.endswith(("_probe","_init","_exit","_remove")) for n in keys)
    prefix=Counter(n.lstrip("_").split("_",1)[0] for n in keys)
    log=lambda n:round((1+n).bit_length()/10,7)
    x=[1,log(count),round(count/len(symbols),7),log(len(symbols)),min(includes,4)/4,int(trace),
       div(trace_count),div(aliases),div(repeats),div(sum(b=="l" for s,b in unanchored.values())),
       div(sum(n!=stem(n) for n in unanchored)),div(sum(s<64 for s,b in unanchored.values())),
       div(sum(n in info and not info[n][0]&4 for n in keys)),div(sum(n not in info for n in keys)),
       div(sum(len(n)>=22 for n in keys)),div(max(prefix.values())),
       int(bool(re.search(rb"\bmodule_[a-z_]*driver\s*\(",primary))),round(log(len(raw))/2,7)]
    if len(x)!=len(FEATURES):
        raise ValueError("probe feature width changed")
    return dict(path=src,names=sorted(unanchored),unresolved=count,total=len(symbols),
                features=x,source=sha256(raw).hexdigest(),symbols=tag(symbols))


def candidates(entries,key,root=ROOT,source=None,archive=None):
    earlier,entry=earlier_modules(entries,root,key)
    modules,graph=eligible(root,key,entry,earlier)
    del graph
    release=load_gz(root/"config/release.json.gz")["files"]
    wanted={p for i,p,h in modules.values()}
    found=stream(archive or root/(RELEASE+".tar.gz"),wanted) if not source else {}
    rows={}
    print("Single-object candidates",key,len(modules),flush=True)
    for idx,(m,(i,p,h)) in enumerate(sorted(modules.items())):
        data=(source/p).read_bytes() if source else found[p]
        if sha256(data).hexdigest()!=release[p][1]:
            raise ValueError("source outside release "+p)
        names=names_for(root/"builds"/key/"modules"/m,h)
        row=describe(p,data,names)
        if row:
            rows[m]=dict(**row,object_index=i,module_digest=h)
        if (idx+1)%1000==0:
            print("ELFs read",idx+1,flush=True)
    if len(rows)<BUDGET:
        raise ValueError("too few fresh modules")
    return dict(build=key,ledger=entry["hash"],features=FEATURES,units=len(modules),rows=rows)


def write_pool(data,root=ROOT,check=False):
    dst=directory(data["build"],root)/"candidates.json.gz"
    if not check and not dst.exists():
        dst.parent.mkdir(parents=True,exist_ok=True)
        write_gz(dst,data)
    if load_gz(dst)!=data:
        raise ValueError("different blind features")
    print(data["build"],len(data["rows"]),"modules with unmatched symbols",tag(data),flush=True)


def tie(name):
    return sha256(("kernel-lens-source-probe-v1/"+name).encode()).hexdigest()


def pilot(rows):
    hashes={k:tie(k) for k in rows}
    half=TRAINING//3
    highest=sorted(rows,key=lambda k:(-rows[k]["unresolved"],hashes[k]))[:half]
    diverse=sorted(set(rows)-set(highest),
                   key=lambda k:(-sum(rows[k]["features"][4:7]),hashes[k]))[:half]
    sample=sorted(set(rows)-set(highest)-set(diverse),key=hashes.get)[:TRAINING-len(highest)-len(diverse)]
    result=highest+diverse+sample
    if len(set(result))!=TRAINING:
        raise ValueError("need the full calibration sample")
    return result


def read_records(root,key):
    return load_gz(directory(key,root)/"candidates.json.gz")


def build_targets(rows,selected):
    paths=[unit(rows[m]["path"]) for m in selected]
    if not selected or len(set(paths))!=len(selected):
        raise ValueError("repeated or missing compiler probe")
    return paths


def collect(root,key,source,work,chosen,jobs):
    source=source.resolve()
    work=work.resolve()
    if jobs<1 or jobs>16:
        raise ValueError("use 1 to 16 compiler jobs")
    folder=directory(key,root)
    records=read_records(root,key)
    rows=records["rows"]
    items=build_targets(rows,chosen)
    cfg=root/"config"/CONFIG[key]
    arch="arm64" if key==TEST else "x86_64"
    flags=["ARCH="+arch,"KCFLAGS=-g1"]+(["CROSS_COMPILE=aarch64-linux-gnu-"] if key==TEST else [])
    if digest(cfg)!=read(root/"builds"/key/"build.json")["config"]:
        raise ValueError("different compiler configuration")
    save(folder/"selected.json",dict(features=tag(records),selected=chosen,flags=flags,targets=items,config=digest(cfg)))
    work.mkdir(parents=True,exist_ok=False)
    (work/".config").write_bytes(cfg.read_bytes())
    out=work/"expansions.tar.zst"
    command=["make","-C",source,"O="+str(work),"-j"+str(jobs),*flags]
    units=[]
    # Share a compression window across related headers. Limit temporary
    # compiler outputs to sixteen files at a time. No executable is run.
    with (work/"build.log").open("xb") as log, out.open("xb") as f:
        with subprocess.Popen(["zstd","-q","-c","-T1","-5","--long=27"],stdin=subprocess.PIPE,stdout=f) as z:
            with tarfile.open(fileobj=z.stdin,mode="w|",bufsize=2**20) as tar:
                for start in range(0,len(items),16):
                    batch=items[start:start+16]
                    subprocess.run([*command,*batch],stdout=log,stderr=subprocess.STDOUT,check=True)
                    if digest(work/".config")!=digest(cfg):
                        raise ValueError("Kconfig resolution changed")
                    for rel in batch:
                        output=work/rel
                        if not output.resolve().is_relative_to(work):
                            raise ValueError("output escaped work folder")
                        raw=output.read_bytes()
                        if len(raw)>100*1024**2:
                            raise ValueError("oversized preprocessor unit")
                        entry=tarfile.TarInfo(rel)
                        entry.size=len(raw)
                        tar.addfile(entry,io.BytesIO(raw))
                        units.append(dict(target=rel,bytes=len(raw),sha256=sha256(raw).hexdigest()))
                        output.unlink()
                    print("Prepared",len(units),"of",len(items),"preprocessor probes",flush=True)
            z.stdin.close()
            if z.wait():
                raise ValueError("failed to package compiler evidence")
    import shutil
    for item in (out,work/"build.log"):
        target=folder/item.name
        if target.exists() and digest(target)!=digest(item):
            raise ValueError("different captured preprocessor evidence")
        if not target.exists():
            shutil.copyfile(item,target)
    proof=dict(source=str(source),archive=digest(out),units=units,log=digest(work/"build.log"),
               inputs=tag(read(folder/"selected.json")))
    save(folder/"receipt.json",proof)


def expands(root,key):
    base=directory(key,root)
    doc=read(base/"receipt.json")
    file=base/"expansions.tar.zst"
    lock=read(base/"selected.json")
    if (tag(lock)!=doc["inputs"] or doc["archive"]!=digest(file) or
            digest(base/"build.log")!=doc["log"] or lock["targets"]!=[r["target"] for r in doc["units"]]):
        raise ValueError("compiler evidence changed")
    with subprocess.Popen(["zstd","-qdc",file],stdout=subprocess.PIPE) as z:
        try:
            with tarfile.open(mode="r|",fileobj=z.stdout,bufsize=2**20) as tar:
                for mod,expected,item in zip(lock["selected"],doc["units"],tar,strict=True):
                    if (not item.isfile() or item.name!=expected["target"] or item.size!=expected["bytes"]
                            or item.size>100*1024**2):
                        raise ValueError("different preprocessor member")
                    raw=tar.extractfile(item).read()
                    if sha256(raw).hexdigest()!=expected["sha256"]:
                        raise ValueError("different preprocessor text")
                    yield mod,raw,doc["source"]
            if z.stdout.read().strip(b"\x00") or z.wait():
                raise ValueError("unexpected trailing data")
        finally:
            z.stdout.close()


if __name__=="__main__":
    import argparse
    from learn import ledger
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("key",choices=list(CONFIG))
    p.add_argument("steps",nargs="+",choices=("pool","collect","check"))
    p.add_argument("--source",type=Path)
    p.add_argument("--work",type=Path)
    p.add_argument("-j",type=int,default=2)
    a=p.parse_args()
    if "pool" in a.steps or "check" in a.steps:
        write_pool(candidates(ledger(ROOT),a.key,source=a.source),check="check" in a.steps)
    if "collect" in a.steps:
        if not a.source or not a.work:
            p.error("collect requires --source and a fresh --work directory")
        pool=read_records(ROOT,a.key)
        if a.key==TRAIN:
            selected=pilot(pool["rows"])
        else:
            from probe_fit import select
            selected=select(ROOT,pool,write=True)["union"]
        collect(ROOT,a.key,a.source,a.work,selected,a.j)
        print("Verified archive members",sum(1 for _ in expands(ROOT,a.key)),flush=True)
