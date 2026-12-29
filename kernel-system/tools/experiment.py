#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Add an independent performance experiment to an unpacked lab copy."""
from pathlib import Path
import argparse
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from build import variant, patch_files
from surface import ROOT, Surface, read, save, tag, digest, trial
from run import boot, cases
from fields import fields
from changes import compare, infer, all_changes
from screen import screen
from learn import record, check_audit, ledger, units
from catalog import catalog
from provenance import check


def prepare(key,spec,root=ROOT):
    path=root/"patches"/(key+".patch")
    files=sorted(patch_files(path))
    s=Surface(root)
    if set(spec) - {"title","group","primary","description","contract","features"}:
        raise ValueError("unknown experiment field")
    if not all(isinstance(spec.get(v),str) and spec[v].strip()
               for v in ["title","group","description","contract"]):
        raise ValueError("name the change and its workload contract")
    if (not spec.get("primary") or len(set(spec["primary"]))!=len(spec["primary"])
            or set(spec["primary"])-{s.ids[i] for i in s.train}):
        raise ValueError("choose unique primary jobs from the training panel")
    delta=compare(root,key)
    inferred=infer(s,delta)
    dest=root/"models"/key
    save(dest/"binary-delta.json",delta)
    save(dest/"inferred.json",inferred)
    action=dict(spec,files=files)
    if not spec.get("features"):
        action.update(features=inferred["features"],automatic=True)
    if not action["features"]:
        raise ValueError("no uniquely resolved changed function with training hits. "
                         "Provide a measured anchor or decline this experiment.")
    if key in s.actions and s.actions[key]!=action:
        raise ValueError("action already exists with another specification")
    if key not in s.actions:
        s.actions[key]=action
        s.exposure(key)
        p=root/"config/actions.json"
        temp=p.with_suffix(".pending")
        with temp.open("x") as f:
            f.write(json.dumps(s.actions,indent=2)+"\n")
        temp.replace(p)
    print(key,"features",action["features"],flush=True)
    return action


def execute(key,spec,source,objects,images,runtime,audit,cache,workers=2,jobs=4,preview=False,finish=False,defer_reports=False):
    if not re.fullmatch("[a-z][a-z0-9_-]{1,31}",key) or key.startswith("arm") or key in (
            "base","stack","guided","validation","exporter","coverage"):
        raise ValueError("use a new x86-64 experiment name")
    from provenance import config_name
    if config_name(key)!="linux.config" or key in ("pairwrite","reportpair","tuned","adapted","locality"):
        raise ValueError("reserved kernel configuration or experiment")
    if workers<1 or jobs<1:
        raise ValueError("expected positive worker and job counts")
    records=ledger(ROOT)
    registered=next((e for e in records if e["build"]==key),None)
    if finish:
        if (not registered or records[-1]!=registered or
                "models/"+key+"/before-lines.json" not in registered["files"]):
            raise ValueError("only the last registered independent edit can be resumed")
        request=read(ROOT/"models"/key/"request.json")
        if request!=dict(spec=read(spec),patch=digest(ROOT/"patches"/(key+".patch"))):
            raise ValueError("different request or patch")
        check(source,ROOT/"config/release.json.gz",[])
        if key=="fieldmix":
            from mix_study import execute as compose
            compose("confirm",runtime,workers,ROOT)
        return finish_reports(key,source,images,cache)
    if registered:
        raise ValueError("already registered, use a new name")
    if read(runtime/"runtime.json")!=read(ROOT/"config/runtime.json"):
        raise ValueError("different runtime. Remeasure the baseline in a fresh lab.")
    if read(audit/"runtime.json")!=read(ROOT/"config/audit-runtime.json"):
        raise ValueError("different audit runtime")
    subject=ROOT/"builds"/key
    logs=ROOT/"logs"/key
    result=ROOT/"results"/key
    desc=read(spec)
    # Pin the specification supplied by the experimenter before execution.
    save(ROOT/"models"/key/"request.json",dict(spec=desc,patch=digest(ROOT/"patches"/(key+".patch"))))
    check(source,ROOT/"config/release.json.gz",[])
    if not (subject/"build.json").exists():
        variant(source,objects,key,images,jobs=jobs)
    if key!="vmlookup":
        # Do this before prepare(), which inspects the new debug index when
        # choosing performance features. The line forecast only uses symbols.
        from next_lines import freeze
        freeze(ROOT,key,source,images.resolve())
    if preview:
        return
    prepare(key,desc)
    def run(label,mode,env=runtime,cpus=1):
        if not (label/"trial.json").exists():
            boot(subject/"bzImage",env,label,mode,timeout=4500,cpus=cpus)
    run(logs/"kunit","kunit")
    units(ROOT,key)
    if key=="fieldmix":
        from memory import freeze as freeze_history
        from mix_study import execute as compose
        freeze_history(key,ROOT)
        compose("probe",runtime,workers,ROOT)
    # The active probes finish and are written before the full panel.
    screen(key,runtime,workers,3)
    with ThreadPoolExecutor(min(workers,2)) as pool:
        traced=pool.submit(run,logs/"profile","profile")
        checked=pool.submit(run,ROOT/"logs/validation"/key,"audit",audit,2)
        traced.result()
        checked.result()
    check_audit(ROOT,key,full=True)
    fields(subject,logs/"profile",result)
    record(key)
    if key=="fieldmix":
        compose("confirm",runtime,workers,ROOT)
    if defer_reports:
        return
    return finish_reports(key,source,images,cache)


def finish_reports(key,source,images,cache):
    from line_transfer import walk,PLAN
    from line_panel import review as review_lines
    records=ledger(ROOT)
    if (ROOT/PLAN).is_file():
        walk(ROOT,records,source=source,images=images.resolve())
        verified=review_lines(ROOT,records)[key]
        if key!="vmlookup" and not verified["independent"]:
            raise ValueError("missing pre-registration line forecast")
        score=verified["after"]["cohorts"]["returning"]
        print("Checked",key,score["learned"]["exact"],"exact of",score["tested"],
              "returning file and line pairs",flush=True)
    all_changes()
    from memory import review
    from report import report
    review()
    from neighbors import evaluate as neighbors
    entries=records
    neighbors(entries,images=images.resolve())
    import rank_state
    rank_state.advance(entries,source)
    if (ROOT/"models/first-lines/protocol.json").is_file():
        from first_lines import walk as first_appearance
        first_appearance(entries,ROOT,source,images=images.resolve())
    if (ROOT/"dependencies/modules/armstack.json.gz").is_file():
        import module_fit
        module_fit.run(entries,source)
    import review_order
    review_order.run(entries)
    report(ROOT)
    new=ROOT/("Kernel-Lens-"+key+".html")
    if new.exists():
        raise FileExistsError(new)
    # A failed render must never occupy the final path.
    import tempfile
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        candidate=Path(temp)/new.name
        catalog(ROOT,source,key,cache,candidate)
        os.link(candidate,new)
    print("Updated offline viewer",new,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("key")
    for n in ("spec","source","objects","images","runtime","audit","cache"):
        p.add_argument(n,type=Path)
    phases=p.add_mutually_exclusive_group()
    phases.add_argument("--defer-reports",action="store_true",help="run the report phase later, after registration and matched tests")
    phases.add_argument("--preview",action="store_true",help="stop after freezing the source-line predictions")
    phases.add_argument("--finish",action="store_true",help="resume reports for the last registered local change")
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("-j","--jobs",type=int,default=4)
    execute(**vars(p.parse_args()))
