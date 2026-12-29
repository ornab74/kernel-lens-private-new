#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Replay the errors of a frozen first forecast without fitting on the ten reserved jobs."""
from math import ceil, isfinite
from statistics import mean
from run import cases
from surface import ROOT, read, save, tag, rfloat


def calibrate(centers,measured):
    """Only the caller's non-probe training labels are required for calibration."""
    if len(measured)<10 or not set(measured)<=set(centers):
        raise ValueError("too few or unknown calibration jobs")
    errors=sorted(abs(centers[k]-v) for k,v in measured.items())
    if not all(isfinite(e) for e in errors):
        raise ValueError("non-finite calibration value")
    rank=ceil(9*(len(errors)+1)/10)
    return dict(orders=len(errors),rank=rank,radius_pp=rfloat(errors[rank-1]),
                calibrated_on=sorted(measured),observations=tag(measured))


def examine(record,root=ROOT):
    key=record["build"]
    role=record["update"]["role"]
    stage="early" if role in ["single","transfer"] else "forecast"
    model=root/"models"/key/(stage+".json")
    # Module-only experiments use their own operation sets and held-out
    # forecasts. They have no predictions for the main 35 workloads.
    if role in ("coverage","baseline","module"):
        return None
    pred=read(model)
    out=read(root/"results"/key/"outcomes.json")
    train={c["id"] for c in cases() if c["split"]=="train"}
    test=[c["id"] for c in cases() if c["split"]=="holdout"]
    probes=set(pred.get("targets",[]))
    if not probes<=train or len(probes)>4 or len(test)!=10 or len(train)!=25 or train&set(test):
        raise ValueError("inconsistent calibration pool")
    y={n:row["change_pp"] for n,row in out["workloads"].items()}
    centers={n:row["predicted_pp"] for n,row in pred["cases"].items()}
    if set(centers)!=set(y) or set(centers)!=train|set(test):
        raise ValueError("incomplete forecast")
    selected={n:y[n] for n in sorted(train-probes)}
    evidence=calibrate(centers,selected)
    radius=evidence["radius_pp"]
    rows={}
    for n in test:
        x=centers[n]
        actual=y[n]
        reference=out[stage]["forecasts"][n]
        if x!=reference["predicted_pp"] or actual!=reference["actual_pp"]:
            raise ValueError("forecast score mismatch "+key+" / "+n)
        err=abs(x-actual)
        rows[n]=dict(predicted_pp=x,actual_pp=actual,error_pp=rfloat(err),
                     lower_pp=rfloat(x-radius),upper_pp=rfloat(x+radius),
                     missed=rfloat(err)>radius,excludes_zero=abs(x)>radius)
    misses=[n for n,r in rows.items() if r["missed"]]
    directional=[n for n,r in rows.items() if r["excludes_zero"]]
    wrong=[n for n in directional if rows[n]["predicted_pp"]*rows[n]["actual_pp"]<=0]
    return dict(build=key,ledger=record["hash"],first_stage=stage,model=tag(pred),outcome=tag(out),
                probes=sorted(probes),**evidence,cases=rows,misses=misses,inside=len(rows)-len(misses),
                test_size=len(rows),directional=directional,reversals=wrong,
                mae_pp=rfloat(mean(r["error_pp"] for r in rows.values())))


def review(records,root=ROOT,check=False):
    summaries=[]
    jobs=[]
    for record in records:
        item=examine(record,root)
        if not item:
            continue
        key=item["build"]
        path=root/"analysis/residuals"/(key+".json")
        if check:
            if not path.is_file() or read(path)!=item:
                raise ValueError("different forecast band "+key)
        else:
            save(path,item)
        summaries.append(dict(build=key,stage=item["first_stage"],calibration_jobs=item["orders"],
                          excluded_probes=len(item["probes"]),rank=item["rank"],radius_pp=item["radius_pp"],
                          inside=item["inside"],holdout=item["test_size"],missed=" ".join(item["misses"]),
                          directional=len(item["directional"]),reversals=" ".join(item["reversals"])))
        for name,x in item["cases"].items():
            jobs.append(dict(build=key,id=name,forecast_cost_pct=-x["predicted_pp"],cost_low_pct=-x["upper_pp"],
                             cost_high_pct=-x["lower_pp"],measured_cost_pct=-x["actual_pp"],
                             error_pp=x["error_pp"],outside=x["missed"],excludes_zero=x["excludes_zero"]))
    return summaries,jobs


if __name__=="__main__":
    from learn import ledger
    for row in review(ledger(ROOT))[0]:
        print(row["build"],row["inside"],"/",row["holdout"],"radius",row["radius_pp"],row["missed"])
