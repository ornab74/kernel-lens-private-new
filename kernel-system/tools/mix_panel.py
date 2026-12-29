#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Summarize the experimental composition of two earlier formatting edits."""
from pathlib import Path
from mix_study import (STORE,PLAN,FORECAST,BOUNDARY,OUTPUT,UPDATE,SEQUENCE,
                       TARGET,LOG,KEYS,CONTRASTS,STAGES,specification)
from mix_fit import effects
from counter_panel import publish
from surface import ROOT,cases,read,tag

TABLE=Path("results/fieldmix-jobs.csv")
BATCH=Path("results/fieldmix-counts.csv")
LABELS={"reporting":"Four reporting jobs","all":"All 35 jobs","reserved":"Ten reserved jobs",
        "other":"Other 31 jobs"}
NAMES={"base":"No change","digits":"Original digit model","pairwrite":"Separator model",
       "fieldmix":"Combined model","updated":"After one paired test"}


def data(root=ROOT):
    d,f,b,r,u=[read(root/p) for p in (PLAN,FORECAST,BOUNDARY,OUTPUT,UPDATE)]
    tasks={c["id"]:c for c in cases() if c["split"]!="control"}
    if (r["plan"]!=tag(d) or f["selection"]!=tag(d) or r["lock"]!=tag(f) or
            u["confirmed"]!=tag(r) or b["candidate"]!=d["source"] or not d["selected"]
            or f["job"]!=d["model"]["job"] or list(tasks)!=d["order"]
            or set(r["jobs"])!=set(tasks) or len(r["samples"])!=7
            or set(r["groups"])!=set(LABELS) or set(r["mae_pp"])!=set(NAMES)):
        raise ValueError("inconsistent composition records")
    observed={}
    for i,(name,info) in enumerate(tasks.items()):
        row=r["jobs"][name]
        if row!=effects(r["counts"],[i]):
            raise ValueError("different composition counts for "+name)
        predicted={k:a[i] for k,a in d["model"]["predicted"].items()}
        predicted["updated"]=f["update"]["predicted"][i]
        observed[name]=dict(title=info["title"],reserved=name in d["reserved"],predictions=predicted,
                    primary=name in specification()["primary"],rates=d["exposures"][i],
                    kernel=row["kernel"],total=row["total"],selected=name==f["job"])
    return dict(jobs=observed,groups=r["groups"],labels=LABELS,names=NAMES,models=d["model"]["coef"],
                selected=d["model"]["selected"],terms=list(STAGES),support=d["model"]["support"],
                exceptions=d["model"]["exceptions"],train=len(d["train"]),
                probe=f["job"],events=f["events"],first=f["update"]["observed"],count=b["cases"],
                lock=tag(f),selection=tag(d),mae=r["mae_pp"],decision=r["decision"],
                actual=tag(r),refit=u["weights"])


def rows(view):
    for k,v in view["jobs"].items():
        forecasts={f"{m}_prediction_pct":z for m,z in v["predictions"].items()}
        estimates={f"{m}_error_pp":abs(z-v["kernel"][TARGET]["cost_pct"]) for m,z in v["predictions"].items()}
        observed={f"{field}_{test}_pct":v[field][test]["cost_pct"] for field in ("kernel","total")
                  for test in CONTRASTS}
        yield dict(job=k,title=v["title"],reserved=v["reserved"],primary=v["primary"],probe=v["selected"],
                   wrapper_per_100=v["rates"][0],other_per_100=v["rates"][1],
                   **forecasts,**observed,**estimates)


def controls(root):
    r=read(root/OUTPUT)
    keys=read(root/PLAN)["order"]
    for i,order in enumerate(SEQUENCE):
        for pos,k in enumerate(order):
            path=Path("logs")/LOG/f"group-{i+1:02d}-{k}"/"trial.json"
            rec=read(root/path)
            if tag(rec)!=r["samples"][i][k] or list(rec["cases"])!=["noop",*keys]:
                raise ValueError("different matched guest")
            for j,name in enumerate(keys):
                c=rec["cases"][name]
                kernel,user=c["kernel"],c["user"]
                if [r["counts"][k][f][i][j] for f in ("kernel","total")]!=[kernel,kernel+user]:
                    raise ValueError("recorded counts differ from trial")
                yield dict(group=i+1,submitted=pos+1,job=name,build=k,kernel=kernel,user=user,
                           total=kernel+user,image_sha256=rec["image"],trial=str(path))


def export(root=ROOT,check=False):
    d=data(root)
    publish(root/TABLE,list(rows(d)),check)
    publish(root/BATCH,list(controls(root)),check)
    return d


def report(root,parts,table):
    d=export(root)
    m=d["decision"]
    status="Met the conditions for further review" if m["review"] else "Did not meet every condition for further review"
    parts+=["## Can measurements from two edits guide a third?","",
        f"**{status}.** The model chose the separator edit for calls through the wrapper and "
        "the general single-digit edit for other calls. The two pieces of C code apply to different input shapes. "
        f"Both together reproduced all {d['count']:,} checked outputs, positions and overflow states. "
        "Seven new groups ran the release, each earlier edit and the combination in fresh guests.","",
        "Both fitted coefficients below are associations with guest instruction counts per observed function "
        "entry. Neither directly times a function. A smaller number favors a strategy. Each diagnostic refits "
        "on 24 of 25 earlier jobs and checks whether the selected edit stayed the same.",""]
    table(["Call group","Digits","Separator","Choice","Same choice","Omission changed choice","After scoring"],
          [[term,f"{d['models']['digits'][i]:+.2f}",f"{d['models']['pairwrite'][i]:+.2f}",
            d["selected"][i],f"{d['support'][i]}/{d['train']}",", ".join(d["exceptions"][i]) or "None",
            f"{d['refit'][i]:+.2f}"] for i,term in enumerate(d["terms"])])
    parts+=["A negative percentage means fewer guest instructions for the combined edit. Parentheses count "
            "pairs with lower cost. A change on the four reporting workloads alone cannot establish a wider benefit.",""]
    def show(v):
        return f"{v['cost_pct']:+.3f}% ({v['below']}/7)"
    table(["Group","vs release","vs digits","vs separator","Including userspace vs release"],
          [[name,*(show(d["groups"][k]["kernel"][t]) for t in (TARGET,"vs_digits","vs_pair")),
            show(d["groups"][k]["total"][TARGET])] for k,name in LABELS.items()])
    parts+=[f"The single paired test used **{d['probe']}**, with {d['events']:,} kernel and userspace events "
            f"across both measured intervals. Its kernel change was {d['first']:+.3f}%. The comparison below "
            "uses ten reserved workloads. Lower mean absolute error is better.",""]
    table(["Forecast for the composition","Error, pp"],[[title,f"{d['mae'][k]:.5f}"] for k,title in NAMES.items()])
    parts+=["Conditions for further review required lower reporting cost than each parent in at least six groups, "
        "no combined median increase across the 35 jobs versus either parent, and no job more than 2% above the "
        "release in six or more groups. Jobs crossing that last threshold were "
        +(", ".join(m["repeated_increases"]) or "absent")+".","",
        "[Design](METHODS.md#choosing-a-combination-from-two-edits) · [Generated patch](review/linux-6.12.123-fieldmix.patch) · "
        "[Selection](models/fieldmix/selection.json) · [First pair](models/fieldmix/first-pair.json) · "
        "[Workload table](results/fieldmix-jobs.csv) · [All counts](results/fieldmix-counts.csv)",""]


if __name__=="__main__":
    print(export()["decision"])
