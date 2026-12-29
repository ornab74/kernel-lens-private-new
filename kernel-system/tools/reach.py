#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Union counts for the same six recordings, without summing overlapping coverage.

A line is identified by its release path and source number. Branch slots and
compiler function instances are distinct in every translation unit. Each is
identified by ordered GCC records with its shape rechecked across recordings.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
from lines import unpack
from notes import PREFIX, NOTES, restore
from surface import ROOT, read, tag, save, digest, trial, load_gz

PANELS=("main","devices","startup","exporter","applications","postgres")
LOGS=("coverage/panel","hardware/io","hardware/boot","extended/exporter","extended/applications","extended/postgres")
DATA=("coverage","hardware/io","hardware/boot","extended/exporter","extended/applications","extended/postgres")
METRICS=("lines","branches","functions")
DEST=ROOT/"results/exposure"


def document(rel,directory):
    cmd=subprocess.run(["gcov","-b","-c","-j","-t",str(rel)],cwd=directory,capture_output=True,
                       env=dict(os.environ, LC_ALL="C"))
    if cmd.returncode or cmd.stderr:
        raise ValueError("gcov failed for "+str(rel)+": "+cmd.stderr.decode(errors="replace")[:400])
    return json.loads(cmd.stdout)


def by_source(doc,src):
    """gcov can split a header at ../ spellings when its old directory is absent."""
    groups={}
    for file in doc["files"]:
        path=Path(file["file"])
        if not path.is_absolute():
            path=Path(doc["current_working_directory"])/path
        path=Path(os.path.normpath(path))
        if not path.is_relative_to(src):
            continue
        name=path.relative_to(src).as_posix()
        group=groups.setdefault(name,dict(functions=[],lines=[]))
        group["functions"].extend(file["functions"])
        group["lines"].extend(file["lines"])
    return groups


def order_of(group):
    """Retain only record identities. Never use any hit counts to resolve order."""
    result={}
    for table,label in (("functions","name"),("lines","function_name")):
        names=[row.get(label) for row in group[table]]
        if None in names or len(set(names))!=len(names):
            raise ValueError("a path alias lacks unique function identities")
        result[table]=names
    return result


def reorder(groups,order):
    for name,expected in order.items():
        if name not in groups:
            raise ValueError("missing header alias "+name)
        group=groups[name]
        current=order_of(group)
        if current.keys()!=expected.keys():
            raise ValueError("different alias record kinds")
        for table,names in current.items():
            want=expected[table]
            if sorted(names)!=sorted(want):
                raise ValueError("different alias identities for "+name)
            by_name=dict(zip(names,group[table]))
            group[table]=[by_name[k] for k in want]


def path_order(folder,rels,src,capture):
    """Recognize dual spellings in GCC notes. The final shape hash is unchanged."""
    from reproduce import profile_paths
    aliases=profile_paths(folder,(str(p) for p in rels),str(src))
    targets=defaultdict(set)
    for row in aliases:
        if row["trace"] and ".." in Path(row["spelling"]).parts:
            targets[str(Path(row["unit"]).with_suffix(".gcda"))].add(row["path"])
    path=DEST/"alias-order.json"
    if capture and not path.exists():
        groups={}
        for key,names in targets.items():
            files=by_source(document(key,folder),src)
            groups[key]={n:order_of(files[n]) for n in sorted(names)}
        save(path,dict(notes=digest(NOTES),orders=groups))
    if not path.is_file() and not targets:
        return {}
    data=read(path)
    if (data["notes"]!=digest(NOTES) or
            {k:set(v) for k,v in data["orders"].items()}!=dict(targets)):
        raise ValueError("different source aliases in the coverage notes")
    return data["orders"]


def indexed(rel,directory,src,order=None):
    doc=document(rel,directory)
    shape=[]
    result={}
    groups=by_source(doc,src)
    reorder(groups,order or {})
    for name,file in groups.items():
        lines,edges,functions=result.setdefault(name,({},bytearray(),bytearray()))
        items=[]
        for f in file["functions"]:
            items.append([0,f["name"],f["start_line"],f["start_column"],f["end_line"],f["end_column"],f["blocks"]])
            functions.append(int(f["execution_count"]>0))
        for row in file["lines"]:
            number=int(row["line_number"])
            if number<1:
                continue
            lines[number]=lines.get(number,0)|int(row["count"]>0)
            branches=[]
            for b in row["branches"]:
                branches.append([b["source_block_id"],b["destination_block_id"],b["throw"],b["fallthrough"]])
                edges.append(int(b["count"]>0))
            items.append([1,number,row.get("function_name"),row.get("block_ids"),branches])
        shape.append((name,items))
    return result,tag([str(rel),doc["format_version"],doc["gcc_version"],shape])


def one(job):
    rel,dirs,src,order=job
    result=None
    shape=None
    for i,folder in enumerate(dirs):
        panel,h=indexed(rel,folder,src,order)
        if result is None:
            result=panel
            shape=h
            continue
        if h!=shape:
            raise ValueError("branch order or function identity differs in "+str(rel))
        for f,(lines,edges,functions) in panel.items():
            a,b,c=result[f]
            for number,v in lines.items():
                a[number]|=v<<i
            for source,dest in [(edges,b),(functions,c)]:
                if len(source)!=len(dest):
                    raise ValueError("different dimensions")
                for j,v in enumerate(source):
                    dest[j]|=v<<i
    return shape,result


def columns(counts):
    covered=sum(v for k,v in counts.items() if k)
    result=dict(measurable=sum(counts.values()),union=covered)
    for i,name in enumerate(PANELS):
        bit=1<<i
        result[name]=sum(v for k,v in counts.items() if k&bit)
        result["new_"+name]=sum(v for k,v in counts.items() if k&((bit<<1)-1)==bit)
    if sum(result["new_"+p] for p in PANELS)!=covered:
        raise ValueError("attribution mismatch")
    return result


def table(path,rows,record):
    text=io.StringIO(newline="")
    csvout=csv.DictWriter(text,fieldnames=list(rows[0]))
    csvout.writeheader()
    csvout.writerows(rows)
    data=text.getvalue().encode()
    if record and not path.exists():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
    if data!=path.read_bytes():
        raise ValueError("different coverage table "+path.name)


def inputs():
    trials=[trial(ROOT,"coverage",p,"coverage") for p in LOGS]
    results=[read(ROOT/"results"/p/"coverage-summary.json") for p in DATA]
    if len({t["image"] for t in trials})!=1:
        raise ValueError("different instrumentation images")
    for t,s in zip(trials,results):
        if (t["image"]!=s["image"] or t["artifacts"]["coverage.tar.gz"]!=s["input"] or
                t["gcda"]!=s["translation_units"]):
            raise ValueError("recording mismatch")
    return trials,results


def check_previous(current,prior,first,latest):
    """Dropping the last panel must reproduce the earlier recording union."""
    width=len(prior["labels"])
    if width+1!=len(current["labels"]):
        raise ValueError("wrong number of prior coverage columns")
    for k in ("units","files","image","notes","shape"):
        if current[k]!=prior[k]:
            raise ValueError("different denominator or compiler identity "+k)
    for k in ("labels","products","inputs"):
        if current[k][:-1]!=prior[k]:
            raise ValueError("earlier coverage recording changed")
    label=current["labels"][-1]
    for metric in METRICS:
        collapse=Counter()
        for mask,count in current["masks"][metric].items():
            collapse[int(mask)&((1<<width)-1)]+=count
        if collapse!=Counter({int(k):v for k,v in prior["masks"][metric].items()}):
            raise ValueError("different shared exposure "+metric)
    for name in ("files.csv","subsystems.csv"):
        if prior["tables"][name]!=digest(first/name):
            raise ValueError("changed prior coverage table")
        with (first/name).open() as a,(latest/name).open() as b:
            for old,new in zip(csv.DictReader(a),csv.DictReader(b),strict=True):
                if (any(new[k]!=v for k,v in old.items() if k!="union") or
                    int(new["union"])!=int(old["union"])+int(new["new_"+label])):
                    raise ValueError("changed earlier per-file coverage "+name)


def verify():
    root=DEST
    x=read(root/"summary.json")
    trials,results=inputs()
    if (x["image"]!=trials[0]["image"] or x["labels"]!=list(PANELS) or
            x["inputs"]!=[tag(t) for t in trials] or x["notes"]!=digest(NOTES) or
            x["products"]!=[tag(s) for s in results]):
        raise ValueError("different panel inputs")
    for p,d in x["tables"].items():
        if Path(p).name!=p or digest(root/p)!=d:
            raise ValueError("different exposure table")
    for k in METRICS:
        counts={int(m):v for m,v in x["masks"][k].items()}
        if columns(counts)!=x["total"][k]:
            raise ValueError("inconsistent coverage totals")
    earlier=ROOT/"analysis/exposure-five"
    if (earlier/"summary.json").is_file():
        check_previous(x,read(earlier/"summary.json"),earlier,root)
    return x


def summarize(dirs,rels,src,workers,trials,results,record=False):
    units=[]
    lines=defaultdict(dict)
    counts=defaultdict(lambda: [Counter(),Counter(),Counter()])
    with ThreadPoolExecutor(workers) as pool:
        orders=path_order(dirs[0],rels,src,record)
        jobs=((r,dirs,src,orders.get(str(r))) for r in rels)
        for i,(shape,group) in enumerate(pool.map(one,jobs),1):
            units.append(shape)
            for path,(hits,edges,functions) in group.items():
                file=lines[path]
                for n,m in hits.items():
                    file[n]=file.get(n,0)|m
                counts[path][1].update(edges)
                counts[path][2].update(functions)
            if not i%250:
                print("Merged",i,"of",len(rels),"compiler units",flush=True)
    release=load_gz(ROOT/"config/release.json.gz")["files"]
    for name,hits in lines.items():
        if name not in release:
            raise ValueError("nonrelease input")
        counts[name][0].update(hits.values())
    del lines
    # Check each release path against the independently derived gcov tables.
    for label,folder in zip(PANELS,DATA):
        with (ROOT/"results"/folder/"line-coverage.csv").open() as handle:
            individual={r["path"]:r for r in csv.DictReader(handle)}
        if set(individual)!=set(counts):
            raise ValueError("inconsistent file set")
        for name,r in individual.items():
            for i,den,num in [(0,"measurable_lines","hit_lines"),(1,"branch_edges","hit_edges")]:
                x=columns(counts[name][i])
                if x["measurable"]!=int(r[den]) or x[label]!=int(r[num]):
                    raise ValueError("count mismatch in "+name)
    files=[]
    areas=defaultdict(lambda:[Counter(),Counter(),Counter()])
    all_counts=[Counter(),Counter(),Counter()]
    for p in sorted(counts):
        area=p.split("/",1)[0]
        for j,kind in enumerate(METRICS):
            values=counts[p][j]
            files.append(dict(path=p,metric=kind,**columns(values)))
            areas[area][j].update(values)
            all_counts[j].update(values)
    regions=[dict(subsystem=name,metric=kind,**columns(a[j]))
             for name,a in sorted(areas.items()) for j,kind in enumerate(METRICS)]
    masks={n:{str(k):v for k,v in sorted(a.items())} for n,a in zip(METRICS,all_counts)}
    total={n:columns(a) for n,a in zip(METRICS,all_counts)}
    files_hit=sum(any(k for k in a[0]) for a in counts.values())
    tables={"files.csv":files,"subsystems.csv":regions}
    for path,rows in tables.items():
        table(DEST/path,rows,record)
    summary=dict(image=trials[0]["image"],labels=list(PANELS),inputs=[tag(t) for t in trials],
                 products=[tag(s) for s in results],notes=digest(NOTES),units=len(rels),shape=tag(units),
                 files=len(counts),files_hit=files_hit,total=total,masks=masks,
                 tables={n:digest(DEST/n) for n in tables})
    if record:
        save(DEST/"summary.json",summary)
    original=verify()
    if original!=summary:
        fields=[k for k in sorted(summary.keys() | original.keys()) if original.get(k)!=summary.get(k)]
        raise ValueError("different merged exposure in "+", ".join(fields))
    print("Verified",files_hit,"files reached out of",len(counts),total,flush=True)
    return summary


def replay(workers=2,record=False):
    trials,results=inputs()
    with tempfile.TemporaryDirectory() as name:
        work=Path(name)
        obj=work/"notes"
        restore(obj)
        dirs=[work/k for k in PANELS]
        rels=None
        for folder,log in zip(dirs,LOGS):
            objects=sorted(unpack(ROOT/"logs"/log/"coverage.tar.gz",obj,folder))
            if rels is not None and rels!=objects:
                raise ValueError("different compiler units")
            rels=objects
        return summarize(dirs,rels,Path(PREFIX.read_text().strip()),workers,trials,results,record)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--collect",action="store_true")
    p.add_argument("--fast",action="store_true")
    p.add_argument("-j",type=int,default=2)
    args=p.parse_args()
    if args.fast:
        print(verify()["total"])
    else:
        replay(args.j,args.collect)
