#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Export the 49 workloads run on the same two wide x86-64 configurations."""
from pathlib import Path

from comparisons import deltas
from counter_panel import publish
from surface import ROOT,read,tag,save

PANELS={"standard":35,"applications":7,"exporter":3,"postgres":4}
JOBS=Path("results/wide-workloads.csv")
PAIRS=Path("results/wide-workload-pairs.csv")
SUMMARY=Path("results/wide-workloads.json")


def extract(doc):
    panels={}
    for b in doc["comparisons"]:
        if b["build"]!="broadopt" or b["reference"]!="broadbase":
            continue
        name=b["panel"]
        if name in panels or name not in PANELS or b["arch"]!="x86_64":
            raise ValueError("unexpected wide comparison")
        panels[name]=b
    if set(panels)!=set(PANELS):
        raise ValueError("finish the four wide panels first")
    jobs=[]
    pairs=[]
    used=set()
    summaries={}
    for name,expected in PANELS.items():
        b=panels[name]
        if b["pairs"]!=7 or b["size"]!=expected or len(b["jobs"])!=expected:
            raise ValueError("missing wide workload or pair")
        for group in ("base","changes"):
            if len(b[group])!=7 or set(b[group])&used or len(set(b[group]))!=7:
                raise ValueError("duplicate or incomplete guest pair")
            used.update(b[group])
        for metric in ("kernel","total"):
            counts=[[sum(row[metric][side][i] for row in b["jobs"].values()) for i in range(7)]
                     for side in ("before","after")]
            if deltas(*counts)!=b["estimates"][metric]:
                raise ValueError("panel total differs")
        summaries[name]=dict(input=tag(b),count=expected,
                 **{m:b["estimates"][m]["cost_pct"] for m in ("kernel","total")})
        for key,r in sorted(b["jobs"].items()):
            item=dict(panel=name,job=key,title=r["title"])
            brief=dict(item)
            blocks=[dict(**item,pair=i+1,reference_trial=b["base"][i],candidate_trial=b["changes"][i])
                    for i in range(7)]
            for metric in ("kernel","total"):
                series=r[metric]
                if (len(series["before"])!=7 or len(series["after"])!=7 or
                        series!=deltas(series["before"],series["after"])):
                    raise ValueError("different workload effects")
                for f in ("cost_pct","low_pct","high_pct","lower"):
                    brief[metric+"_"+f]=series[f]
                for i,block in enumerate(blocks):
                    block[metric+"_before"]=series["before"][i]
                    block[metric+"_after"]=series["after"][i]
                    block[metric+"_cost_pct"]=series["runs"][i]
            if any(row["total_"+k]<row["kernel_"+k] for row in blocks for k in ("before","after")):
                raise ValueError("inconsistent userspace counts")
            jobs.append(brief)
            pairs.extend(blocks)
    result=dict(panels=summaries,workloads=len(jobs),observations=len(pairs),boots=len(used),
                reference="broadbase",candidate="broadopt",pairs_per_workload=7,
                measurements="QEMU instruction counts. Negative cost means fewer instructions.",
                scope="Each guest runs a sequence of jobs. Workload pairs in the same guest are related. No cross-panel weighting.",
                jobs=tag(jobs),pairs=tag(pairs))
    for metric in ("kernel","total"):
        result[metric]=dict(lower=sum(r[metric+"_lower"] for r in jobs),
            all_seven=sum(r[metric+"_lower"]==7 for r in jobs),
            worst_median=max(r[metric+"_cost_pct"] for r in jobs),
            best_median=min(r[metric+"_cost_pct"] for r in jobs))
    return result,jobs,pairs


def export(root=ROOT,check=False):
    result,jobs,pairs=extract(read(root/"results/comparisons.json"))
    publish(root/JOBS,jobs,check)
    publish(root/PAIRS,pairs,check)
    if not check:
        save(root/SUMMARY,result)
    if read(root/SUMMARY)!=result:
        raise ValueError("different combined workload count")
    return result


def report(root,parts):
    d=export(root)
    n=d["workloads"]
    parts+=["### Did the larger x86-64 build improve every workload?","",
      f"The comparison of `broadopt` with `broadbase` covers {n} individual workloads. "
      f"Kernel instruction counts were lower in all seven pairs for **{d['kernel']['all_seven']} of {n}** workloads. "
      f"Including userspace, **{d['total']['all_seven']} of {n}** met the same criterion. "
      f"The {d['observations']} workload comparisons came from {d['boots']} guest boots. Jobs in a guest share an environment, so they are not independent trials. "
      "There is no single average across the four panels. The mix of work matters.","",
      "[Per-workload medians and ranges](results/wide-workloads.csv) · [Every before and after count with trial IDs](results/wide-workload-pairs.csv)",""]


if __name__=="__main__":
    print(export())
