#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Forecast and check the native cost of composing two Linux reporting edits."""
import argparse
from pathlib import Path
import platform
import runpy
from statistics import median
import subprocess
import tempfile
import numpy as np

import counter_code as cc
import counter_fit as cf
import counter_rows as rows
import mix_study as mix
import native_counters as old
from surface import ROOT,digest,read,rfloat,save,tag

HOME=Path("models/host-mix")
LOG=Path("logs/host-mix")
RESULT=Path("results/host-mix.json")
NAMES=("pairwrite","repeat_pair","digits","fieldmix")
CODE=("tools/host_mix.py","tools/mix_study.py",*old.CODE)
CALLS=2_400_000
RIDGE=1.0
STEPS=("plan","one","train","test","verify")


def source(root):
    candidate,patch=mix.material(root)
    plan=read(root/mix.PLAN)
    if (not plan["selected"] or cc.hashed(patch)!=plan["patch"]
            or cc.hashed(candidate)!=plan["source"] or patch!=(root/mix.PATCH).read_bytes()):
        raise ValueError("the host test must use the selected edit")
    mix.paired(root,plan,candidate,False)
    built=root/"builds/fieldmix/source"/rows.SEQ
    if built.is_file() and built.read_bytes()!=candidate:
        raise ValueError("the compiled kernel used a different source")
    common,old_functions=cc.material(root)
    body=runpy.run_path(str(root/cc.CHECKS))["body"](candidate.decode(),cc.PREFIX)
    if (root/rows.NOTES/rows.SEQ).read_text().replace(old_functions["original"],body)!=candidate.decode():
        raise ValueError("unexpected change outside the timed helper")
    funcs=dict(pairwrite=old_functions["pairwrite"],repeat_pair=old_functions["pairwrite"],
               digits=old_functions["digits"],fieldmix=body)
    harness=(root/cc.HARNESS).read_text()
    before=", ".join(cc.NAMES)
    if harness.count(before)!=1:
        raise ValueError("unknown native dispatch array")
    harness=harness.replace(before,", ".join(NAMES))
    code={}
    for layout in cc.ORDERS:
        text=common
        for name in (NAMES if layout=="forward" else NAMES[::-1]):
            text+="\n__attribute__((noinline, noclone, aligned(64)))\n"
            text+=funcs[name].replace("seq_put_decimal_ull_width",name,1)
        code[layout]=(text+"\n"+harness).encode()
    return code


def build(work,layout,code):
    if (platform.system(),platform.machine())!=("Linux","x86_64"):
        raise ValueError("requires an x86-64 Linux CPU")
    dest=work/layout
    dest.mkdir()
    (dest/"report.c").write_bytes(code)
    subprocess.run(["gcc",*cc.FLAGS,"report.c","-o","measure"],cwd=dest,check=True)
    binary=dest/"measure"
    table=subprocess.check_output(["nm","-Sn",binary],text=True).splitlines()
    symbols=[line.split() for line in table if line.split()[-1] in NAMES]
    seen=[r[-1] for r in symbols]
    sizes={r[-1]:int(r[1],16) for r in symbols}
    if (tuple(seen)!=(NAMES if layout=="forward" else NAMES[::-1])
        or len({r[0] for r in symbols})!=4 or any(int(r[0],16)%64 or r[2]!="T" for r in symbols)
        or sizes["pairwrite"]!=sizes["repeat_pair"]):
        raise ValueError("unexpected order, code folding or alignment")
    return binary,dict(code=cc.hashed(code),binary=digest(binary),symbols=symbols,sizes=sizes,
                       compiler=subprocess.check_output(["gcc","--version"],text=True).splitlines()[0],
                       target=subprocess.check_output(["gcc","-dumpmachine"],text=True).strip())


def prior(fit,row):
    # Paths already handled by pairwrite stay in the new routine. Among
    # small values only the remaining fraction can take the added path.
    effect=cf.predict(fit,row)
    if effect["pairwrite"]<=-100 or not 0<=row["fast"]<=row["small"]<=row["count"]:
        raise ValueError("invalid parent estimate or path counts")
    extra=(row["small"]-row["fast"])/max(1,row["small"])
    return rfloat(extra*100*(effect["digits"]-effect["pairwrite"])/(100+effect["pairwrite"]))


def project(groups,initial,labels):
    if set(groups)!=set(initial) or any(k not in groups or groups[k]["split"]!="train" for k in labels):
        raise ValueError("unavailable label in marginal fit")
    names=sorted(labels)
    size=len(cf.FEATURES)
    x=np.asarray([cf.traits(groups[k]) for k in names]).reshape((-1,size))
    y=np.array([labels[k]-initial[k] for k in names])
    if not np.isfinite(y).all():
        raise ValueError("invalid marginal target")
    beta=np.linalg.solve(x.T@x+RIDGE*np.eye(size),x.T@y)
    return dict(used=names,labels=tag(labels),weights=[rfloat(v) for v in beta],
                estimates={k:rfloat(initial[k]+float(beta@cf.traits(v))) for k,v in groups.items()})


def choose(groups):
    # Unit residual variance and an isotropic ridge prior. No timing labels.
    train=sorted(k for k,v in groups.items() if v["split"]=="train")
    if len(train)<2:
        raise ValueError("need two training mixes")
    x=np.asarray([cf.traits(groups[k]) for k in train])
    cov=x@x.T/RIDGE
    scores={k:rfloat(sum(cov[i,j]**2 for j in range(len(x)) if j!=i)/(1+cov[i,i]))
            for i,k in enumerate(train)}
    return min(train,key=lambda k:(-scores[k],k)),scores


def design(root,fields,code):
    archive=read(root/old.PLAN)
    parent=read(root/old.LOCK)
    index={k:dict(**rows.describe(case),split=rows.split(k)) for k,case in sorted(fields.items())}
    train=sorted(k for k,v in index.items() if v["split"]=="train")
    if (index!=archive["groups"] or tag(archive)!=parent["plan"]
        or sorted(parent["model"]["train"])!=train or len(train)!=12):
        raise ValueError("changed field partition or parent training model")
    pick,scores=choose(index)
    return dict(variant=tag(read(root/mix.PLAN)),parent=tag(parent),groups=index,terms=cf.FEATURES,
                code={n:digest(root/n) for n in CODE},sources={k:cc.hashed(v) for k,v in code.items()},
                flags=cc.FLAGS,layout=cc.ORDERS,order=NAMES,schedule=cc.SCHEDULE,cycles=old.CYCLES,
                blocks=old.GROUPS,calls=CALLS,job=pick,scores=scores,penalty=RIDGE,
                initial={k:prior(parent["model"],row) for k,row in index.items()},
                target="CPU time per field relative to the mean of two separately placed copies of pairwrite",
                primary="Median ratio of one replay of each of 28 reserved samples in each of 16 sweeps",
                control="Compare paired-write copies. Require lower cost in both layouts and median savings exceeding both 1% and median absolute control change.",
                errors="Mean absolute error across the 28 reserved mixes, weighted equally. Compare zero, source prior, one and twelve observations.",
                limit="These are repeated guest field mixes, including earlier parent measurements. Only the new composed routine has unseen timings.")


def observe(root,plan,fields,binaries,keys,write):
    records={}
    data={k:[] for k in keys}
    for order in cc.ORDERS:
        proof=tag(read(root/LOG/(order+".json")))
        for cycle in range(old.CYCLES):
            for k in sorted(keys,key=lambda s:cc.hashed(f"{s}|{order}|{cycle}".encode())):
                start=old.prefix(k,order,cycle)
                filename=f"{k.replace('/','-')}-{order}-{cycle}.json"
                path=root/LOG/"samples"/filename
                meta=dict(case=k,layout=order,cycle=cycle,start=start,program=proof,
                          input=tag(plan["groups"][k]),calls=CALLS,groups=old.GROUPS)
                if write and not path.exists():
                    sample=cc.run(binaries[order],fields[k],start,CALLS,old.GROUPS)
                    cc.parse(sample,fields[k],start,CALLS,old.GROUPS)
                    save(path,dict(meta=meta,**sample))
                sample=read(path)
                if sample["meta"]!=meta:
                    raise ValueError("different native input or program")
                records[filename]=tag(sample)
                for group in cc.parse(sample,fields[k],start,CALLS,old.GROUPS):
                    # counter_code.parse decodes the four numeric slots using
                    # the parent study's names. Rebind by dispatch position.
                    data[k].append({name:group[src]["ns"]/group[src]["calls"]
                                    for src,name in zip(cc.NAMES,NAMES,strict=True)})
    return data,records


def summary(data):
    if len(data)!=16 or any(set(row)!=set(NAMES) or min(row.values())<=0 for row in data):
        raise ValueError("incomplete native comparison")
    def series(field):
        def ratio(s):
            ref=(s["pairwrite"]+s["repeat_pair"])/2
            if field=="control":
                return 100*(s["repeat_pair"]/s["pairwrite"]-1)
            return 100*(s["fieldmix"]/(ref if field=="paired" else s["digits"])-1)
        values=[ratio(s) for s in data]
        return dict(cost_pct=rfloat(median(values)),lower=sum(v<0 for v in values),
                    median_abs=rfloat(median(map(abs,values))),minimum=rfloat(min(values)),maximum=rfloat(max(values)),
                    layouts=[rfloat(median(j)) for j in (values[:8],values[8:])])
    return {k:series(k) for k in ("paired","digits","control")}


def score(plan,samples,records,predictions):
    groups=plan["groups"]
    keys=[k for k,row in groups.items() if row["split"]=="reserved"]
    if len(keys)!=28 or set(samples)!=set(groups):
        raise ValueError("incomplete reserved native comparison")
    matched={k:summary(rows) for k,rows in samples.items()}
    actual={k:matched[k]["paired"]["cost_pct"] for k in keys}
    errors={method:rfloat(sum(abs(actual[k]-v[k]) for k in keys)/len(keys))
            for method,v in predictions.items()}
    totals=[{n:sum(samples[k][j][n]*groups[k]["count"] for k in keys) for n in NAMES} for j in range(16)]
    aggregate=summary(totals)
    threshold=max(1.,aggregate["control"]["median_abs"])
    passed=(aggregate["paired"]["cost_pct"]<-threshold and max(aggregate["paired"]["layouts"])<0)
    return dict(plan=tag(plan),trials=records,rows=matched,errors=errors,predictions=predictions,
                totals=aggregate,sweeps=totals,threshold=threshold,passed=passed,
                held_out=len(keys),fields=sum(groups[k]["count"] for k in keys))


def study(mode,root=ROOT,rebuild=False):
    stage=STEPS.index(mode)
    fields=rows.cases(root)
    code=source(root)
    plan=design(root,fields,code)
    groups=plan["groups"]
    samples=root/LOG/"samples"
    if not (root/HOME/"plan.json").exists() and samples.exists():
        raise ValueError("timings present before design")
    old.pin(root/HOME/"plan.json",plan,stage==0)
    print("First native sample",plan["job"],tag(plan),flush=True)
    if stage==0:
        return plan
    train=[k for k,v in groups.items() if v["split"]=="train"]
    keys=[[plan["job"]],[k for k in train if k!=plan["job"]],[k for k in groups if k not in train]]
    values,logs={},{}
    forecasts={"zero":{k:0. for k in groups},"source":plan["initial"]}
    with tempfile.TemporaryDirectory() as tmp:
        binaries={}
        for layout in cc.ORDERS:
            tip=root/LOG/(layout+".json")
            if stage!=4 or rebuild:
                binaries[layout],receipt=build(Path(tmp),layout,code[layout])
                old.pin(tip,receipt,stage==1)
            if read(tip)["code"]!=plan["sources"][layout]:
                raise ValueError("native source differs")
        for i,step in enumerate(("one","train","test"),1):
            dest=root/HOME/(step+".json")
            if i<3 and not dest.exists():
                allowed={k.replace("/","-") for group in keys[:i] for k in group}
                if any(p.name.rsplit("-",2)[0] not in allowed for p in samples.glob("*.json")):
                    raise ValueError("additional timing observed before forecast")
            batch,receipts=observe(root,plan,fields,binaries,keys[i-1],i==stage)
            values.update(batch)
            logs.update(receipts)
            if i<3:
                y={k:summary(v)["paired"]["cost_pct"] for k,v in values.items()}
                fit=project(groups,plan["initial"],y)
                forecasts[step]=fit["estimates"]
                evidence=dict(plan=tag(plan),logs=tag(logs),fit=fit)
                old.pin(dest,evidence,i==stage)
                print("Forecast",step,len(y),tag(evidence),flush=True)
                if i==stage:
                    return evidence
    if {p.name for p in samples.glob("*.json")}!=set(logs):
        raise ValueError("unknown or missing trial")
    result=score(plan,values,logs,forecasts)
    old.pin(root/RESULT,result,mode=="test")
    observed={k:dict(v,split="train") for k,v in groups.items() if v["split"]!="control"}
    y={k:result["rows"][k]["paired"]["cost_pct"] for k in observed}
    after=project(observed,{k:plan["initial"][k] for k in observed},y)
    old.pin(root/HOME/"after.json",dict(result=tag(result),fit=after),mode=="test")
    print("Totals",result["totals"],"Errors",result["errors"],"Passed",result["passed"],flush=True)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=STEPS)
    p.add_argument("--rebuild",action="store_true")
    args=p.parse_args()
    study(args.mode,ROOT,args.rebuild)
