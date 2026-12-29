#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check a mix exported from Workload Results against this lab's recorded pairs."""
import argparse
import json
import math
from itertools import product
from pathlib import Path
from statistics import median

PRIMARY=("standard","applications","exporter","postgres")
COLUMNS=["kernel_before","kernel_after","total_before","total_after"]
NOTE="Weighted guest instruction counts from earlier trials. No new execution."


def compute(data,panel,build,selections):
    """Reconstruct from saved counts. Never use exported percentages as inputs."""
    if (type(panel)!=str or type(build)!=str or panel not in data["panels"] or
            build not in data["panels"][panel]):
        raise ValueError("unknown comparison")
    if type(selections)!=dict or not selections:
        raise ValueError("at least one positive weight is required")
    ref=data["panels"][panel][build]
    names=PRIMARY if panel in PRIMARY else (panel,)
    if not set(selections)<=set(names) or ref.get("module"):
        raise ValueError("incompatible panels")
    columns=("build","reference","baseline","image","arch")
    identity={k:ref[k] for k in columns}
    used=set()
    jobs=units=0
    blocks=[]
    for name in names:
        if name not in selections:
            continue
        d=data["panels"].get(name,{}).get(build)
        if not d or d.get("module") or d["panel"]!=name or any(d[k]!=v for k,v in identity.items()):
            raise ValueError("different kernel pair")
        weights=selections[name]
        if type(weights)!=dict or not weights or not set(weights)<=set(d["jobs"]):
            raise ValueError("unknown or empty workload")
        if any(type(v)!=int or not 1<=v<=100 for v in weights.values()):
            raise ValueError("positive integer weights up to 100 required")
        jobs+=len(weights)
        units+=sum(weights.values())
        pairs=[]
        if d["pairs"]!=len(d["base"]) or d["pairs"]!=len(d["changes"]):
            raise ValueError("incomplete measured group")
        for i,(before,after) in enumerate(zip(d["base"],d["changes"],strict=True)):
            if before in used or after in used or before==after:
                raise ValueError("the same trial occurs twice")
            used.update((before,after))
            counts=[sum(w*d["jobs"][n][kind][side][i] for n,w in weights.items())
                    for kind in ("kernel","total") for side in ("before","after")]
            if not all(type(x)==int and 0<x<2**53 for x in counts):
                raise ValueError("invalid count")
            pairs.append(dict(reference=before,candidate=after,counts=counts))
        blocks.append(dict(panel=name,weights=weights,pairs=pairs))
    combinations=math.prod(len(block["pairs"]) for block in blocks)
    if not 1<=combinations<=10000:
        raise ValueError("unexpected group size")
    values={"kernel":[],"total":[]}
    for combo in product(*(b["pairs"] for b in blocks)):
        totals=[sum(x) for x in zip(*(p["counts"] for p in combo))]
        if max(totals)>=2**53:
            raise ValueError("inexact count")
        for k,(a,b) in zip(values,((0,1),(2,3))):
            values[k].append(100*(totals[b]-totals[a])/totals[a])
    def stats(x):
        return dict(min=min(x),median=median(x),max=max(x))
    return dict(schema=1,release=data["release"],journal=data["journal"],measurements=data["measurements"],
                panel=panel,**identity,scope="within-panel" if len(blocks)==1 else "cross-panel",
                kind=NOTE,columns=COLUMNS,blocks=blocks,jobs=jobs,units=units,combinations=combinations,
                kernel=stats(values["kernel"]),total=stats(values["total"]))


def verify(mix,data):
    if type(mix)!=dict or type(mix.get("blocks"))!=list or not mix["blocks"]:
        raise ValueError("expected an exported workload mix")
    try:
        selections={r["panel"]:r["weights"] for r in mix["blocks"]}
        doc=compute(data,mix["panel"],mix["build"],selections)
    except (KeyError,TypeError) as exc:
        raise ValueError("malformed selection") from exc
    for metric in ("kernel","total"):
        if type(mix.get(metric))!=dict or set(mix[metric])!=set(doc[metric]):
            raise ValueError("missing reported range")
        for k,v in doc[metric].items():
            x=mix[metric][k]
            if (type(x) not in (float,int) or not -1e6<x<1e6 or
                    not math.isclose(x,v,rel_tol=1e-13,abs_tol=1e-12)):
                raise ValueError("different weighted effect")
    def records(d):
        return json.dumps({k:v for k,v in d.items() if k not in ("kernel","total")},
                          sort_keys=True,allow_nan=False)
    if records(doc)!=records(mix):
        raise ValueError("different build, trial, count or selection")
    return doc


if __name__=="__main__":
    from scorecard import payload
    from surface import ROOT
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mix",type=Path)
    opt=parser.parse_args()
    with opt.mix.open() as f:
        result=verify(json.load(f),payload(ROOT))
    print("Verified",result["build"],"against",result["reference"],"on",
          result["jobs"],"jobs in",len(result["blocks"]),"panels")
    for field in ("kernel","total"):
        r=result[field]
        print(field,f'{r["median"]:+.4f}% (range {r["min"]:+.4f}% to {r["max"]:+.4f}%)')
    print(result["combinations"],"weighted combinations of saved pairs. No new guest runs.")
