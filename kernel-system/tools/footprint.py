#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Path-level evidence across all registered builds. Keep layers independent."""
from collections import defaultdict,Counter
import csv
import gzip
import io
from provenance import load_gz, write_gz
from surface import ROOT, read, digest, tag

LAYERS=("input","compiled","mapped","profiled","edited")


def active_paths(raw):
    """At least one uniquely located function seen above its own control."""
    counts=raw["counts"]
    background=counts["noop"]
    return {raw["loc"][name][0] for job,row in counts.items() if job!="noop"
            for name,n in row.items() if name in raw["loc"] and n>background.get(name,0)}


def area(path):
    parts=path.split("/")
    if len(parts)==1:
        return "(root)"
    return "/".join(parts[:2]) if parts[0]=="arch" and len(parts)>2 else parts[0]


def union_totals(files,matrix,x86mask,armmask,lines,rvmask=0):
    stats=defaultdict(Counter)
    for path in files:
        state=matrix.get(path,(0,)*len(LAYERS))
        values=dict(paths=1,**{name:int(value!=0) for name,value in zip(LAYERS,state)})
        x86,arm=bool(state[1]&x86mask),bool(state[1]&armmask)
        rv=bool(state[1]&rvmask)
        values.update(x86_only=int(x86 and not arm and not rv),arm_only=int(arm and not x86 and not rv),
                      rv_only=int(rv and not x86 and not arm),both=int(arm and x86 and not rv),
                      x86_rv=int(x86 and rv and not arm),arm_rv=int(arm and rv and not x86),
                      all_three=int(arm and x86 and rv),
                      measurable=int(path in lines),line_hit=int(lines.get(path,0)>0),
                      code_suffix=int(path.rsplit(".",1)[-1].lower() in {"s","h","c","rs"}),
                      any_activity=int(bool(state[3]) or lines.get(path,0)>0))
        stats[area(path)].update(values)
        stats["*"].update(values)
    if stats["*"]["compiled"]!=sum(stats["*"][k] for k in ("x86_only","arm_only","both","rv_only","x86_rv","arm_rv","all_three")):
        raise ValueError("unclassified primary input")
    return [dict(group=k,**v) for k,v in sorted(stats.items(),key=lambda row:(row[0]!="*",row[0]))]


def compute(rows,root=ROOT):
    release=load_gz(root/"config/release.json.gz")
    valid={p for p,rec in release["files"].items() if rec[0]!="link"}
    by_path=defaultdict(lambda:[0]*len(LAYERS))
    from common_sources import Agreement
    agreement=Agreement()
    refs=[r["build"] for r in rows]
    x86=arm=rv=graphs=profiles=0
    cache={}
    checks=[]
    for i,item in enumerate(rows):
        k,bit=item["build"],1<<i
        meta=read(root/"builds"/k/"build.json")
        if item["update"]["index"]!=meta["index_hash"] or item["update"]["image"]!=meta["image"]:
            raise ValueError("different evidence for "+k)
        idx=load_gz(root/"builds"/k/"index.json.gz")
        if tag(idx)!=meta["index_hash"]:
            raise ValueError("different compiler inventory")
        agreement.add(k,meta,idx)
        if meta.get("arch","x86_64")=="x86_64":
            x86|=bit
        elif meta["arch"]=="arm64":
            arm|=bit
        elif meta["arch"]=="riscv64":
            rv|=bit
        else:
            raise ValueError("unsupported architecture")
        inputs=set()
        graph=root/"dependencies"/(k+".json")
        if graph.exists():
            manifest=read(graph)
            SHA=manifest["graph"]
            if manifest["index"]!=meta["index_hash"] or manifest["image"]!=meta["image"]:
                raise ValueError("wrong Kbuild inventory")
            if SHA not in cache:
                g=load_gz(root/"dependencies"/(SHA+".json.gz"))
                if tag(g)!=SHA:
                    raise ValueError("wrong Kbuild graph")
                cache[SHA]=set(g["paths"])
            inputs=cache[SHA]
            graphs|=bit
        obs=set()
        profile=root/"results"/k/"fields.json.gz"
        if profile.exists():
            obs=active_paths(load_gz(profile))
            profiles|=bit
        units=set(idx["compiled"].values())&valid
        labels={s[1] for s in idx["symbols"] if s[1] in valid}
        edits=set(meta["changed"])
        if (graphs&bit and units-inputs) or (obs&valid)-labels or edits-valid:
            raise ValueError("inconsistent evidence for "+k)
        for j,paths in enumerate((inputs,units,labels,obs,edits)):
            for path in paths&valid:
                by_path[path][j]|=bit
        checks.append([k,digest(graph) if graph.exists() else None,digest(profile) if profile.exists() else None])
    lines={}
    panel=root/"results/exposure/files.csv"
    if panel.exists() and "coverage" in refs:
        if digest(panel)!=read(panel.parent/"summary.json")["tables"]["files.csv"]:
            raise ValueError("coverage table changed")
        with panel.open() as handle:
            for row in csv.DictReader(handle):
                if row["metric"]=="lines" and row["path"] in valid:
                    lines[row["path"]]=int(row["union"])
    groups=union_totals(valid,by_path,x86,arm,lines,rv)
    payload=dict(ledger=rows[-1]["hash"],source=release["sha256"],inputs=tag(checks),
                 keys=refs,layers=list(LAYERS),graphs=graphs,profiles=profiles,x86=x86,arm=arm,rv=rv,
                 groups=groups,files=dict(by_path))
    buf=io.StringIO(newline="")
    writer=csv.writer(buf,lineterminator="\n")
    writer.writerow(["path","sha256_release",*LAYERS,"x86_union_hit_lines"])
    lookup={0:""}
    def as_names(bits):
        if bits not in lookup:
            lookup[bits]=" ".join(k for i,k in enumerate(refs) if bits&(1<<i))
        return lookup[bits]
    for name in sorted(valid):
        writer.writerow([name,release["files"][name][1],
                         *map(as_names,by_path.get(name,(0,)*len(LAYERS))),lines.get(name,"")])
    payload["agreement"],table=agreement.results()
    return payload,buf.getvalue().encode(),table


def review(rows,root=ROOT,check=False):
    obj,data,shared=compute(rows,root)
    census=root/"results/shared-source.csv.gz"
    index=root/"results/tree.json.gz"
    table=root/"results/release-files.csv.gz"
    if check:
        if (obj!=load_gz(index) or data!=gzip.decompress(table.read_bytes())
                or shared!=gzip.decompress(census.read_bytes())):
            raise ValueError("different release footprint")
    else:
        write_gz(index,obj)
        # Keep exported snapshots unchanged if the last CSV was hard-linked.
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory(dir=census.parent) as folder:
            staged=Path(folder)/census.name
            staged.write_bytes(gzip.compress(shared,compresslevel=4,mtime=0))
            staged.replace(census)
        table.write_bytes(gzip.compress(data,compresslevel=4,mtime=0))
    return obj["groups"]


if __name__=="__main__":
    from learn import ledger
    print(review(ledger(ROOT))[0])
