#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Transfer to matched kernel pairs on a new x86-64 configuration."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import applications as apps
import exporter
import postgres
from learn import identity, ledger, signed_delta
from surface import ROOT, amount, compare_runtime, read, rfloat, save, tag
from noentry import TARGET, REF, TEACHER, source_control

from typing import NamedTuple


class Experiment(NamedTuple):
    reference:str
    candidate:str
    folder:str

    @property
    def models(self):
        return ROOT/"models"/self.folder

    @property
    def results(self):
        return ROOT/"results"/self.folder

    @property
    def plan(self):
        return ROOT/"config"/(self.folder+".json")


PLAIN=Experiment(REF,TARGET,"entry-apps")
WIDE=Experiment("broadbase","broadopt","wide-apps")
SUITES={"applications":(list(apps.JOBS),list(apps.TITLES),apps.get),
        "exporter":(list(exporter.NAMES),list(exporter.TITLES),exporter.get),
        "postgres":(list(postgres.JOBS),list(postgres.TITLES),postgres.get)}


def transfer(matrix,teacher,observed):
    """Use a frozen teacher matrix, with labels only for the observed prefix."""
    a=np.asarray(matrix,dtype=float)
    t=np.asarray(teacher,dtype=float)
    y=np.asarray(observed,dtype=float)
    if (t.ndim!=1 or y.ndim!=1 or not 0<len(y)<=len(t) or a.shape!=(len(t),len(y))
            or any(not np.isfinite(v).all() for v in [a,t,y])):
        raise ValueError("incorrect transfer dimensions or labels")
    return t+a@(y-t[:len(y)])


def protocol(group=PLAIN):
    d=read(group.plan)
    if ((d["reference"],d["candidate"],d["teacher"])!=(group.reference,group.candidate,TEACHER)
       or d["panels"]!=list(SUITES) or d["pairs"]!=7):
        raise ValueError("configuration control design changed")
    return d


def previous(suite,group=PLAIN):
    if suite=="applications":
        first=read(ROOT/"models"/group.candidate/"released.json")
        record=next(e for e in ledger(ROOT) if e["build"]==group.candidate)
        if record["update"]["model"]!=tag(first) or len(first["labels"])!=35:
            raise ValueError("alternate-configuration fit is unregistered")
        return first
    index=list(SUITES).index(suite)
    prior=list(SUITES)[index-1]
    check=evaluate(prior,check=True,group=group)
    data=read(group.models/prior/"released.json")
    expected=35+sum(len(SUITES[name][0]) for name in list(SUITES)[:index])
    if data["evaluation"]!=tag(check) or len(data["labels"])!=expected:
        raise ValueError("unscored application observations")
    return data


def forecast(suite,group=PLAIN):
    jobs,titles,_=SUITES[suite]
    d=protocol(group)
    below=previous(suite,group)
    control=identity(ROOT,group.reference)
    image=identity(ROOT,group.candidate)
    traced=identity(ROOT,TEACHER)
    source_control(image,traced,control)
    models=ROOT/"models"/suite/TEACHER
    fixed=read(models/"forecast.json")
    scores=read(ROOT/"results"/suite/TEACHER/"scores.json")
    learned=read(models/"released.json")
    if suite=="postgres":
        binding=read(postgres.MODELS/"lock.json")
        panel=read(postgres.RESULTS/"panel.json")
        if (binding["forecasts"][TEACHER]!=tag(fixed) or scores["lock"]!=tag(binding) or
                panel["lock"]!=tag(binding) or panel["scores"][TEACHER]!=tag(scores)):
            raise ValueError("database comparison differs from its published record")
    order=below["order"]+jobs
    if (fixed["order"]!=order or fixed["train"]!=below["order"] or learned["train"]!=order
            or learned["order"]!=order or scores["forecast"]!=tag(fixed)
            or learned["evaluation"]!=tag(scores) or learned["labels"][:len(below["labels"])]!=fixed["labels"]
            or any(learned["labels"][i]!=scores["cases"][n]["change_pp"]
                   for i,n in enumerate(jobs,len(below["order"])))
            or fixed.get("image",fixed.get("candidate"))!=traced["image"]):
        raise ValueError("unable to verify the earlier observations or transfer matrix")
    predicted=transfer(fixed["A"],learned["labels"],below["labels"])
    cases={}
    for i,n in enumerate(jobs,len(below["order"])):
        cases[n]=dict(title=titles[i-len(below["order"])],predicted_pp=rfloat(predicted[i]),
                      teacher_pp=learned["labels"][i])
    return dict(build=group.candidate,reference=control["image"],image=image["image"],suite=suite,
                teacher=traced["image"],earlier=tag(learned),weights=tag(fixed["A"]),input=tag(below),
                protocol=tag(d),order=order,train=below["order"],labels=below["labels"],
                cases=cases,pairs=d["pairs"])


def freeze(suite,group=PLAIN):
    dest=group.models/suite/"forecast.json"
    if not dest.exists() and any((ROOT/"logs"/suite/group.candidate).glob("p*/trial.json")):
        raise ValueError("observations without a prior lock")
    doc=forecast(suite,group)
    save(dest,doc)
    print("Configuration transfer locked for",suite,"using",len(doc["train"]),"labels",tag(doc),flush=True)


def pair(suite,i,runtime=None,group=PLAIN):
    jobs,_,get=SUITES[suite]
    order=(group.reference,group.candidate) if i%2 else (group.candidate,group.reference)
    with ThreadPoolExecutor(2) as pool:
        both={k:pool.submit(get,k,f"{group.candidate}/p{i:02d}-{k}",runtime) for k in order}
        a,b=both[group.reference].result(),both[group.candidate].result()
    compare_runtime(a,b)
    if group==WIDE:
        from schema_probe import cross_check
        cross_check(get("base","r1"),a)
    else:
        compare_runtime(get("base","r1"),a)
    if any(list(t["cases"])!=["noop",*jobs] for t in (a,b)):
        raise ValueError("unexpected application order")
    return a,b


def measure(suite,runtime,group=PLAIN):
    locked=read(group.models/suite/"forecast.json")
    if locked!=forecast(suite,group):
        raise ValueError("different prediction before measurement")
    for i in range(1,locked["pairs"]+1):
        pair(suite,i,runtime,group)
        print("Alternate configuration",suite,"pair",i,"checked",flush=True)


def evaluate(suite,check=False,group=PLAIN):
    jobs,_,_=SUITES[suite]
    plan=forecast(suite,group)
    if plan!=read(group.models/suite/"forecast.json"):
        raise ValueError("different prediction at scoring")
    before,after=zip(*(pair(suite,i+1,group=group) for i in range(plan["pairs"])))
    raw=[]
    for rows in (before,after):
        x,y=[np.vstack([amount(t,jobs,k) for t in rows]) for k in ("kernel","user")]
        raw.append((x,x+y))
    (x,u),(y,v)=raw
    def describe(a,b,c,d):
        delta=signed_delta(a,b)
        combined=signed_delta(c,d)
        return dict(change_pp=rfloat(np.median(delta)),combined_pp=rfloat(np.median(combined)),
                    min_pp=rfloat(delta.min()),max_pp=rfloat(delta.max()),lower_count=int((delta>0).sum()),
                    runs=[rfloat(k) for k in delta],combined_runs=[rfloat(k) for k in combined],
                    before=a.astype(int).tolist(),after=b.astype(int).tolist())
    cases={n:dict(**plan["cases"][n],**describe(x[:,i],y[:,i],u[:,i],v[:,i])) for i,n in enumerate(jobs)}
    def error(key):
        return rfloat(np.mean([abs(v["change_pp"]-v.get(key,0)) for v in cases.values()]))
    report=dict(build=group.candidate,suite=suite,forecast=tag(plan),pairs=plan["pairs"],cases=cases,
                reference=plan["reference"],image=plan["image"],teacher=plan["teacher"],trained=len(plan["train"]),
                all=describe(x.sum(1),y.sum(1),u.sum(1),v.sum(1)),
                compare=[tag(t) for t in before],candidate=[tag(t) for t in after],
                mae_pp=error("predicted_pp"),teacher_mae_pp=error("teacher_pp"),zero_mae_pp=error(None))
    dest=group.results/(suite+".json")
    def record(path,doc):
        if check:
            if doc!=read(path):
                raise ValueError("different configuration transfer result")
        else:
            save(path,doc)
    record(dest,report)
    observed=plan["labels"]+[cases[n]["change_pp"] for n in jobs]
    source=read(ROOT/"models"/suite/TEACHER/"released.json")
    fitted=transfer(source["A"],source["labels"],observed)
    model=dict(build=group.candidate,order=plan["order"],labels=observed,teacher=tag(source),
               measured_shift=[rfloat(a-b) for a,b in zip(observed,source["labels"])],
               fitted_pp=[rfloat(n) for n in fitted],weights=tag(source["A"]),evaluation=tag(report))
    record(group.models/suite/"released.json",model)
    if not check:
        print("Scored",suite,report["all"]["change_pp"],"MAE",report["mae_pp"],flush=True)
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite",choices=list(SUITES))
    p.add_argument("runtime",type=Path)
    p.add_argument("steps",nargs="+",choices=["freeze","measure","evaluate"])
    p.add_argument("--wide",action="store_true")
    a=p.parse_args()
    group=WIDE if a.wide else PLAIN
    for step in a.steps:
        if step=="freeze":
            freeze(a.suite,group)
        elif step=="measure":
            measure(a.suite,a.runtime,group)
        else:
            evaluate(a.suite,group=group)
