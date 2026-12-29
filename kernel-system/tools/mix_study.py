#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compose two disjoint, reviewed formatting edits and test their interaction."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import difflib
import hashlib
from pathlib import Path
import runpy
import subprocess
import tempfile

import numpy as np

from formatter_fit import rates,rounded,fit
from learn import units
from mix_fit import CANDIDATES,CONTRASTS,KEYS,TARGET,STAGES,propose,adjust,effects
from surface import ROOT,Surface,amount,compare_runtime,digest,load_gz,read,rfloat,save,tag,trial,boot

SOURCE=Path("fs/seq_file.c")
SAMPLES=Path("notes/counter-samples")
PATCH=Path("patches/fieldmix.patch")
SPEC=Path("config/fieldmix.json")
STORE=Path("models/fieldmix")
PLAN=STORE/"selection.json"
FORECAST=STORE/"first-pair.json"
BOUNDARY=STORE/"boundaries.json"
OUTPUT=Path("results/fieldmix-matched.json")
UPDATE=Path("models/mix-update.json")
LOG="fieldmix-panel"
SEQUENCE=[[KEYS[(i+j)%4] for j in (0,1,3,2)] for i in range(4)]
SEQUENCE+=[s[::-1] for s in SEQUENCE[:3]]
PROGRAMS=("tools/mix_study.py","tools/mix_fit.py","tools/formatter_fit.py","tools/run.py",
          "tests/decimal_cases.py")


def compose(original,versions):
    """Apply two already reviewed deltas to exactly the same release text."""
    if len(versions)!=2:
        raise ValueError("expected two source variants")
    a=original.splitlines(keepends=True)
    changes=[]
    for key,text in versions.items():
        b=text.splitlines(keepends=True)
        if a==b:
            raise ValueError("empty edit")
        for op,i,j,n,m in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
            if op!="equal":
                changes.append((i,j,key,b[n:m]))
    cursor=0
    parts=[]
    prev=-1
    for i,j,key,lines in sorted(changes):
        if i<cursor or i==prev:
            raise ValueError("overlapping edits")
        parts.extend(a[cursor:i])
        parts.extend(lines)
        prev=i
        cursor=j
    parts.extend(a[cursor:])
    return "".join(parts)


def material(root):
    folder=root/SAMPLES
    old=folder/SOURCE
    files=load_gz(root/"config/release.json.gz")["files"]
    for p in (SOURCE,Path("lib/vsprintf.c")):
        if digest(folder/p)!=files[str(p)][1]:
            raise ValueError("different release source")
    choices={}
    for key in CANDIDATES[1:]:
        d=root/"builds"/key
        p=d/"source"/SOURCE
        meta=read(d/"build.json")
        if meta["changed"]!=[str(SOURCE)] or digest(p)!=meta["delta"][str(SOURCE)]:
            raise ValueError("unverified formatter variant")
        choices[key]=p.read_text()
    candidate=compose(old.read_text(),choices)
    patch="".join(difflib.unified_diff(old.read_text().splitlines(True),candidate.splitlines(True),
                                       "a/"+str(SOURCE),"b/"+str(SOURCE),n=3))
    return candidate.encode(),patch.encode()


def specification():
    return dict(title="Single digits with and without padding",group="Virtual filesystem",
        description="Join the single-separator store and the general single-digit path. Preserve the original call interface.",
        contract="Keep every delimiter, digit, pad byte, position and overflow indication. Repeat the original release comparisons, KUnit and the independent application audit.",
        primary=["memstat","procstat","smaps","sysstat"],features=[["seq_put_decimal_ull_width"]])


def design(s):
    fields=load_gz(s.root/"results/base/fields.json.gz")
    x=rates(fields,s.ids,s.base)
    names=[s.ids[i] for i in s.train]
    y={}
    inputs={}
    for key in CANDIDATES[1:]:
        screen=read(s.root/"models"/key/"screen.json")
        runs=[trial(s.root,key,key+"/m%02d"%i) for i in range(1,4)]
        for run in runs:
            compare_runtime(s.baseline[0],run)
        observed=np.median([amount(t,names) for t in runs],axis=0)
        labels={n:rfloat(v) for n,v in zip(names,100*(observed/s.base[s.train]-1))}
        if labels!={n:-v for n,v in screen["train"].items()}:
            raise ValueError("screen labels differ from measured training jobs")
        y[key]=labels
        inputs[key]=dict(screen=tag(screen),observations=[tag(t) for t in runs],
                         source=digest(s.root/"builds"/key/"source"/SOURCE))
    m=propose(x,y,s.noise,s.cost,s.train.tolist(),s.ids)
    # This trial supports exactly this pair of existing edits. A different
    # fit must not silently generate or evaluate another source program.
    selected=m["selected"]==["pairwrite","digits"]
    candidate,patch=material(s.root) if selected else (b"",b"")
    sha=lambda b:hashlib.sha256(b).hexdigest()
    plan=dict(inputs=inputs,reference=s.input_hash,scripts={k:digest(s.root/k) for k in PROGRAMS},
              train=names,reserved=[s.ids[i] for i in s.test],order=s.ids,terms=list(STAGES),
              exposures=[rounded(r) for r in x],noise=rounded(s.noise),labels=y,model=m,
              selected=selected,patch=sha(patch),source=sha(candidate),request=tag(specification()),
              sequence=SEQUENCE,
              scope="An exploratory choice informed by the first two screens. Both expose training results. No cost observations of the combined source enter the design.",
              assumption="Calls through the wrapper proxy for short, unpadded fields. Other calls proxy for padding. The guards are selected by the actual values. Both proxies can be wrong.",
              decision="Test the combined edit only if the first coefficient favors pairwrite and the second favors digits over the release and one another. Flag any reversal on removing one job.",
              probe="Choose one training job by expected variance reduction on the other workloads divided by its reference event budget. Update all forecasts with its measured residual.",
              primary="Compare median kernel cost on the four specified reporting jobs with each constituent separately. Sum counts per group first and retain all seven groups.",
              secondary="Report every workload, all 35 together and the 31 other jobs, including userspace cost. Score mean absolute error on ten reserved jobs in percentage points.",
              caution="The four reporting jobs were used in development. The ten reserved jobs test transfer to the new source program. The same job names recur in earlier experiments.",
              promotion="For further review only. Require lower reporting costs than both parent edits in at least six groups each, no median increase on all jobs versus either, and no job exceeding the release by 2 percent in at least six groups.")
    return plan,candidate,patch


def put(root,file,item,write):
    if write:
        save(root/file,item)
    if tag(read(root/file))!=tag(item):
        raise ValueError("inconsistent study record "+str(file))
    return item


def paired(root,plan,candidate,rebuild):
    if not plan["selected"] or digest(root/PATCH)!=plan["patch"]:
        raise ValueError("unselected edit or different patch")
    if not rebuild:
        doc=read(root/BOUNDARY)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            trial_dir=Path(tmp)
            path=trial_dir/SOURCE
            path.parent.mkdir()
            path.write_bytes((root/SAMPLES/SOURCE).read_bytes())
            subprocess.run(["patch","-s","-p1","--batch","--forward","--fuzz=0","-i",
                            (root/PATCH).resolve()],cwd=trial_dir,check=True)
            if path.read_bytes()!=candidate:
                raise ValueError("generated patch result differs")
            if not __debug__:
                raise ValueError("boundary checks require normal Python assertions")
            doc=runpy.run_path(str(root/"tests/decimal_cases.py"))["check"](root/SAMPLES,path)
    if (doc["candidate"]!=plan["source"] or doc["cases"]!=5675670
            or doc["complete"]+doc["overflow"]!=doc["cases"]):
        raise ValueError("incorrect paired experiment")
    return doc


def run_guest(s,key,folder,runtime,job=None):
    rel=LOG+"/"+folder
    dest=s.root/"logs"/rel
    selection=["noop",job] if job else None
    if runtime and not (dest/"trial.json").is_file():
        boot(s.root/"builds"/key/"bzImage",runtime,dest,"measure",
             ",".join(selection) if selection else "all",timeout=10800)
    result=trial(s.root,key,rel,require_full=not job)
    if selection and list(result["cases"])!=selection:
        raise ValueError("incorrect single-job calibration")
    compare_runtime(s.baseline[0],result,partial=bool(job))
    return result


def probe(s,plan,runtime):
    name=plan["model"]["job"]
    if name not in plan["train"]:
        raise ValueError("reserved calibration")
    with ThreadPoolExecutor(2) as pool:
        a,b=pool.map(lambda k:run_guest(s,k,"first-"+k,runtime,name),("base",TARGET))
    compare_runtime(a,b)
    y=rfloat(100*(b["cases"][name]["kernel"]/a["cases"][name]["kernel"]-1))
    return dict(selection=tag(plan),job=name,trials=[tag(a),tag(b)],
                events=sum(t["cases"][name][f] for t in (a,b) for f in ("kernel","user")),
                update=adjust(plan["model"],y,s.ids))


def collect(s,runtime,workers):
    counts={k:dict(kernel=[],total=[]) for k in KEYS}
    ids=[]
    for i,sequence in enumerate(SEQUENCE,1):
        with ThreadPoolExecutor(workers) as pool:
            records=pool.map(lambda k:run_guest(s,k,"group-%02d-%s"%(i,k),runtime),sequence)
            group=dict(zip(sequence,records,strict=True))
        ids.append({k:tag(t) for k,t in group.items()})
        for k,t in group.items():
            compare_runtime(group["base"],t)
            for field in ("kernel","total"):
                counts[k][field].append([t["cases"][n]["kernel"]+
                    (t["cases"][n]["user"] if field=="total" else 0) for n in s.ids])
        print("Matched composition group",i,"checked",flush=True)
    return counts,ids


def score(s,plan,lock,counts,ids):
    rows={n:effects(counts,[i]) for i,n in enumerate(s.ids)}
    primary=specification()["primary"]
    groups={"reporting":[s.ids.index(n) for n in primary],
            "all":list(range(len(s.ids))),"reserved":s.test.tolist(),
            "other":[i for i,n in enumerate(s.ids) if n not in primary]}
    totals={k:effects(counts,jobs) for k,jobs in groups.items()}
    observed=np.asarray([rows[n]["kernel"][TARGET]["cost_pct"] for n in s.ids])
    first=plan["model"]["predicted"]
    models=dict(**first,updated=lock["update"]["predicted"])
    errors={key:rfloat(np.mean(abs(np.asarray(pred)[s.test]-observed[s.test]))) for key,pred in models.items()}
    pairs=("vs_digits","vs_pair")
    a=all(totals["reporting"]["kernel"][key]["below"]>=6 for key in pairs)
    b=all(totals["all"]["kernel"][key]["cost_pct"]<=0 for key in pairs)
    negative=[n for n,v in rows.items() if sum(k>2 for k in v["kernel"][TARGET]["blocks"])>=6]
    decision=dict(reporting=a,aggregate=b,repeated_increases=negative,review=bool(a and b and not negative))
    return dict(plan=tag(plan),lock=tag(lock),samples=ids,jobs=rows,counts=counts,
                groups=totals,mae_pp=errors,decision=decision)


def update(s,result):
    fields=load_gz(s.root/"results/base/fields.json.gz")
    x=rates(fields,s.ids,s.base)
    y=[result["jobs"][n]["kernel"][TARGET]["cost_pct"] for n in s.ids]
    beta,cov=fit(x,y,s.noise*np.sqrt(2/7))
    return dict(confirmed=tag(result),observations=len(y),weights=rounded(beta),
                covariance=[rounded(row) for row in cov],terms=list(STAGES))


def execute(phase,runtime=None,workers=2,root=ROOT,rebuild=False):
    s=Surface(root)
    plan,candidate,patch=design(s)
    folder=root/"logs"/LOG
    start=phase=="design" and not folder.exists() and not (root/"builds"/TARGET).exists()
    put(root,PLAN,plan,start)
    model=plan["model"]
    print("Proposed",model["selected"],"deletion support",model["support"],"first test",model["job"],flush=True)
    if not plan["selected"]:
        if phase!="design":
            raise ValueError("no combined candidate")
        return
    if start and not (root/PATCH).exists():
        with (root/PATCH).open("xb") as f:
            f.write(patch)
    put(root,SPEC,specification(),start)
    put(root,BOUNDARY,paired(root,plan,candidate,start or rebuild),start)
    if phase=="design":
        print("Selected and checked",tag(plan))
        return
    meta=read(root/"builds"/TARGET/"build.json")
    if (meta["changed"]!=[str(SOURCE)] or meta["config"]!=read(root/"builds/base/build.json")["config"]
            or meta["delta"][str(SOURCE)]!=plan["source"] or
            (root/"builds"/TARGET/"source"/SOURCE).read_bytes()!=candidate):
        raise ValueError("wrong combination build")
    units(root,TARGET)
    if not (root/FORECAST).exists() and (phase!="probe" or any(folder.glob("group-*"))
        or any(read(p)["mode"]=="measure" for p in (root/"logs"/TARGET).glob("*/trial.json"))):
        raise ValueError("the one-job forecast must precede the full measurements")
    lock=put(root,FORECAST,probe(s,plan,runtime if phase=="probe" else None),phase=="probe")
    print("Frozen from first pair",tag(lock),flush=True)
    if phase=="probe":
        return
    counts,ids=collect(s,runtime if phase=="confirm" else None,workers)
    results=put(root,OUTPUT,score(s,plan,lock,counts,ids),phase=="confirm")
    put(root,UPDATE,update(s,results),phase=="confirm")
    print("Composition",results["decision"],"errors",results["mae_pp"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("design","probe","confirm","verify"))
    parser.add_argument("--runtime",type=Path)
    parser.add_argument("-j","--workers",type=int,default=2)
    parser.add_argument("--rebuild",action="store_true")
    args=parser.parse_args()
    if args.phase in ("probe","confirm") and args.runtime is None:
        parser.error("provide a guest runtime")
    execute(**vars(args))
