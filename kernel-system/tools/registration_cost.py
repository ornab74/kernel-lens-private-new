# SPDX-License-Identifier: GPL-2.0-only
"""Bind timing samples to an exact, replayable prefix of the location learner."""
from statistics import median
from surface import digest,read,tag


def summarize(root,rows,record):
    n=record["n"]
    if type(n)!=int or not 1<n<=len(rows):
        raise ValueError("invalid registration prefix")
    last=rows[n-1]
    if (record["head"]!=last["hash"] or record["build"]!=last["build"]
            or record["method"]!=digest(root/"tools/pathbook.py")):
        raise ValueError("unrecognized registration timing context")
    reports=[read(root/"analysis/locations"/(r["build"]+".json")) for r in rows[:n]]
    if record["scores"]!=tag(reports):
        raise ValueError("registration scores changed")
    groups=record["groups"]
    if not groups or len(groups)%2:
        raise ValueError("incomplete registration timing pair")
    cpu={"restore":[],"full":[]}
    gains=[]
    for i,group in enumerate(groups):
        sequence=["restore","full"] if i%2==0 else ["full","restore"]
        if group["order"]!=sequence:
            raise ValueError("unbalanced registration timing order")
        for key in sequence:
            for field in ("cpu_ns","elapsed_ns"):
                value=group[key][field]
                if type(value)!=int or value<=0:
                    raise ValueError("invalid registration time")
            cpu[key].append(group[key]["cpu_ns"])
        gains.append(100*(1-cpu["restore"][-1]/cpu["full"][-1]))
    if record["cpu_savings_pct"]!=gains or record["median_cpu_savings_pct"]!=median(gains):
        raise ValueError("registration timing summary differs")
    return dict(n=n,build=last["build"],groups=len(groups),gains=gains,median=median(gains),
                restore=median(cpu["restore"])/1e9,full=median(cpu["full"])/1e9)


def review(root,rows):
    folder=root/"analysis/registration"
    if not folder.is_dir():
        return []
    results=[]
    for p in sorted(folder.glob("path-cost*.json")):
        row=summarize(root,rows,read(p))
        if p.name!=f"path-cost{row['n']}.json":
            raise ValueError("registration timing prefix does not match filename")
        results.append(dict(row,path=p.relative_to(root).as_posix()))
    return results
