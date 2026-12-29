#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Publish the six observed formatter substitutions and the four- and five-cell scores."""
from statistics import mean
from collector_transfer import (ROOT, read, tag, rule, POLICY, WARM, PRIOR, LOCK, RESULT, AFTER, ARMS,
                                NAMES, TITLES, ORDER, earlier)
from collector_model import errors
from counter_panel import publish
from surface import rfloat

JOBS="results/collector-forecasts.csv"
COUNTS="results/collector-counts.csv"
NAMES_MODEL={"zero":"No change","early":"25 training observations","prior":"60 observations",
             "one":"One new paired scrape","guarded":"Paired scrape with agreement check"}
CONTEXTS={"isolated":"Formatter alone","combined":"With network and mapping edits"}


def data(root=ROOT):
    policy,refs,design,lock,study,after=[read(root/p) for p in (POLICY,WARM,PRIOR,LOCK,RESULT,AFTER)]
    if (policy!=rule(root) or refs["policy"]!=tag(policy) or design["reference"]!=tag(refs) or
            design["prior"]!=tag(read(root/earlier.AFTER)) or lock["design"]!=tag(design)
            or study["lock"]!=tag(lock) or study["design"]!=tag(design) or
            after["result"]!=tag(study) or after["observations"]!=66):
        raise ValueError("different scrape forecast chain")
    pre=lock["prediction"]
    pick=lock["selected"]
    truth=study["observed"]
    metrics=errors(ORDER,pick,truth,pre)
    if metrics!=study["score"] or design["model"]["job"]!=pick or design["model"]["order"]!=ORDER:
        raise ValueError("different job or validation error")
    items={}
    for i,label in enumerate(ORDER):
        k,n=label.split("/")
        r=study["measurements"][k]["cases"][n]
        if (-r["change_pp"]!=truth[i] or r["title"]!=TITLES[NAMES.index(n)]
                or r["lower"]!=r["details"]["kernel"]["lower"]):
            raise ValueError("different scrape outcome")
        items[label]=dict(title=r["title"],context=k,job=n,test=label==pick,
                          new_job=label in metrics["jobs"]["different_job"],
                          lower=r["lower"],measured=truth[i],total=-r["combined_pp"],
                          rates=design["inputs"][i],predictions={m:pre[m][i] for m in NAMES_MODEL},
                          skipped=i in pre["skipped"])
    return dict(order=ORDER,selected=pick,items=items,errors=metrics["mae_pp"],
                events=lock["probe_events"],total=study["total_events"],measured=pre["actual"],
                refit=after["observations"],names=NAMES_MODEL,contexts=CONTEXTS,
                groups={k:v["all"]["details"] for k,v in study["measurements"].items()},
                locked=tag(lock),results=tag(study))


def estimates(root,d):
    doc=data(root)
    k=d["contrast"]
    if (doc["results"]!=d["results"] or (d["reference"],d["build"])!=ARMS[k]
        or d["estimates"]!=doc["groups"][k]):
        raise ValueError("different collector group")
    guesses={r["job"]:r["predictions"]["guarded"] for r in doc["items"].values()
             if r["context"]==k and not r["test"]}
    err=mean(abs(d["jobs"][name]["kernel"]["cost_pct"]-prediction) for name,prediction in guesses.items())
    return guesses,err,("Tested the paired store with real Node Exporter requests. The model learned from 60 earlier "
                       "observations and tested "+doc["selected"]+" once. The error here excludes that test. "
                       "Both references use the first digit edit.")


def export(root=ROOT,check=False):
    doc=data(root)
    jobs=[]
    blocks=[]
    study=read(root/RESULT)
    for k,r in doc["items"].items():
        c=r["context"]
        a,b=ARMS[c]
        jobs.append(dict(case=k,reference=a,build=b,probe=r["test"],different_job=r["new_job"],
                         wrapper_per_100=r["rates"][0],other_per_100=r["rates"][1],
                         **{m+"_cost_pct":v for m,v in r["predictions"].items()},guard_skipped=r["skipped"],
                         actual_cost_pct=r["measured"],total_cost_pct=r["total"],lower_groups=r["lower"]))
        x=study["measurements"][c]
        details=x["cases"][r["job"]]["details"]
        for i,(left,right) in enumerate(zip(x["left"],x["right"],strict=True)):
            blocks.append(dict(case=k,group=i+1,reference=a,build=b,
                               before_kernel=details["kernel"]["before"][i],after_kernel=details["kernel"]["after"][i],
                               before_total=details["total"]["before"][i],after_total=details["total"]["after"][i],
                               before_trial=left,after_trial=right))
    if len(jobs)!=6 or len(blocks)!=42:
        raise ValueError("incomplete matched scrapes")
    publish(root/JOBS,jobs,check)
    publish(root/COUNTS,blocks,check)
    return doc


def report(root,parts,table):
    doc=export(root)
    selection=doc["items"][doc["selected"]]
    e=doc["errors"]
    parts+=["## Did the formatter model transfer to Node Exporter?","",
            "A real Prometheus Node Exporter answered HTTP requests within each guest. One mode collected network "
            "counters 40 times. Another requested five system collectors 20 times. A third requested all enabled "
            "collectors eight times. Each request checked HTTP status, metric names and the required collectors. "
            "The source changes and the collector modes form six combinations. Every kernel uses the same configuration.","",
            f"The model selected **{selection['title']}** ({CONTEXTS[selection['context']].lower()}). "
            f"The first two measured intervals cost {doc['events']:,} instructions. That is "
            f"{100*doc['events']/doc['total']:.3f}% of all 28 confirmation guests' workload intervals, excluding "
            "boot, earlier training, reference runs and profiles. This is a ratio of recorded events, not a timing estimate.","",
            f"For that test the model predicted {selection['predictions']['prior']:+.3f}% and observed "
            f"{doc['measured']:+.3f}%. The confirmation results below use seven fresh groups. "
            "Negative percentages mean lower cost for the paired write. The reference has the earlier digit edit in each row.",""]
    table(["Source context","Scrape","Before test","After agreement check","Kernel","With userspace","Groups lower"],
          [[CONTEXTS[r["context"]],r["title"]+(" (first test)" if r["test"] else ""),
            f"{r['predictions']['prior']:+.3f}%",f"{r['predictions']['guarded']:+.3f}%",
            f"{r['measured']:+.3f}%",f"{r['total']:+.3f}%",f"{r['lower']}/7"]
           for r in doc["items"].values()])
    parts+=["The primary score covers the five untested combinations. The second score also removes the same collector "
            "mode under the other source context. Both are mean absolute errors in percentage points. "
            "The few jobs share software, so small differences may reverse on another workload.",""]
    table(["Model","Five untested combinations","Four different-mode combinations"],
          [[name,f"{e['remaining'][m]:.4f}",f"{e['different_job'][m]:.4f}"] for m,name in NAMES_MODEL.items()])
    parts+=[f"After evaluation the model refit on {doc['refit']} observations. It did not count the first paired test "
            "as another training example. [Methods](METHODS.md#transferring-the-formatter-to-node-exporter) · "
            "[Forecast](models/collector-transfer/forecast.json) · [Predictions and results]("+JOBS+") · "
            "[All paired counts]("+COUNTS+") · [Updated coefficients](models/collector-transfer/updated.json)",""]
