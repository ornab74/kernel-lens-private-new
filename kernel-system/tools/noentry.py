#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""An x86-64 matched configuration control without function-entry tracing.

Direct costs come only from the control builds. The cross-configuration
response model keeps its teacher's original trace features as a fixed proxy.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import numpy as np
from deps import check_objects, settings
from learn import identity, units, append, ledger, check_audit, summary, score
from run import boot
from surface import ROOT, BASE, Surface, amount, trial, read, compare_runtime, save, tag, digest, load_gz

REF, TARGET, TEACHER = "plainbase","plainopt","tuned"


def configure(key, root=ROOT):
    p=root/"config/actions.json"
    specs=read(p)
    protocol=read(root/"config/entry-control.json")
    conf=[settings(root/"config"/n) for n in ["linux.config","plain.config"]]
    if (conf[0].get("CONFIG_FUNCTION_TRACER")!="y" or
        conf[1].get("CONFIG_FUNCTION_TRACER")!="n" or
        conf[1].get("CONFIG_FUNCTION_PROFILER","n")!="n" or
        any(c.get("CONFIG_KUNIT")!="y" for c in conf)):
        raise ValueError("entry instrumentation control is not configured")
    if (protocol["teacher"]!=TEACHER or protocol["candidate"]!=TARGET or
        protocol["reference"]!=REF or protocol["pairs"]<7):
        raise ValueError("wrong configuration control")
    if key==REF:
        action=dict(title="No entry hooks · original",files=[],group="Configuration control",
                    description="Original source with function-entry tracing and its dependent options disabled. "
                                "Use this kernel as the reference for the matching optimized build.",
                    contract="Run the common output checks, KUnit, and two-CPU audit without collecting function profiles.")
    elif key==TARGET:
        donor=specs[TEACHER]
        action=dict(title="No entry hooks · optimized",files=donor["files"],members=donor["members"],
                    group="Configuration control",pairs=protocol["pairs"],teacher=TEACHER,
                    description="Repeat the follow-up combination on the kernel without function-entry tracing. "
                                "Compare it only to the matching original. The prediction uses earlier call data.",
                    contract="Use identical application inputs, kernel configuration within pairs and a full two-CPU audit.")
        patch=root/"patches"/(TARGET+".patch")
        source=root/"patches"/(TEACHER+".patch")
        if not patch.exists():
            shutil.copyfile(source,patch)
        if digest(patch)!=digest(source):
            raise ValueError("source patch changed")
    else:
        raise ValueError("unknown control")
    if key in specs and action!=specs[key]:
        raise ValueError("different control design")
    if key not in specs:
        specs[key]=action
        temp=p.with_suffix(".pending")
        with temp.open("x") as f:
            f.write(json.dumps(specs,indent=2)+"\n")
        temp.replace(p)
    return action


def proof(key,obj,root=ROOT):
    m=identity(root,key)
    check_objects(obj,m)
    units=load_gz(root/"builds"/key/"index.json.gz")["compiled"]
    checked={}
    flags={"-pg","-mfentry","-mrecord-mcount","-mnop-mcount","-finstrument-functions"}
    for name,src in sorted(units.items()):
        if not src.endswith(".c"):
            continue
        path=obj/name
        cmd=path.with_name("."+path.name+".cmd")
        if not cmd.is_file():
            raise ValueError("no Kbuild command for "+name)
        tokens=cmd.read_text(errors="replace").splitlines()[0].split()
        if flags.intersection(tokens):
            raise ValueError("entry flags present in "+name)
        checked[name]=digest(cmd)
    if len(checked)<1000 or "init/main.o" not in checked:
        raise ValueError("missing Kbuild C records")
    save(root/"results"/key/"entry-flags.json",
         dict(image=m["image"],config=m["config"],absent=sorted(flags),commands=checked))
    print("Checked command flags for",len(checked),"C objects",flush=True)


def compile_control(work,src,jobs):
    from feedback import build
    configure(TARGET)
    obj=work/"plain-objects"
    # Copy only the registered original training profiles. Do not reuse
    # changed-file updates from the separate retraining experiment.
    metadata=read(ROOT/"config/feedback.json")
    for name,m in metadata["files"].items():
        source=work/"guided"/name
        if digest(source)!=m["feedback"]:
            raise ValueError("different original profile "+name)
        out=obj/name
        out.parent.mkdir(exist_ok=True,parents=True)
        if out.exists() and digest(out)!=m["feedback"]:
            raise ValueError("existing profile mismatch "+name)
        if not out.exists():
            shutil.copyfile(source,out)
    reports=work/"plain-reports"
    build(src,obj,work/"images",reports,jobs,ROOT,TARGET)
    proof(TARGET,obj)


def visit(key,label,runtime):
    path=ROOT/"logs"/label
    if not (path/"trial.json").exists():
        boot(ROOT/"builds"/key/"bzImage",runtime,path,"measure",timeout=7200)
    return trial(ROOT,key,label)


def calibrate(runtime):
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda n:visit(REF,REF+"/"+n,runtime),BASE))


def surface(root=ROOT):
    s=Surface(root)
    original=s.baseline[0]
    s.baseline=[trial(root,REF,REF+"/"+n) for n in BASE]
    for obs in s.baseline:
        compare_runtime(original,obs)
    k=np.vstack([amount(t,s.ids) for t in s.baseline])
    s.noise=np.maximum(.2,1.4826*np.median(abs(100*(k/np.median(k,axis=0)-1)),axis=0))
    # Keep the teacher's original exposure matrix. Only reference noise
    # changes. Neither control collects a function trace.
    s.input_hash=tag(dict(proxy=s.input_hash,controls=[tag(t) for t in s.baseline]))
    return s


def source_control(candidate,teacher,reference):
    """Require identical authored edits. Generated inputs can follow Kconfig."""
    if (candidate["config"]!=reference["config"] or candidate["changed"]!=teacher["changed"] or
        any(candidate["delta"][p]!=teacher["delta"][p] for p in teacher["changed"]) or
        reference["changed"]):
        raise ValueError("source edits or reference configuration differ")
    derived={}
    for side,m in (("teacher",teacher),("control",candidate),("reference",reference)):
        for path,value in m["delta"].items():
            if path not in m["changed"]:
                if not path.startswith("@build/"):
                    raise ValueError("unlisted source edit")
                derived.setdefault(path,{})[side]=value
    return derived


def prior(s,root=ROOT):
    versions={e["build"]:e for e in ledger(root)}
    teacher=read(root/"models"/TEACHER/"released.json")
    if versions[TEACHER]["update"]["model"]!=tag(teacher) or teacher["order"]!=s.ids:
        raise ValueError("teacher is not registered")
    candidate=identity(root,TARGET)
    generated=source_control(candidate,identity(root,TEACHER),identity(root,REF))
    return dict(teacher=tag(teacher),control=versions[REF]["hash"],candidate=candidate["image"],
                derived_inputs=generated,
                input_hash=s.input_hash,proxy="base",spec=s.actions[TARGET],
                cases={name:dict(predicted_pp=teacher["cases"][name]["predicted_pp"],
                                 donors=[[TEACHER+" / "+name,1.0]],status="configuration transfer")
                       for name in s.ids})


def measure(runtime):
    s=surface()
    plan=prior(s)
    dest=ROOT/"models"/TARGET/"forecast.json"
    if not dest.exists() and any((ROOT/"logs"/TARGET).glob("p*/trial.json")):
        raise ValueError("paired data exist before the prediction was sealed")
    save(dest,plan)
    print("Frozen configuration transfer",tag(plan),flush=True)
    for i in range(1,plan["spec"]["pairs"]+1):
        sequence=[REF,TARGET] if i%2 else [TARGET,REF]
        with ThreadPoolExecutor(2) as pool:
            tasks=[pool.submit(visit,k,f"{TARGET}/p{i:02d}-"+("base" if k==REF else "change"),runtime)
                   for k in sequence]
            for job in tasks:
                compare_runtime(s.baseline[0],job.result())
        print("Configuration pair",i,flush=True)


def register(key,root=ROOT):
    import feedback
    import policy
    action=configure(key,root)
    m=identity(root,key)
    s=surface(root)
    model,dest=root/"models"/key,root/"results"/key
    audit=check_audit(root,key,full=True)
    flags=read(dest/"entry-flags.json")
    if flags["image"]!=m["image"] or flags["config"]!=m["config"]:
        raise ValueError("entry command evidence is for another build")
    data=dict(image=m["image"],index=m["index_hash"],config=m["config"],tests=units(root,key),
              spec=tag(action),audit=tag(audit),changed=m["changed"],entry_flags=tag(flags))
    if key==REF:
        stats,_=summary(s,key,s.baseline)
        data.update(role="baseline",measurements=stats["trial_ids"],input_hash=s.input_hash)
    else:
        forecast=read(model/"forecast.json")
        if forecast!=prior(s,root):
            raise ValueError("predictions changed")
        inputs=read(root/"config/feedback.json")
        rows=load_gz(dest/"gcc.json.gz")
        compiler=feedback.derive(rows,inputs)
        compiled=set(load_gz(root/"builds"/key/"index.json.gz")["compiled"])
        available={str(Path(k).with_suffix(".o")) for k in inputs["files"]}
        reported={r["object"] for r in rows}
        if reported!=compiled & available:
            raise ValueError("missing compiler records for "+repr(sorted(reported^(compiled&available))))
        if read(dest/"compiler.json")!=compiler:
            raise ValueError("different compiler evidence")
        if "locality" in action["members"]:
            data["inline"]=policy.confirm(key,root)
        count=action["pairs"]
        old=[trial(root,REF,f"{key}/p{i+1:02d}-base") for i in range(count)]
        new=[trial(root,key,f"{key}/p{i+1:02d}-change") for i in range(count)]
        stats,y=summary(s,key,new,base=old,paired=True)
        p=np.array([forecast["cases"][n]["predicted_pp"] for n in s.ids])
        train=s.fit(action["members"],s.train,y[s.train],count,prior=p)
        stats.update(forecast=score(s,forecast,y),training=score(s,train,y),proxy="base")
        save(model/"training.json",train)
        save(dest/"score.json",{k:stats[k] for k in ("forecast","training")})
        fit=s.fit(action["members"],np.arange(len(s.ids)),y,count,prior=p)
        fit.update(teacher=tag(forecast),evaluation=tag(stats))
        save(model/"released.json",fit)
        data.update(role="configuration",parent=REF,teacher=TEACHER,feedback=tag(compiler),
                    model=tag(fit),forecast=tag(forecast),training=tag(train),proxy="base")
    save(dest/"outcomes.json",stats)
    data["outcomes"]=tag(stats)
    entry=append(root,key,data)
    print("Control record",key,entry["hash"],stats["all"]["change_pp"],flush=True)
    return stats


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("stage",choices=["configure","proof","calibrate","compile","measure"])
    ap.add_argument("work",type=Path)
    ap.add_argument("--source",type=Path)
    ap.add_argument("--runtime",type=Path)
    ap.add_argument("-j",type=int,default=4)
    o=ap.parse_args()
    if o.stage=="configure":
        configure(REF)
    if o.stage=="proof":
        proof(REF,o.work/"plain-objects")
    if o.stage=="calibrate":
        calibrate(o.runtime)
    if o.stage=="compile":
        compile_control(o.work.resolve(),o.source.resolve(),o.j)
    if o.stage=="measure":
        measure(o.runtime)
