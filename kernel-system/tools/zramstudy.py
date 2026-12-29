#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Hold the whole kernel fixed and learn from one changed loadable module."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import io
import csv
from pathlib import Path
from statistics import median
import numpy as np

import components_map
from learn import ledger,append,units,identity
from surface import ROOT,read,save,tag,digest,load_gz,rfloat
import zramdata as zd
import zramguest as guest
from zpages_check import CONTROL,KEY,SOURCE,MODULE,CHECKS,PATCH,action,expected

LOCK="models/zpages/transfer.json"
INPUT="results/zpages"
SCORE=INPUT+"/evaluation.json"
LEARNED="models/zpages/after.json"
FEATURES=["pages","entered","saved_steps"]
BUILDS=(CONTROL,KEY)


def matrix(inputs,order):
    n=np.array([[inputs[k][f] for f in FEATURES] for k in order],dtype=float)
    if len(n)==0 or n.shape[1]!=3 or np.any(n[:,0]<=0) or np.any(n<0):
        raise ValueError("invalid page features")
    return n/n[:,0:1]


def response(before,after):
    if len(before)!=len(after) or not before or min([*before,*after])<=0:
        raise ValueError("incomplete direct I/O pairs")
    values=[100*(1-b/a) for a,b in zip(before,after)]
    return dict(change_pp=rfloat(median(values)),runs=[rfloat(v) for v in values],
                lower=sum(b<a for a,b in zip(before,after)),before=before,after=after)


def value(t,k,mode="write",field="kernel"):
    return t["cases"][k+"-"+mode][field]


def jobs_summary(pairs,order):
    result={}
    for mode in ("write","read"):
        result[mode]={}
        for field in ("kernel","total"):
            a,b=[[sum(value(p[side],k,mode,field) for k in order) for p in pairs] for side in range(2)]
            result[mode][field]=response(a,b)
    return result


def fit(pairs,features,order):
    x=matrix(features,order)
    if np.linalg.matrix_rank(x)!=len(FEATURES):
        raise ValueError("insufficiently diverse calibration pages")
    labels=[median([value(a,k)-value(b,k) for a,b in pairs])/features[k]["pages"] for k in order]
    w=np.linalg.lstsq(x,np.array(labels,dtype=float),rcond=None)[0]
    if not np.isfinite(w).all():
        raise ValueError("invalid fit")
    return dict(order=list(order),features=FEATURES,labels=[rfloat(n) for n in labels],
                coefficients=[rfloat(n) for n in w])


def predict(fit,features,reference,order):
    if fit["features"]!=FEATURES or set(fit["order"])&set(order):
        raise ValueError("previously measured job appeared as an unseen target")
    estimates=matrix(features,order)@np.asarray(fit["coefficients"],dtype=float)
    out={}
    for n,k in enumerate(order):
        total=value(reference,k)
        amount=estimates[n]*features[k]["pages"]
        out[k]=dict(change_pp=rfloat(100*amount/total),saved=rfloat(amount),baseline=total)
    return out


def materialize(root,write,path,value):
    if write:
        save(root/path,value)
    if read(root/path)!=value:
        raise ValueError("module result changed "+path)


def pair(lab,group,i,jobs,trace=False,workers=2):
    order=BUILDS if i%2 else BUILDS[::-1]
    with ThreadPoolExecutor(workers) as pool:
        tasks={k:pool.submit(lab.visit,k,f"{group}-{i:02d}-{k}",jobs,trace) for k in order}
        a,b=[tasks[k].result() for k in BUILDS]
    if a["checks"]!=b["checks"] or a["image"]!=b["image"]:
        raise ValueError("different device output, compressed size or boot image")
    if lab.programs and not trace:
        d=jobs_summary([(a,b)],jobs)["write"]["kernel"]
        print(group,i,round(d["change_pp"],4),"percent fewer kernel instructions during writes",flush=True)
    return a,b


def reference(lab,workers):
    spec=zd.design()
    experiments=[pair(lab,"probe",i+1,list(zd.PROBES),workers=workers)
                 for i in range(spec["probe_pairs"])]
    original=lab.visit(CONTROL,"reference",guest.PANEL)
    fields=lab.manifest["images"]
    model=fit(experiments,fields,list(zd.PROBES))
    model.update(design=tag(spec),inputs=tag(lab.manifest),environment=tag(lab.env),
                 probes=[[tag(t) for t in p] for p in experiments],original=tag(original),
                 raw={k:jobs_summary(experiments,[k]) for k in zd.PROBES},
                 predictions=predict(model,fields,original,guest.PANEL))
    return model,original


def freeze(lab,workers=2):
    if not (lab.root/LOCK).exists() and any((lab.root/"logs"/KEY).glob("test-*/trial.json")):
        raise ValueError("candidate outcomes without a forecast")
    model,original=reference(lab,workers)
    materialize(lab.root,lab.programs,LOCK,model)
    if lab.programs:
        print("Locked",tag(model),model["coefficients"],flush=True)
    return model,original


def profiles(lab,workers,expected_checks):
    values=pair(lab,"profile",1,guest.PANEL,True,workers)
    trace={}
    for t in values:
        if t["checks"]!=expected_checks:
            raise ValueError("profile readback or accounting changed")
        key=t["build"]
        names=lab.builds[key][2]
        functions={}
        for job in guest.PANEL:
            for name,v in t["calls"][job].items():
                functions.setdefault(name,dict(**names[name],hits={}))["hits"][job]=v
        trace[key]=dict(trial=tag(t),functions=functions)
    return trace


def evaluate(lab,model,original,workers=2):
    fields=lab.manifest["images"]
    n=zd.design()["pairs"]
    pairs=[pair(lab,"test",i+1,guest.PANEL,workers=workers) for i in range(n)]
    if any(a["checks"]!=original["checks"] for a,b in pairs):
        raise ValueError("different answers between pairs")
    # An accidental marker switch would mix user work from two separate windows.
    for job in guest.PANEL:
        for phase in guest.PHASES:
            raw=[value(t,job,phase,"user") for p in pairs for t in p]
            if min(raw)<0.9*median(raw) or max(raw)>1.1*median(raw):
                raise ValueError("unexpected user event variation in "+job+" "+phase)
    details={}
    actual=[]
    errors=[]
    for k in guest.PANEL:
        report=jobs_summary(pairs,[k])
        predicted=model["predictions"][k]["change_pp"]
        measured=report["write"]["kernel"]["change_pp"]
        if k in zd.REAL:
            errors.append(abs(predicted-measured))
            actual.append(abs(measured))
        details[k]=dict(title=zd.JOBS[k][1],predicted_pp=predicted,control=k in zd.CHECKS,
                        **report,**fields[k],compressed=original["checks"][k]["compressed"])
    groups=dict(real=list(zd.REAL),without_volume=[k for k in zd.REAL if k!="volume"],
                dense=[k for k in zd.REAL if not fields[k]["same"]],controls=list(zd.CHECKS))
    if len(groups["dense"])<3:
        raise ValueError("insufficient dense control workloads")
    doc=dict(pairs=n,prediction=tag(model),cases=details,
             trials=[[tag(t) for t in p] for p in pairs],
             groups={g:dict(jobs=ks,**jobs_summary(pairs,ks)) for g,ks in groups.items()},
             mae_pp=rfloat(np.mean(errors)),zero_mae_pp=rfloat(np.mean(actual)))
    materialize(lab.root,lab.programs,SCORE,doc)
    # Only this point sees the test outcomes. Retain equal weight per job in the revised fit.
    new=fit(pairs,fields,guest.PANEL)
    names=model["order"]+new["order"]
    labels=model["labels"]+new["labels"]
    updated=np.linalg.lstsq(matrix(fields,names),np.asarray(labels,dtype=float),rcond=None)[0]
    after=dict(order=names,labels=labels,features=FEATURES,coefficients=[rfloat(v) for v in updated],
               parent=tag(model),evaluation=tag(doc))
    materialize(lab.root,lab.programs,LEARNED,after)
    traces=profiles(lab,workers,original["checks"])
    materialize(lab.root,lab.programs,INPUT+"/traces.json",traces)
    return doc,after,traces


def module_diff(root):
    states=[]
    for key in BUILDS:
        table=load_gz(root/"builds"/key/"index.json.gz")
        rows=sorted(v for v in table["symbols"] if v[-1]==MODULE)
        states.append(rows)
    by_name=[{r[0]:r for r in v if sum(t[0]==r[0] for t in v)==1} for v in states]
    result=[]
    for n in sorted(set(by_name[0])|set(by_name[1])):
        a,b=[v.get(n) for v in by_name]
        if a and b and a[3]==b[3]:
            continue
        if (a or b)[1]!=SOURCE:
            continue
        result.append(dict(name=n,path=SOURCE,before=a[3] if a else 0,after=b[3] if b else 0,
                           old_line=a[2] if a else None,new_line=b[2] if b else None))
    return dict(module=MODULE,counts=list(map(len,states)),index=[tag(v) for v in states],resized=result)


def paired_identities(root,baseline,candidate):
    for name in ("image","elf","config","release_sha","compiler","build_id","objects"):
        if baseline[name]!=candidate[name]:
            raise ValueError("unmatched zram comparison "+name)
    a,b=baseline["modules"],candidate["modules"]
    ua,ub=[components_map.verify(root,k)[0] for k in BUILDS]
    if (set(a)!=set(b) or {n for n in b if a[n]!=b[n]}!={MODULE}
        or baseline["changed"] or candidate["changed"]!=[SOURCE] or
        ua["parts"]!=ub["parts"] or ua["graph"]!=ub["graph"]):
        raise ValueError("require exactly one changed module and the same build inputs")
    check=read(root/CHECKS)
    source=load_gz(root/"config/release.json.gz")["files"][SOURCE][1]
    if (check["combinations"]!=expected() or check["count"]!=sum(expected().values()) or
        check["original"]!=source or check["changed"]!=candidate["delta"][SOURCE] or
        check["patch"]!=digest(root/PATCH) or check["tests"]!=digest(root/"tests/zram-pages.c")):
        raise ValueError("classifier expectations or source version differ")
    return dict(baseline=a[MODULE],candidate=b[MODULE],unchanged=len(a)-1,graph=ua["graph"],
                release=source,edited=candidate["delta"][SOURCE],checks=check["count"])


def linked_files(root):
    import zdrive
    items=[zdrive.PROTOCOL,*zdrive.FILES,zd.PROTOCOL,guest.INIT,guest.IO,"config/broad.config","config/runtime.json",
           "config/manifest.json","tests/zram-pages.c","tools/zramguest.py","tools/zramstudy.py",
           "tools/zramdata.py","tools/zpages_check.py","tools/counter.c",
           "tools/native_pages.py","tests/zram-host.c",
           "notes/devices/cramfs.gz","notes/volumes/erofs.gz",
           str(components_map.path(root,KEY).relative_to(root))]
    return items+[str(f.relative_to(root)) for f in sorted((root/zd.SCOPE).iterdir()) if f.is_file()]


def flat(root,doc,write):
    stream=io.StringIO()
    out=csv.writer(stream)
    out.writerow(["job","title","control","step","pair","bytes","pages","uniform","codec",
                  "reference_kernel","candidate_kernel","reference_total","candidate_total","kernel_cost_pct"])
    for job,item in doc["cases"].items():
        for phase in guest.PHASES:
            a,b=item[phase]["kernel"],item[phase]["total"]
            for i,v in enumerate(a["runs"]):
                out.writerow([job,item["title"],int(item["control"]),phase,i+1,item["bytes"],
                              item["pages"],item["same"],item["codec"],a["before"][i],
                              a["after"][i],b["before"][i],b["after"][i],-v])
    path=root/INPUT/"matched.csv"
    raw=stream.getvalue().encode()
    if write and not path.exists():
        path.write_bytes(raw)
    if path.read_bytes()!=raw:
        raise ValueError("different zram pair table")


def register(root=ROOT):
    if not any(e["build"]==CONTROL for e in ledger(root)):
        raise ValueError("missing wider reference")
    before,candidate=[identity(root,key) for key in BUILDS]
    settings=read(root/"config/actions.json")[KEY]
    if settings!=action():
        raise ValueError("different authored intervention")
    controlled=paired_identities(root,before,candidate)
    materialize(root,True,INPUT+"/identity.json",controlled)
    binary=module_diff(root)
    materialize(root,True,INPUT+"/module.json",binary)
    lab=guest.Guest(root)
    model,reference=freeze(lab)
    doc,after,traces=evaluate(lab,model,reference)
    flat(root,doc,True)
    info=dict(role="module",parent=CONTROL,image=candidate["image"],index=candidate["index_hash"],
              config=candidate["config"],changed=candidate["changed"],spec=tag(settings),
              tests=units(root,KEY),module=tag(controlled),forecast=tag(model),outcomes=tag(doc),
              model=tag(after),traces=tag(traces),binary=tag(binary))
    import native_pages
    import zdrive
    info["mounted"]=zdrive.registered(root)
    conditions=[False]
    if (root/native_pages.name(native_pages.PLAN,True)).exists():
        conditions.append(True)
    info["native"]={native_pages.name(native_pages.RESULT,busy).stem:
                    tag(native_pages.study(root=root,busy=busy)) for busy in conditions}
    step=append(root,KEY,info)
    print("Ledger",step["number"],KEY,step["hash"],"real median savings",
          doc["groups"]["real"]["write"]["kernel"]["change_pp"],flush=True)
    return doc


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("steps",choices=["check","freeze","measure","register"],nargs="+")
    p.add_argument("--busybox",type=Path)
    p.add_argument("--counter",type=Path)
    p.add_argument("-j",type=int,choices=[1,2],default=2)
    args=p.parse_args()
    if "check" in args.steps:
        data=[identity(ROOT,k) for k in BUILDS]
        print(paired_identities(ROOT,*data))
        print(module_diff(ROOT)["resized"])
    if "freeze" in args.steps or "measure" in args.steps:
        if not args.busybox or not args.counter:
            p.error("provide the pinned BusyBox binary and QEMU counter")
        lab=guest.Guest(ROOT,guest.tools(args.work,args.busybox.resolve(),args.counter.resolve()))
        model,ref=freeze(lab,args.j)
        if "measure" in args.steps:
            doc,_,_=evaluate(lab,model,ref,args.j)
            flat(ROOT,doc,True)
            print("Real writes",doc["groups"]["real"]["write"]["kernel"]["change_pp"],
                  "percentage points of savings. MAE",doc["mae_pp"],flush=True)
    if "register" in args.steps:
        register()
