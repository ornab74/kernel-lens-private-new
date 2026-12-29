#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Present the paired native formatter results and the held-out errors."""
from pathlib import Path
from counter_panel import publish
from host_mix import HOME,RESULT,NAMES,summary
from surface import ROOT,read,tag,rfloat

TABLE=Path("results/host-mix-cases.csv")
SWEEPS=Path("results/host-mix-sweeps.csv")
METHODS=dict(zero="No change",source="Source paths",one="One sample",train="Twelve samples")


def data(root=ROOT):
    plan,one,train,after=[read(root/HOME/(k+".json")) for k in ("plan","one","train","after")]
    result=read(root/RESULT)
    observed=result["rows"]
    forecasts=result["predictions"]
    samples=plan["groups"]
    train_keys=sorted(k for k,r in samples.items() if r["split"]=="train")
    test=[k for k,r in samples.items() if r["split"]=="reserved"]
    if (not all(m["plan"]==tag(plan) for m in (one,train,result)) or after["result"]!=tag(result)
            or len(result["trials"])!=176 or len(test)!=result["held_out"] or len(test)!=28
            or one["fit"]["used"]!=[plan["job"]] or train["fit"]["used"]!=train_keys
            or after["fit"]["used"]!=sorted(train_keys+test)
            or set(samples)!=set(observed) or summary(result["sweeps"])!=result["totals"]
            or forecasts!=dict(zero={k:0. for k in samples},source=plan["initial"],
                               one=one["fit"]["estimates"],train=train["fit"]["estimates"])):
        raise ValueError("inconsistent native comparison")
    for method in METHODS:
        error=sum(abs(observed[k]["paired"]["cost_pct"]-forecasts[method][k]) for k in test)/len(test)
        if rfloat(error)!=result["errors"][method]:
            raise ValueError("different native forecast errors")
    rows={}
    for key,item in observed.items():
        fields=samples[key]
        rows[key]=dict(count=fields["count"],split=fields["split"],selected=key==plan["job"],
                       fast=fields["fast"],extra=fields["small"]-fields["fast"],
                       predictions={m:forecasts[m][key] for m in METHODS},**item)
    return dict(rows=rows,probe=plan["job"],plan=tag(plan),forecast=tag(train),methods=METHODS,
                updated=len(after["fit"]["used"]),**{k:result[k] for k in
                ("held_out","fields","totals","passed","errors","threshold")})


def export(root=ROOT,check=False):
    d=data(root)
    cases=[]
    for key,r in d["rows"].items():
        row=dict(sample=key,split=r["split"],first_test=int(r["selected"]),fields=r["count"],
                 paired_path=r["fast"],extra_small=r["extra"])
        for m in METHODS:
            row["prediction_vs_paired_"+m+"_pct"]=r["predictions"][m]
        for k in ("paired","digits","control"):
            c=r[k]
            for label in ("cost_pct","lower","median_abs","minimum","maximum"):
                row[k+"_"+label]=c[label]
            row[k+"_forward_pct"],row[k+"_reverse_pct"]=c["layouts"]
        cases.append(row)
    publish(root/TABLE,cases,check)
    sweeps=[dict(order="forward" if i<8 else "reverse",cycle=i%8//4+1,group=i%4+1,
                 fields=d["fields"],**{k+"_estimated_ns":r[k] for k in NAMES})
            for i,r in enumerate(read(root/RESULT)["sweeps"])]
    publish(root/SWEEPS,sweeps,check)
    return d


def report(root,parts,table):
    d=export(root)
    t=d["totals"]
    verdict="cleared" if d["passed"] else "missed"
    parts+=["## Native cost of combining the two reporting edits","",
            "The combined routine retains the paired write for a one-byte delimiter and an unpadded single digit. It adds the general digit path for other small values. We replayed values from the earlier guests with two different placements of the C functions on the x86-64 CPU. We checked the formatted bytes on every series.","",
            f"The combined edit **{verdict}** the native timing threshold for replacing the paired write. "
            f"It needed a lower median cost in both layouts and savings greater than {d['threshold']:.2f}%. "
            "The threshold uses the larger of 1% and the median absolute difference between two copies of the paired write. "
            "This is a check on the isolated helper. It cannot establish a change in the speed of an application or of the kernel.","",
            f"For each sweep, we estimated the CPU time needed to replay the {d['fields']:,} fields in the {d['held_out']} reserved samples once. The first comparison uses the average time of the two copies as its denominator. Negative values mean less CPU time.",""]
    table(["Comparison","Median","Forward layout","Reverse layout","Lower"],
          [[label,f"{r['cost_pct']:+.3f}%",*(f"{x:+.3f}%" for x in r["layouts"]),f"{r['lower']}/16"]
           for k,label in (("paired","Combined vs paired write"),("digits","Combined vs digit edit"),
                           ("control","Duplicate vs paired write")) for r in [t[k]]])
    parts+=[f"The model chose `{d['probe']}` for the first timing using the field counts in the training set. Each forecast was saved before timing the next set. The errors below give equal weight to each reserved sample. Only the combined routine was new. We had measured the parent edits on these distributions before.",""]
    table(["Forecast relative to paired write","Mean absolute error"],
          [[name,f"{d['errors'][k]:.3f} pp"] for k,name in METHODS.items()])
    parts+=[f"After scoring, the model updated on {d['updated']} guest samples. Four artificial controls stayed out. "
            "[All samples and predictions](results/host-mix-cases.csv) · [Sweep totals](results/host-mix-sweeps.csv) · [Protocol](models/host-mix/plan.json)",""]


if __name__=="__main__":
    print(export()["totals"])
