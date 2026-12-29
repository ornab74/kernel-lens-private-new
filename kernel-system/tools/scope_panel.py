#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Show four frozen workload forecasts and the direction of their measured errors."""
from pathlib import Path

from counter_panel import publish
from entry_scope import HOME,DOC,ARMS,FNS,score
from surface import ROOT,cases,read,tag

TABLE=Path("results/entry-scope.csv")
LABELS={"binary":"Both resized functions","direct":"Edited definition only"}
MODELS=[f+"/"+p for f in ARMS for p in ARMS]+["zero"]


def data(root=ROOT):
    home=root/HOME
    plan,design,lock=[read(home/file) for file in ("plan.json","design.json","forecast.json")]
    result=read(root/DOC)
    receipt=root/"analysis/entry-scope/correction.json"
    if receipt.exists():
        change=read(receipt)
        initial=read(receipt.with_name("initial-design.json"))
        a,b=initial.copy(),design.copy()
        old,current=a.pop("scripts"),b.pop("scripts")
        code=change["script"]
        if (a!=b or change["identical_without_code_digest"]!=tag(a) or
                change["initial"]!=tag(initial) or change["corrected"]!=tag(design)
                or code!="tools/entry_scope.py" or old[code]!=change["before"]
                or current[code]!=change["after"] or set(old)!=set(current)
                or any(old[name]!=current[name] for name in old if name!=code)):
            raise ValueError("selection changed after the order check")
    if (tag(plan)!=design["plan"] or tag(design)!=lock["design"] or set(lock["fits"])!=set(MODELS[:-1]) or
            score(design,lock,read(root/"results/formatter-kernel.json"))!=result):
        raise ValueError("inconsistent comparison of function definitions")
    tasks={r["id"]:r for r in cases() if r["split"]!="control"}
    if (design["order"]!=list(tasks) or design["reserved"]!=[n for n,r in tasks.items() if r["split"]=="holdout"]
            or design["remaining"]!=[n for n in tasks if not any(n in v for v in design["selection"].values())]):
        raise ValueError("test membership changed")
    jobs={}
    for n,r in tasks.items():
        calls=[design["calls"][n][fn] for fn in FNS]
        jobs[n]=dict(**result["jobs"][n],title=r["title"],reserved=n in design["reserved"],
                     remaining=n in design["remaining"],calls=calls,
                     status={k:fit["cases"][n]["status"] for k,fit in lock["fits"].items()})
    return dict(arms=LABELS,models=MODELS,probes=design["selection"],events={k:v["events"] for k,v in lock["probes"].items()},
                functions=design["source"]["definitions"],errors=result["mae_pp"],jobs=jobs,
                remaining=len(design["remaining"]),lock=tag(lock),results=tag(result))


def rows(d):
    for n,job in d["jobs"].items():
        for model in MODELS:
            f,p=model.split("/") if model!="zero" else ("zero","none")
            yield dict(job=n,title=job["title"],reserved=job["reserved"],outside_both=job["remaining"],
                       decimal_hits=job["calls"][0],hex_hits=job["calls"][1],
                       features=f,selection=p,probed=n in d["probes"].get(p,[]),
                       paired_instructions=d["events"].get(p,0),status=job["status"].get(model,"baseline"),
                       forecast_cost_pct=job["predicted"][model],measured_cost_pct=job["actual"],
                       absolute_error_pp=job["absolute"][model])


def export(root=ROOT,check=False):
    doc=data(root)
    publish(root/TABLE,list(rows(doc)),check)
    return doc


def report(root,parts,table):
    d=export(root)
    n=d["remaining"]
    parts+=["### Which changed functions should guide testing?","",
        "The decimal edit also changed the size of a hexadecimal routine in the same C file. "
        "The compiler assigned a different entry line to that routine even though its definition stayed byte-identical. "
        "We tested both possible sets of features against the same later seven pairs of release and patched kernels.",""]
    table(["Routine","C definition","Binary bytes","Compiler entry line"],
          [[f"`{name}`","Edited" if v["changed"] else "Unchanged",
            " → ".join(map(str,v["size"]))," → ".join(map(str,v["entry"]))] for name,v in d["functions"].items()])
    table(["Rule for choosing four tests","Selected workloads","Instructions in both guests"],
          [[LABELS[k],", ".join(d["probes"][k]),f"{d['events'][k]:,}"] for k in ARMS])
    parts+=["Both fits used each set of four measurements. Comparing fits down a column of estimates with the same "
            "test set isolates the change in features. Comparing different test sets includes measurement variation. "
            "The instruction totals exclude the control interval and guest startup. Lower mean absolute error is better.",""]
    table(["Model features","Selection rule","Ten reserved jobs, pp",f"All {n} jobs outside both sets, pp"],
          [[*(list(map(LABELS.get,k.split("/"))) if k!="zero" else ["Zero change","None"]),
            *(f"{d['errors'][s][k]:.5f}" for s in ("reserved","remaining"))] for k in MODELS])
    parts+=["The same function can compile differently without a textual edit. "
            "A comparison on this one change cannot determine a general rule for filtering such functions.","",
            "[Original plan](models/entry-scope/plan.json) · [Both selections](models/entry-scope/design.json) · "
            "[Frozen weights](models/entry-scope/forecast.json) · [Workload costs](results/entry-scope.csv)",""]


if __name__=="__main__":
    print(export()["errors"])
