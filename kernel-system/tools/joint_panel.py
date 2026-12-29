#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verified read-only views of the four-way application runs."""
from statistics import median,mean
from surface import read,tag
from joint_build import BASE,KERNEL,DRIVER,JOINT,SYSTEMS,RECEIPT,verify_cells,MODULE
from joint_study import LOCK,FINAL,PROTOCOL,RESULT,PAIRS,SCORED,N


def data(root,entry=None):
    if entry is None:
        from learn import ledger
        entry=next(r for r in ledger(root) if r["build"]==JOINT)
    update=entry["update"]
    values={name:read(root/path) for name,path in
            (("observed",RESULT),("prediction",LOCK),("updated",FINAL),("plan",PROTOCOL))}
    if {k:tag(v) for k,v in values.items()}!=update["joint"]:
        raise ValueError("changed joint result")
    proof=read(root/RECEIPT)
    meta={k:read(root/"builds"/k/"build.json") for k in SYSTEMS}
    if (tag(proof)!=update["composition"] or verify_cells(meta)!=proof["systems"] or
        proof["systems"][JOINT]["image"]!=update["image"] or
        values["plan"]["identity"]!=tag(proof) or values["observed"]["lock"]!=tag(values["prediction"])
        or values["updated"]["observed"]!=tag(values["observed"])
        or values["updated"]["parent"]!=values["prediction"]["driver"]
        or values["prediction"]["protocol"]!=tag(values["plan"])):
        raise ValueError("different joint systems or model history")
    return dict(**values,proof=proof,module=dict(baseline=meta[BASE]["modules"][MODULE],
                                               candidate=meta[JOINT]["modules"][MODULE]))


def convert(item):
    from comparisons import deltas
    out={}
    for name in PAIRS:
        pair={}
        for metric in ("kernel","total"):
            raw=item["pairs"][name][metric]
            r=deltas(raw["before"],raw["after"])
            if abs(r["cost_pct"]+raw["change_pp"])>1.1e-8 or r["lower"]!=raw["lower"]:
                raise ValueError("different combined effect")
            pair[metric]=r
        out[name]=pair
    for metric in ("kernel","total"):
        values={BASE:out["combined"][metric]["before"],JOINT:out["combined"][metric]["after"],
                KERNEL:out["kernel"][metric]["after"],DRIVER:out["driver"][metric]["after"]}
        for key,(a,b) in PAIRS.items():
            r=out[key][metric]
            if values[a]!=r["before"] or values[b]!=r["after"]:
                raise ValueError("a factorial contrast used a different boot")
        effects=[100*(j-o-z+b)/b for b,o,z,j in zip(*(values[k] for k in SYSTEMS),strict=True)]
        interaction=item["interaction"][metric]
        if (abs(median(effects)-interaction["cost_pp"])>1.1e-8 or
                any(abs(a-b)>1.1e-8 for a,b in zip(effects,interaction["runs"],strict=True))):
            raise ValueError("interaction does not reproduce from the four counts")
    return dict(**out.pop("combined"),contrasts=out,interaction=item["interaction"])


def scorecard(root):
    from scorecard import check_pairs
    doc=data(root)
    measured=doc["observed"]
    forecast=doc["prediction"]["forecasts"]
    jobs={k:dict(**convert(v),title=v["title"]) for k,v in measured["cases"].items()}
    combined=convert(measured["groups"]["all"])
    extra=convert(measured["groups"]["other"])
    shifts=combined["interaction"]["kernel"]
    module=combined["contrasts"]["driver_on_kernel"]["kernel"]["cost_pct"]
    for name,rows in forecast.items():
        if (set(rows)!=set(SCORED) or
                abs(mean(abs(jobs[n]["kernel"]["cost_pct"]+v) for n,v in rows.items())-measured["mae_pp"][name])>1.1e-8):
            raise ValueError("different joint evaluation")
    groups=measured["trials"]
    if (len(groups)!=N or any(set(g)!=set(SYSTEMS) for g in groups) or
            len(set(v for g in groups for v in g.values()))!=len(SYSTEMS)*N):
        raise ValueError("missing or reused measurement")
    systems=doc["proof"]["systems"]
    x=dict(build=JOINT,panel="joint",reference=BASE,pairs=N,size=len(jobs),
           title="Optimized kernel and zram together",arch="x86_64",jobs=jobs,groups={"other":extra},
           estimates=combined,image=systems[JOINT]["image"],baseline=systems[BASE]["image"],module=doc["module"],
           base=[p[BASE] for p in groups],changes=[p[JOINT] for p in groups],trials=groups,results=tag(measured),
           predicted={k:-v for k,v in forecast["model"].items()},mae=measured["mae_pp"]["model"],
           forecasts_savings_pp=forecast,errors_pp=measured["mae_pp"],
           note=f"Each group used all four combinations of kernel and driver. The driver changed kernel cost by {module:+.3f}% on the optimized image. The combined cost differed from adding the two separate effects by {shifts['cost_pp']:+.3f} pp. The forecast tested a new combination of known jobs. Git had no forecast.")
    check_pairs(x)
    for name in set(PAIRS)-{"combined"}:
        check_pairs(dict(pairs=N,size=len(jobs),jobs={n:j["contrasts"][name] for n,j in jobs.items()},
                         estimates=combined["contrasts"][name]))
    return x


def report(root,parts,table,fmt):
    doc=data(root)
    x=doc["observed"]
    all_jobs=x["groups"]["all"]
    effect=all_jobs["pairs"]["combined"]
    errors=x["mae_pp"]
    predictions=doc["prediction"]["forecasts"]["model"]
    def row(name,record,key=None):
        pairs=record["pairs"]
        k=lambda cohort:fmt(pairs[cohort]["kernel"]["change_pp"],3)
        return [name,k("kernel"),k("driver"),fmt(predictions[key],3) if key in predictions else "—",
                k("combined"),fmt(pairs["combined"]["total"]["change_pp"],3),k("driver_on_kernel"),
                f"{record['interaction']['kernel']['cost_pp']:+.3f}"]
    parts+=["## Do the kernel and driver changes work together?","",
            f"Running the optimized image with the edited zram driver changed kernel instructions by **{fmt(effect['kernel']['change_pp'],3)}** over all five mounted operations. Including userspace gave {fmt(effect['total']['change_pp'],3)}. The kernel count was lower in {effect['kernel']['lower']} of {N} groups.","",
            "Each group boots all four combinations. The original pair is `broadbase`. `broadopt` changes the built-in image, `zpages` changes the driver, and `joint` combines them. All four run the same commands and read-only remount checks. The two optimized kernels match byte for byte. The two versions with the edited driver share all module hashes.","",
            "The driver-on-optimized column isolates the extra contribution of changing the driver on the optimized kernel. Interaction is the difference in cost from adding both individual changes, in percentage points of the original count. Positive means more expensive than that prediction. The calculation uses each matched group separately.",""]
    table(["Job","Image alone","Driver alone","Forecast together","Together","With userspace","Driver on optimized","Interaction (pp)"],
           [row(v["title"],v,k) for k,v in x["cases"].items()]+
           [row("All five jobs",all_jobs),row("Excluding full image copy",x["groups"]["other"])])
    parts+=[f"The held-back condition was the combination. The data and job names were known. Fourteen earlier boots measured the kernel-only effect. We then froze every forecast before launching {4*N} fresh measurement guests. Four separate tracing boots stayed outside the estimates.","",
            f"The model trained on 16 earlier driver observations had {errors['model']:.3f} percentage points of mean absolute error on four jobs. Copying the earlier measured driver saving gave {errors['observed_driver']:.3f} points. Predicting only the kernel effect gave {errors['kernel_only']:.3f} points. Predicting no change gave {errors['zero']:.3f} points. Git remained unscored. The next fit adds four observations of the driver on the optimized kernel and now contains {len(doc['updated']['order'])} labels.","",
            "[Matched groups](results/joint/counts.csv) · [Forecast](models/joint/forecast.json) · [Updated fit](models/joint/after.json) · [Binary comparison](results/joint/composition.json) · [Full measurements](results/joint/observed.json)",""]
