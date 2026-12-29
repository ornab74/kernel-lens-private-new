#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Does one unchanged C definition affect which four guest jobs to measure?"""
import argparse
import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean,median

from surface import (ROOT, Surface, amount, compare_runtime, digest, load_gz, read, rfloat,
                     save, tag, trial, boot)

HOME=Path("models/entry-scope")
LOG="entry-scope"
ORIGINAL=Path("models/pairwrite")
DOC=Path("results/entry-scope.json")
SOURCE="fs/seq_file.c"
FNS=("seq_put_decimal_ull_width","seq_put_hex_ll")
ARMS=("binary","direct")
BUILDS=("base","pairwrite")
PROGRAMS=("tools/entry_scope.py","tools/surface.py","tools/guest_boot.py")


def definition(raw,name):
    """Handle only two reviewed, unconditionally compiled definitions in seq_file.c."""
    if name not in FNS:
        raise ValueError("unsupported function")
    starts=list(re.finditer(rb"^void "+re.escape(name.encode())+rb"\(",raw,re.M))
    if len(starts)!=1:
        raise ValueError("expected exactly one definition of "+name)
    start=starts[0].start()
    first=raw.count(b"\n",0,start)+1
    end=re.search(rb"^}\n",raw[start:],re.M)
    if not end:
        raise ValueError("unterminated definition")
    body=raw[start:start+end.end()]
    if b"\n{\n" not in body or b"\n#" in body or b";" in body.split(b"\n{\n",1)[0]:
        raise ValueError("unsupported definition layout")
    # No literals or comments containing braces in these pinned versions.
    depth=0
    for i,v in enumerate(body):
        if v==123:
            depth+=1
        if v==125:
            depth-=1
            if depth<0 or (depth==0 and i!=len(body)-2):
                raise ValueError("ambiguous scope")
    if depth:
        raise ValueError("unbalanced definition")
    return dict(first=first,last=first+body.count(b"\n")-1,
                bytes=len(body),sha256=hashlib.sha256(body).hexdigest())


def source_regions(root,delta):
    old=root/"notes/counter-samples"/SOURCE
    new=root/"builds/pairwrite/source"/SOURCE
    release=load_gz(root/"config/release.json.gz")["files"][SOURCE]
    meta=[read(root/"builds"/k/"build.json") for k in BUILDS]
    if (release!=[old.stat().st_size,digest(old)] or SOURCE in meta[0]["delta"] or
            digest(new)!=meta[1]["delta"][SOURCE] or
            [m["image"] for m in meta]!=[delta["before"],delta["after"]]):
        raise ValueError("mismatched source versions or kernel images")
    rows={}
    for name in FNS:
        entries=[r for r in delta["entries"] if r["name"]==name and r["path"]==SOURCE]
        if len(entries)!=1 or entries[0]["kind"]!="resized":
            raise ValueError("unresolved size change")
        row=entries[0]
        a,b=[definition(p.read_bytes(),name) for p in (old,new)]
        if any(not d["first"]<=row[line]<=d["last"] for d,line in ((a,"old_line"),(b,"new_line"))):
            raise ValueError("binary location outside definition")
        rows[name]=dict(before=a,after=b,changed=a["sha256"]!=b["sha256"],
                        size=[row["before"],row["after"]],entry=[row["old_line"],row["new_line"]])
    return dict(file=SOURCE,release=digest(old),edited=digest(new),definitions=rows)


def statement(delta,inferred,control):
    return dict(binary=tag(delta),control=tag(control),inference=tag(inferred),version="pairwrite",
        comparison="Cross both feature sets with both choices of four probes. Reuse the original probes for a fixed-data comparison. If the selected jobs differ, collect another matched pair without changing the original screen.",
        interpretation="A source-identical helper can still have different compiled behavior. Removing it is a controlled alternative to test. It is not a conclusion about causality.",
        intervention="Retain only candidates whose complete C function definition changed. Keep the same reference traces and the budget of four standard workload intervals.",
        observed="Both seq_put_decimal_ull_width and seq_put_hex_ll changed size in fs/seq_file.c. The second appears textually unchanged.",
        primary="Mean absolute cost error in percentage points on the same ten reserved jobs. Compare all four combinations with zero change.",
        test="Evaluate locked fits against the later seven groups of pairwrite vs base. Exclude the union of the selected jobs from the secondary score.")


def design(s):
    root=s.root
    delta,inferred,control=[read(root/ORIGINAL/file) for file in
                             ("binary-delta.json","inferred.json","plan.json")]
    base=s.design("pairwrite",4)
    base.update(image=delta["after"],patch=digest(root/"patches/pairwrite.patch"))
    if (base!=control or inferred["features"]!=base["spec"]["features"] or
            inferred["features"]!=[[name] for name in FNS] or inferred["compilation"]!=tag(delta)
            or inferred["original_inputs"]!=s.input_hash):
        raise ValueError("control or inputs differ")
    source=source_regions(root,delta)
    direct=[[n] for n in FNS if source["definitions"][n]["changed"]]
    if direct!=[[FNS[0]]]:
        raise ValueError("source comparison changed")
    s.actions["direct"]={**s.actions["pairwrite"],"features":direct}
    designs=dict(binary=base,direct=s.design("direct",4))
    selection={k:[v["case"] for v in d["selected"]] for k,d in designs.items()}
    excluded=set().union(*selection.values())
    train=[s.ids[i] for i in s.train]
    if any(len(set(v))!=4 for v in selection.values()) or excluded-set(train):
        raise ValueError("unexpected probe budget or partition")
    calls={n:{fn:s.fields[n].get(fn,0) for fn in FNS} for n in s.ids}
    plan=statement(delta,inferred,control)
    return plan,dict(plan=tag(plan),scripts={p:digest(root/p) for p in PROGRAMS},
        source=source,designs=designs,selection=selection,calls=calls,order=s.ids,train=train,
        reserved=[s.ids[i] for i in s.test],remaining=[n for n in s.ids if n not in excluded])


def observed(s,arm,names,runtime):
    def run(k):
        folder=("pairwrite/probe-"+("base" if k=="base" else "change")
                if arm=="binary" else LOG+"/"+k)
        dest=s.root/"logs"/folder
        if arm=="direct" and runtime and not (dest/"trial.json").exists():
            boot(s.root/"builds"/k/"bzImage",runtime,dest,"measure",",".join(["noop"]+names),timeout=7200)
        record=trial(s.root,k,folder,require_full=False)
        # The guest filters its canonical panel in place. The requested order
        # remains in the serial header, and the fit columns use that order.
        order=["noop"]+[n for n in s.ids if n in names]
        header="LENS READY measure "+",".join(["noop"]+names)
        if (list(record["cases"])!=order or
                (dest/"serial.txt").read_text(errors="replace").splitlines().count(header)!=1):
            raise ValueError("wrong selection or execution order")
        return record
    with ThreadPoolExecutor(2) as pool:
        a,b=pool.map(run,BUILDS)
    compare_runtime(a,b)
    compare_runtime(s.baseline[0],a,partial=True)
    y=100*(1-amount(b,names)/amount(a,names))
    costs={n:sum(t["cases"][n][field] for t in (a,b) for field in ("kernel","user"))
           for n in names}
    return y,dict(events=sum(costs.values()),per_job=costs,records=[tag(a),tag(b)])


def forecasts(s,d,runtime):
    probes={}
    fits={}
    for arm,names in d["selection"].items():
        reuse=arm=="direct" and names==d["selection"]["binary"]
        labels,probes[arm]=observed(s,"binary" if reuse else arm,names,runtime)
        for features,action in zip(ARMS,("pairwrite","direct")):
            fit=s.fit([action],[s.ids.index(n) for n in names],labels)
            fit.update(plan_hash=tag(d["designs"][arm]),calibration_hashes=probes[arm]["records"])
            if features==arm=="binary" and fit!=read(s.root/ORIGINAL/"early.json"):
                raise ValueError("cannot reproduce the original forecasts")
            fits[features+"/"+arm]=fit
    return dict(design=tag(d),key="feature choice / probe choice",probes=probes,fits=fits)


def score(d,f,results):
    jobs=d["order"]
    if results["primary"]!=jobs or set(results["jobs"])!=set(jobs) or f["design"]!=tag(d):
        raise ValueError("mismatched confirmation or design")
    rows={}
    for name in jobs:
        obs=results["jobs"][name]["kernel"]["pairwrite"]
        blocks=obs["blocks"]
        if len(blocks)!=7 or median(blocks)!=obs["cost_pct"]:
            raise ValueError("expected seven paired costs")
        # Surface uses positive savings. The report uses negative cost deltas.
        pred={k:-v["cases"][name]["predicted_pp"] for k,v in f["fits"].items()}
        pred["zero"]=0.
        rows[name]=dict(actual=obs["cost_pct"],predicted=pred,
                        absolute={k:rfloat(abs(v-obs["cost_pct"])) for k,v in pred.items()})
    def mae(names):
        return {k:rfloat(mean(rows[n]["absolute"][k] for n in names))
                for k in [*f["fits"],"zero"]}
    return dict(design=tag(d),forecast=tag(f),confirmation=tag(results),jobs=rows,
                mae_pp={part:mae(d[part]) for part in ("reserved","remaining")})


def execute(phase,runtime=None,root=ROOT):
    s=Surface(root)
    plan,d=design(s)
    begun=any((root/"logs/formatter-transfer").glob("group-*"))
    base=root/HOME
    def put(path,doc,write):
        if write and not path.exists():
            save(path,doc)
        if tag(read(path))!=tag(doc):
            raise ValueError("changed study record "+str(path))
    allow=phase in ("design","probe") and not begun
    for path,doc in (("plan.json",plan),("design.json",d)):
        put(base/path,doc,allow and not (root/"logs"/LOG).exists())
    if phase=="design":
        return d["selection"]
    if not (base/"forecast.json").exists() and not allow:
        raise ValueError("lock forecasts before the confirmation measurements")
    f=forecasts(s,d,runtime if phase=="probe" and allow else None)
    put(base/"forecast.json",f,phase=="probe" and allow)
    if phase=="probe":
        return dict(tag=tag(f),events={k:v["events"] for k,v in f["probes"].items()})
    result=score(d,f,read(root/"results/formatter-kernel.json"))
    put(root/DOC,result,phase=="score")
    return result["mae_pp"]


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("phase",choices=("design","probe","score","verify"))
    ap.add_argument("--runtime",type=Path)
    print(execute(**vars(ap.parse_args())))
