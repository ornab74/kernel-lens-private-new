#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Measure unique source coverage on the same instrumented image in more roles."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
from deviceuser import JOBS, TITLES
from fields import fields
from learn import identity, ledger
from lines import coverage
from notes import PREFIX, restore
from run import boot
from surface import ROOT, read, save, tag, trial, compare_runtime, digest, load_gz

RESULTS=ROOT/"results/hardware"
LOGS=ROOT/"logs/hardware"


def observe(name,runtime=None):
    mode="verify"
    suite="hardware"
    if name in ("boot","io"):
        key="coverage"
        mode="coverage"
        if name=="boot":
            suite="bringup"
    elif name=="profile":
        key="base"
        mode="profile"
    else:
        key=name
    if identity(ROOT,key).get("arch","x86_64")!="x86_64":
        raise ValueError("the device panel uses the PC machine")
    path=LOGS/name
    if runtime and not (path/"trial.json").is_file():
        boot(ROOT/"builds"/key/"bzImage",runtime,path,mode,timeout=5100,suite=suite)
    t=trial(ROOT,key,"hardware/"+name,mode)
    if t["suite"]!=suite or t["cpus"]!=1:
        raise ValueError("wrong device panel")
    if name=="broadbase":
        from schema_probe import cross_check
        cross_check(observe("base"),t)
    elif name in ("broadstack","broadopt"):
        compare_runtime(observe("broadbase"),t)
    elif name!="base":
        ref=observe("base")
        compare_runtime(ref,t,partial=name=="boot")
    return t


def verify_profile(record=False):
    observe("profile")
    with tempfile.TemporaryDirectory() as d:
        fields(ROOT/"builds/base",LOGS/"profile",Path(d))
        for p in sorted(Path(d).iterdir()):
            target=RESULTS/p.name
            if not target.is_file() and record:
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(p.read_bytes())
            if digest(target)!=digest(p):
                raise ValueError("device function trace differs")


def process(name,notes,jobs=2,record=False):
    observed=observe(name)
    out=RESULTS/name
    with tempfile.TemporaryDirectory() as d:
        dest=Path(d)/"derived"
        coverage(LOGS/name/"coverage.tar.gz",notes,None,Path(d)/"units",dest,jobs,
                 Path(PREFIX.read_text().strip()))
        if read(dest/"coverage-summary.json")["translation_units"]!=observed["gcda"]:
            raise ValueError("incomplete device coverage")
        for p in sorted(dest.iterdir()):
            target=out/p.name
            if not target.is_file() and record:
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(p.read_bytes())
            if digest(target)!=digest(p) and (p.suffix!=".gz" or load_gz(p)!=load_gz(target)):
                raise ValueError("device coverage differs")


def summarize(record=False):
    sections=[ROOT/"results/coverage",RESULTS/"io",RESULTS/"boot"]
    summary=[read(d/"coverage-summary.json") for d in sections]
    if len({s["image"] for s in summary})!=1:
        raise ValueError("cannot combine lines across images")
    indices=[load_gz(d/"line-counts.json.gz") for d in sections]
    keys=sorted(indices[0])
    if any(sorted(db)!=keys for db in indices):
        raise ValueError("different sets of instrumented source files")
    results=[]
    for name in keys:
        source=[d[name] for d in indices]
        seen=[{line for line,count,_,_ in lines if count>0} for lines in source]
        candidates=[[(line,edges) for line,_,edges,_ in counts] for counts in source]
        if candidates[0]!=candidates[1] or candidates[0]!=candidates[2]:
            raise ValueError("measurement denominator changed "+name)
        main,devices,startup=seen
        total=set.union(*seen)
        results.append(dict(path=name,measurable=len(source[0]),panel=len(main),
                       device_work=len(devices),boot_and_setup=len(startup),
                       additional_device_lines=len(devices-main),
                       further_boot_lines=len(startup-(main|devices)),union=len(total)))
    def aggregate(part):
        cols=[k for k in results[0] if k!="path"]
        values={n:sum(r[n] for r in part) for n in cols}
        values["files"]=len(part)
        values["files_hit"]=sum(r["union"]>0 for r in part)
        if (values["panel"]+values["additional_device_lines"]+values["further_boot_lines"]
                !=values["union"] or values["union"]>values["measurable"]):
            raise ValueError("duplicate line aggregation")
        return values
    merged=aggregate(results)
    if merged["panel"]!=summary[0]["hit_lines"]:
        raise ValueError("different panel hit counts")
    f=load_gz(RESULTS/"fields.json.gz")
    b=load_gz(ROOT/"results/base/fields.json.gz")
    extra=sorted(set(f["loc"])-set(b["loc"]))
    novel=sorted({p for p,n in f["loc"].values()}-{p for p,n in b["loc"].values()})
    output=dict(image=summary[0]["image"],input=[tag(v) for v in summary],cases=list(JOBS),titles=list(TITLES),
                merged=merged,new_trace_names=extra,new_trace_files=novel,
                drivers=aggregate([r for r in results if r["path"].startswith("drivers/")]),
                baseline=tag(observe("base")),trace=tag(observe("profile")),
                boot=tag(observe("boot")),device=tag(observe("io")))
    path=RESULTS/"union.json"
    if record:
        save(path,output)
    if output!=read(path):
        raise ValueError("additional coverage changed")
    import io
    fp=io.StringIO(newline="")
    csvout=csv.DictWriter(fp,fieldnames=list(results[0]))
    csvout.writeheader()
    csvout.writerows(results)
    out=RESULTS/"line-union.csv"
    data=fp.getvalue().encode()
    if record and not out.exists():
        out.write_bytes(data)
    if data!=out.read_bytes():
        raise ValueError("different line union report")
    print("Unique lines",merged,"Drivers",output["drivers"],flush=True)
    return output


def validate(key,runtime=None):
    t=observe(key,runtime)
    result=dict(build=key,image=t["image"],cases=list(t["cases"]),trace=tag(t),
                checks={j:t["checks"][j] for j in JOBS})
    path=RESULTS/"validation"/(key+".json")
    if runtime:
        save(path,result)
    if read(path)!=result:
        raise ValueError("different device checks for "+key)
    return result


def replay(notes=False):
    verify_profile()
    if notes:
        with tempfile.TemporaryDirectory() as d:
            restore(Path(d))
            for name in ("io","boot"):
                process(name,Path(d))
    summarize()
    ids=[e["build"] for e in ledger(ROOT)]
    for p in sorted((RESULTS/"validation").glob("*.json")):
        if p.stem not in ids:
            raise ValueError("unknown device validation target")
        validate(p.stem)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("runtime",type=Path)
    p.add_argument("checks",nargs="*")
    p.add_argument("--collect",action="store_true")
    p.add_argument("--notes",type=Path)
    p.add_argument("-j","--jobs",type=int,default=2)
    args=p.parse_args()
    if args.collect:
        if not args.notes:
            p.error("pass --notes with the gcov object directory")
        validate("base",args.runtime)
        with ThreadPoolExecutor(args.jobs) as pool:
            list(pool.map(lambda n:observe(n,args.runtime),["io","boot","profile"]))
        verify_profile(True)
        for name in ("io","boot"):
            process(name,args.notes.resolve(),args.jobs,True)
        summarize(True)
    if args.checks:
        with ThreadPoolExecutor(args.jobs) as pool:
            list(pool.map(lambda n:validate(n,args.runtime),args.checks))
