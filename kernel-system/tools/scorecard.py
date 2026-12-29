#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a standalone results viewer directly from paired counts and sealed forecasts."""
import argparse
import json
from pathlib import Path
from statistics import mean, median

from run import cases
from surface import ROOT, read, tag

OUTPUT="Workload-Results.html"
TREATMENTS={
    "stack":"Three source edits",
    "armstack":"Source edits on Arm64",
    "armplusstack":"Source edits on wider Arm64",
    "rvstack":"Source edits on RISC-V",
    "broadstack":"Source edits with extra drivers",
    "broadopt":"Combined with extra drivers",
    "locality":"Compiler changes only",
    "tuned":"Source edits and compiler changes",
    "adapted":"Refreshed compiler profiles",
    "plainopt":"Combined without entry tracing",
    "digits":"Single digit",
    "pairwrite":"Paired store",
    "reportpair":"Paired store with reporting edits",
}


def predictions(root,d):
    """Use the exact result document matched to these pairs. A later control has no own forecast."""
    suite=d["panel"]
    key=d["build"]
    out=root/"results"
    if suite=="collectors":
        from collector_panel import estimates
        return estimates(root,d)
    if suite in ("formatters","substitution"):
        study=read(out/"formatter-kernel.json")
        if tag(study)!=d["results"]:
            raise ValueError("different five-kernel study")
        if d["contrast"]!="combined":
            return {},None,("Seven groups share a reference guest within each group. No forecast was made for this contrast."
                            if suite=="formatters" else "The isolated edit changes only fs/seq_file.c. Its earlier independent screens supply the training observations.")
        lock=read(root/"models/formatter-transfer/forecast.json")
        plan=read(root/"models/formatter-transfer/design.json")
        if lock["design"]!=tag(plan) or study["locked"]!=tag(lock):
            raise ValueError("different transfer timeline")
        p={k:lock["prediction"]["guarded"][i] for i,k in enumerate(plan["order"])
              if k in plan["split"]["reserved"]}
        actual=mean(abs(d["jobs"][k]["kernel"]["cost_pct"]-v) for k,v in p.items())
        if len(p)!=10 or abs(actual-study["errors"]["reserved"]["guarded"])>1e-8:
            raise ValueError("different formatter prediction error")
        return p,actual,("Both builds use the IPv4 and mapping edits. The model learned from the isolated replacement, "
                         "then ran "+lock["job"]+" once on each kernel before predicting the 10 reserved jobs. "
                         "It withheld corrections when omitting one training job reversed their sign.")
    if suite=="standard" and key=="locality" and d["results"] is None:
        return {},None,"The compiler control here ran in new paired guests. Its earlier screening forecasts belong to a separate experiment."
    if suite=="standard":
        path=out/key/"outcomes.json"
    elif key in ("plainopt","broadopt"):
        path=out/("wide-apps" if key=="broadopt" else "entry-apps")/(suite+".json")
    elif suite=="exporter" and key=="stack":
        path=out/suite/"scores.json"
    else:
        path=out/suite/key/"scores.json"
    doc=read(path)
    if tag(doc)!=d["results"]:
        raise ValueError("comparison and forecast belong to different runs "+str(path))
    if suite=="standard":
        model=doc.get("early") or doc["forecast"]
        rows=model["forecasts"]
        names={m["id"] for m in cases() if m["split"]=="holdout"}
        if set(rows)!=names or len(names)!=10:
            raise ValueError("unexpected main evaluation jobs")
        note="Errors cover the ten reserved jobs. The other 25 jobs form the training set."
        if key in {"armstack","armplusstack","rvstack","broadstack","broadopt","plainopt"}:
            note+=" Transfer uses earlier measurements of these workloads in a different configuration."
        if doc.get("early"):
            note+=" These forecasts include the initial probes."
    else:
        model=doc
        rows=doc["cases"]
        if set(rows)!=set(d["jobs"]):
            raise ValueError("incomplete application predictions")
        note="Every job in this panel was scored before its observations entered the fitted model."
        if key=="broadopt":
            note+=" This prediction transfers the original x86-64 effects to a build with additional drivers and new training profiles."
        if key=="plainopt":
            note+=" This prediction transfers the effects measured on the same jobs with tracing enabled."
    p={}
    errors=[]
    for n,row in rows.items():
        observed=d["jobs"][n]["kernel"]["cost_pct"]
        signed=row["actual_pp"] if suite=="standard" else row["change_pp"]
        if abs(observed+signed)>1.1e-8:
            raise ValueError("prediction matched to the wrong measurement")
        p[n]=-row["predicted_pp"]
        errors.append(abs(observed-p[n]))
    if abs(mean(errors)-model["mae_pp"])>1.1e-8:
        raise ValueError("different forecast error in "+str(path))
    return p,model["mae_pp"],note


def check_pairs(d):
    """Reconstruct each aggregate from the displayed raw job counts, including userspace."""
    n=d["pairs"]
    if len(d["jobs"])!=d["size"]:
        raise ValueError("missing measured workload")
    for name,r in [*d["jobs"].items(),("panel",d["estimates"])]:
        for m in ("kernel","total"):
            v=r[m]
            if len(v["before"])!=n or len(v["after"])!=n:
                raise ValueError("missing counts")
            delta=[(b/a-1)*100 for a,b in zip(v["before"],v["after"],strict=True)]
            if (abs(median(delta)-v["cost_pct"])>1.1e-8 or v["lower"]!=sum(k<0 for k in delta)
                or abs(min(delta)-v["low_pct"])>1.1e-8 or abs(max(delta)-v["high_pct"])>1.1e-8
                or any(abs(a-b)>1.1e-8 for a,b in zip(v["runs"],delta,strict=True))):
                raise ValueError("invalid paired change for "+name)
            for side in ("before","after"):
                raw=v[side]
                if any(type(a)!=int or a<=0 or a>2**53-1 for a in raw):
                    raise ValueError("integer outside the viewer's range")
                if m=="total" and any(t<k for t,k in zip(raw,r["kernel"][side],strict=True)):
                    raise ValueError("total is smaller than kernel count")
                if r is d["estimates"] and raw!=[sum(job[m][side][i] for job in d["jobs"].values()) for i in range(n)]:
                    raise ValueError("wrong sum across jobs")


def module_results(root):
    """Present writes as the primary endpoint. Keep reads separate as a control."""
    from comparisons import deltas
    from zpanel import data
    ram=data(root)
    d=ram["outcomes"]
    info=d["groups"]["real"]
    def convert(item):
        all_fields={}
        for m,v in item.items():
            row=deltas(v["before"],v["after"])
            if abs(v["change_pp"]+row["cost_pct"])>1.1e-8:
                raise ValueError("different transfer sign or aggregation")
            all_fields[m]=row
        return all_fields
    items={n:d["cases"][n] for n in info["jobs"]}
    jobs={n:dict(title=v["title"],**convert(v["write"]),read=convert(v["read"]),
                 same=v["same"],pages=v["pages"],codec=v["codec"]) for n,v in items.items()}
    forecasts={n:-v["predicted_pp"] for n,v in items.items()}
    error=mean(abs(forecasts[n]-v["kernel"]["cost_pct"]) for n,v in jobs.items())
    if abs(error-d["mae_pp"])>1e-8:
        raise ValueError("different zram error")
    without=-d["groups"]["without_volume"]["write"]["kernel"]["change_pp"]
    dense=-d["groups"]["dense"]["write"]["kernel"]["change_pp"]
    totals=convert(info["read"])
    x=dict(build="zpages",panel="zram",reference="broadbase",pairs=d["pairs"],size=len(jobs),
           title="Grouped page checks in zram",arch="x86_64",jobs=jobs,groups={},
           estimates=convert(info["write"]),readback=totals,
           image=ram["boot"],baseline=ram["boot"],module=ram["module"],
           base=[p[0] for p in d["trials"]],changes=[p[1] for p in d["trials"]],results=tag(d),
           predicted=forecasts,mae=d["mae_pp"],
           note=f"Only zram.ko changed. These rows measure direct writes of six real images. Without the mostly empty Ext4 volume the kernel change was {without:+.3f}%. Images with no uniform pages gave {dense:+.3f}%. Direct reads gave {totals['kernel']['cost_pct']:+.3f}% overall. All bytes matched. Four calibration jobs and two synthetic controls are excluded.")
    check_pairs(x)
    check_pairs(dict(pairs=x["pairs"],size=x["size"],jobs={k:v["read"] for k,v in jobs.items()},estimates=totals))
    return x


def mounted_results(root):
    """Expose shared-reference triples without mixing direct writes and applications."""
    from comparisons import deltas
    from zpanel import data
    ram=data(root)
    app=ram["mounted"]
    d=app["observed"]
    original=app["prediction"]["forecasts"]
    def series(item):
        result={}
        for metric in ("kernel","total"):
            v=item[metric]
            row=deltas(v["before"],v["after"])
            if abs(row["cost_pct"]+v["change_pp"])>1.1e-8 or row["lower"]!=v["lower"]:
                raise ValueError("invalid mounted change")
            result[metric]=row
        return result
    def convert(item):
        pair=series(item)
        control=series(item["control"])
        if any(control[k]["before"]!=pair[k]["before"] for k in pair):
            raise ValueError("mounted control must use the same reference")
        noise=median(abs(x) for x in control["kernel"]["runs"])
        return dict(**pair,control=control,noise=noise)
    jobs={n:dict(title=v["title"],**convert(v),sectors=v["sectors"]) for n,v in d["cases"].items()}
    all_jobs=convert(d["groups"]["all"])
    restricted=convert(d["groups"]["other"])
    predicted={n:-v for n,v in original["updated"].items()}
    previous={n:-v for n,v in original["patterns"].items()}
    for name,values in (("updated",predicted),("patterns",previous)):
        error=mean(abs(v-jobs[n]["kernel"]["cost_pct"]) for n,v in values.items())
        if set(values)!=set(app["plan"]["scored"]) or abs(d["mae_pp"][name]-error)>1.1e-8:
            raise ValueError("different mounted prediction")
    base,changes=map(list,zip(*d["trials"],strict=True))
    n=d["pairs"]
    if len(set(base+changes+d["repeats"]))!=3*n or any(len(p)!=n for p in (base,changes,d["repeats"])):
        raise ValueError("expected three independent mounted boots per group")
    x=dict(build="zpages",panel="mounted",reference="broadbase",pairs=n,size=len(jobs),
           title="Ext4 applications on zram",arch="x86_64",jobs=jobs,groups={"other":restricted},
           estimates=all_jobs,image=ram["boot"],baseline=ram["boot"],module=ram["module"],
           base=base,changes=changes,repeats=d["repeats"],results=tag(d),
           predicted=predicted,previous=previous,mae=d["mae_pp"]["updated"],
           note=f"Each group compares three boots. The two original drivers differed by a median of {all_jobs['noise']:.3f}% in absolute kernel counts. Excluding the full image copy, the edited driver changed kernel counts by {restricted['kernel']['cost_pct']:+.3f}%. Forecasts use all twelve earlier direct writes. The four-pattern model had {d['mae_pp']['patterns']:.3f} pp error. Git had no forecast.")
    check_pairs(x)
    check_pairs(dict(pairs=n,size=len(jobs),jobs={k:v["control"] for k,v in jobs.items()},
                     estimates=all_jobs["control"]))
    return x


def payload(root):
    doc=read(root/"results/comparisons.json")
    summary=read(root/"results/summary.json")
    if doc["ledger"]!=summary["ledger"] or tag(doc)!=summary["matched"]:
        raise ValueError("stale paired measurements")
    if not doc["comparisons"]:
        return None
    builds={row["build"]:row for row in summary["builds"]}
    panels={}
    for d in doc["comparisons"]:
        check_pairs(d)
        key=d["build"]
        name=d["panel"]
        before=builds[d["reference"]]
        after=builds[key]
        if before["architecture"]!=after["architecture"] or d["arch"]!=after["architecture"]:
            raise ValueError("mixed architectures")
        forecasts,mae,note=predictions(root,d)
        v=dict(**d,title=TREATMENTS[key],image=after["sha256"],baseline=before["sha256"],
               predicted=forecasts,mae=mae,note=note)
        panel=panels.setdefault(name,{})
        if key in panel:
            raise ValueError("repeated comparison")
        panel[key]=v
    proof=tag(doc)
    if "zpages" in builds:
        item=module_results(root)
        panels["zram"]={"zpages":item}
        mounted=mounted_results(root)
        panels["mounted"]={"zpages":mounted}
        proof=tag({"comparisons":proof,"driver":item["results"],"mounted":mounted["results"]})
    if "joint" in builds:
        from joint_panel import scorecard as joint_score
        comparison=joint_score(root)
        panels["joint"]={"joint":comparison}
        proof=tag({"comparisons":proof,"joint":comparison["results"]})
    return dict(schema=1,release="6.12.123",journal=doc["ledger"],measurements=proof,
                metric="Percentage change in guest instruction events. Negative means fewer events.",
                panels=panels)


def render(root):
    data=payload(root)
    if data is None:
        return None
    folder=root/"app"
    text=(folder/"scorecard.html").read_text()
    packed=json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    for name,value in [("STYLE",(folder/"scorecard.css").read_text()),
                       ("SCRIPT",(folder/"weights.js").read_text()+"\n"+(folder/"scorecard.js").read_text()),("RECORDS",packed)]:
        key="{{"+name+"}}"
        if text.count(key)!=1:
            raise ValueError("unexpected scorecard template "+name)
        text=text.replace(key,value)
    return text


def publish(root,output=None,check=False):
    path=output or root/OUTPUT
    text=render(root)
    if text is None:
        if path.exists():
            raise ValueError("no paired measurements to populate existing page")
        return
    if not check:
        path.write_text(text)
    if path.read_text()!=text:
        raise ValueError("workload results page differs from verified measurements")
    print("Verified workload results",path.name,len(text.encode()),"bytes",flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check",action="store_true")
    ap.add_argument("--output",type=Path)
    a=ap.parse_args()
    publish(ROOT,a.output,a.check)
