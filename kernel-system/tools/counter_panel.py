#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Publish the measured standalone CPU costs separately from VM event counts."""
import csv
from io import StringIO
from native_counters import PLAN, LOCK, OBS, REFIT, LOG
from counter_code import NAMES, ORDERS
from counter_fit import LEVELS, traits
from surface import ROOT, read, tag

SAMPLES="results/formatter-samples.csv"
PERIODS="results/formatter-periods.csv"
SUBSETS={"reserved":"All reserved samples","all_samples":"All recorded guest values",
         "base":"Original configuration","broadbase":"Wider configuration",
         "after_network":"After Redis, HTTP and UDP","without_network_files":"Reserved, excluding network reports",
         "memory":"Memory values with padding","stat":"CPU and softirq",
         "vmstat":"VM counters","snmp":"Selected SNMP counters","netstat":"Extended TCP and IP"}


def data(root=ROOT):
    plan=read(root/PLAN)
    lock=read(root/LOCK)
    result=read(root/OBS)
    refit=read(root/REFIT)
    if (lock["plan"]!=tag(plan) or result["inputs"]!=tag(plan) or
            result["lock"]!=tag(lock) or refit["after"]!=tag(result)):
        raise ValueError("different formatter model or inputs")
    observed=result["samples"]
    cohort={k:g for k,g in plan["groups"].items() if g["split"]!="control"}
    if (set(cohort)!=set(refit["model"]["train"]) or
            set(lock["predictions"])!={k for k,g in plan["groups"].items() if g["split"]!="train"}
            or set(observed)!=set(plan["groups"])):
        raise ValueError("different formatter populations")
    return dict(totals=result["totals"],score=result["accuracy"],decision=result["decision"],
                subjects=plan["groups"],labels=SUBSETS,locked=lock["predictions"],metrics=observed,
                model=refit["model"],features={k:traits(g) for k,g in cohort.items()},
                training=len(lock["model"]["train"]),after=refit["after"])


def publish(path,rows,check):
    stream=StringIO(newline="")
    w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    payload=stream.getvalue().encode()
    if not check and not path.exists():
        path.write_bytes(payload)
    if path.read_bytes()!=payload:
        raise ValueError("different data in "+str(path))


def export(root=ROOT,check=False):
    d=data(root)
    samples=[]
    for k,g in d["subjects"].items():
        result=d["metrics"][k]
        row=dict(sample=k,split=g["split"],count=g["count"],single_digits=g["small"],
                 paired_stores=g["fast"],padded=g["padded"],original_bytes=g["bytes"])
        for key in LEVELS:
            row[key+"_forecast_pct"]=d["locked"].get(k,{}).get(key,"")
            row[key+"_cost_pct"]=result[key]["cost_pct"]
            row[key+"_lower_of_16"]=result[key]["lower"]
        row.update(pairwrite_vs_digits_pct=result["additional"]["cost_pct"],
                   control_abs_median_pct=result["control"]["median_abs_pct"],
                   input_sha256=g["inputs"],formatted_sha256=g["expected"])
        samples.append(row)
    publish(root/SAMPLES,samples,check)
    periods=[]
    for path in sorted((root/LOG/"observations").glob("*.json")):
        doc=read(path)
        info=doc["info"]
        for line in doc["raw"].splitlines():
            group,step,key,calls,ns,v,iv=map(int,line.split())
            periods.append(dict(sample=info["case"],split=d["subjects"][info["case"]]["split"],
                                layout=info["layout"],cycle=info["cycle"]+1,period=group+1,
                                position=step+1,implementation=NAMES[key],calls=calls,
                                thread_cpu_ns=ns,voluntary_switches=v,preemptions=iv,
                                source_record_sha256=tag(doc)))
    if len(periods)!=len(samples)*16*4:
        raise ValueError("missing measurements for native panel")
    publish(root/PERIODS,periods,check)
    return d


def report(root,parts,table):
    d=export(root)
    v=d["totals"]["reserved"]
    labels={"digits":"Earlier digit edit","pairwrite":"Paired store"}
    parts+=["## Native CPU cost of formatting guest counters","",
            f"The two guests supplied {d['totals']['all_samples']['fields']:,} unsigned counter values. "
            f"The first {d['training']} training mixes fixed a prediction for each later replay. "
            f"On the {v['cases']} reserved mixes, the earlier single-digit edit changed CPU cost by "
            f"**{v['digits']['cost_pct']:+.2f}%**. Writing the delimiter and digit together changed it by "
            f"**{v['pairwrite']['cost_pct']:+.2f}%**. The median absolute difference between the two original copies "
            f"was {v['control']['median_abs_pct']:.2f}%.","",
            "This table measures an extracted C function on one x86-64 machine. "
            "It excludes the rest of procfs, the old network formatting calls, VM overhead, and service latency. "
            "The subsets overlap. Negative values mean less thread CPU time.",""]
    def cell(s,k):
        return f"{s[k]['cost_pct']:+.2f}%"
    table(["Input mix","Fields","Digit edit","Paired store","Paired vs digit","Control, absolute"],
          [[label,s["fields"],cell(s,"digits"),cell(s,"pairwrite"),cell(s,"additional"),
            f"{s['control']['median_abs_pct']:.2f}%"] for k,label in SUBSETS.items() for s in [d["totals"][k]]])
    parts+=["### Did the native model transfer?","",
            "The table shows mean absolute error in percentage points. Each reserved mix counts once. "
            "The training mean predicts a single average for each edit. The final update uses all 40 guest mixes after scoring.",""]
    table(["Version","Learned forecast","Training mean","Zero change"],
          [[labels[k],f"{s['mae_pp']:.2f}",f"{s['mean_pp']:.2f}",f"{s['zero_pp']:.2f}"]
           for k,s in d["score"].items()])
    for key in ("broadbase/network/memory","broadbase/network/netstat"):
        p=d["locked"][key]["pairwrite"]
        m=d["metrics"][key]["pairwrite"]["cost_pct"]
        group=d["subjects"][key]
        label="padded memory counters" if key.endswith("memory") else "extended network counters"
        parts+=[f"For the wider guest's {label} after network activity, "
                f"{group['fast']} of {group['count']} fields qualified for the paired store. "
                f"The model predicted {p:+.2f}% and the measured change was {m:+.2f}%.",""]
    parts+=["[Field selection and measurement protocol](METHODS.md#timing-the-decimal-formatter) · "
            "[Frozen forecasts](models/counter-native/predictions.json) · [Samples](results/formatter-samples.csv) · "
            "[Every timing](results/formatter-periods.csv) · [Post-test model](models/counter-native/after.json) · "
            "[Candidate patch](review/linux-6.12.123-pairwrite.patch)",""]


if __name__=="__main__":
    print(export()["decision"])
