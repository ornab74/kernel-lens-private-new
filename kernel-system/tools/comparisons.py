#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Rebuild matched comparisons from validated single-guest intervals."""
import csv
import io
import json
from pathlib import Path
from statistics import median

from run import cases
from surface import ROOT, read, tag, rfloat, compare_runtime

# Never pool raw counts across architectures, configurations or panels.
ORDER=("stack","armstack","armplusstack","rvstack","broadstack","broadopt","locality","tuned","adapted","plainopt")
REFERENCES={"armstack":"armbase","armplusstack":"armplus","rvstack":"rvbase","broadstack":"broadbase","broadopt":"broadbase","plainopt":"plainbase"}
PANELS={"standard":"Main panel","applications":"Seven applications",
        "exporter":"Node Exporter","postgres":"PostgreSQL"}


def receipt_table(root,rows,receipts):
    from boundaries import TrialBuilds
    versions=TrialBuilds(root,rows)
    records={}
    by_name={}
    raw=[]
    for receipt in receipts:
        path=receipt["trial"]
        v=read(root/"logs"/path/"trial.json")
        key=tag(v)
        if key!=receipt["sha256"] or key in records or path in by_name:
            raise ValueError("ambiguous or changed trial "+path)
        if v["mode"]!="measure" or v["cpus"]!=1:
            raise ValueError("unrecognized measurement")
        names=versions.labels(v)
        if " ".join(names)!=receipt["images"]:
            raise ValueError("different measurement attribution")
        records[key]=v
        by_name[path]=key
        for name,counts in v["cases"].items():
            raw.append(dict(path=path,trial=key,build=" ".join(names),image=v["image"],
                            arch=v.get("arch","x86_64"),suite=v.get("suite","standard"),
                            job=name,control=int(name=="noop"),kernel=counts["kernel"],user=counts["user"],
                            total=counts["kernel"]+counts["user"],virtual_ns=counts["virtual_ns"],
                            output=v["checks"].get(name,"")))
    return records,by_name,raw


def plans(root,rows,by_name):
    out=root/"results"
    keys={e["build"] for e in rows}
    for key in ORDER:
        if key not in keys:
            continue
        baseline=REFERENCES.get(key,"base")
        for name in PANELS:
            if name=="standard":
                if key=="locality":
                    # Use its paired follow-up control, never its initial screening trials.
                    if "tuned" not in keys:
                        continue
                    d=read(out/"tuned/outcomes.json")
                    right=[by_name[f"tuned/p{i+1:02d}-compiler"] for i in range(d["repeats"])]
                    yield name,baseline,key,d["baseline_ids"],right,None
                else:
                    d=read(out/key/"outcomes.json")
                    if not d["paired"] or d["repeats"]!=len(d["trial_ids"]):
                        raise ValueError("expected a matched comparison for "+key)
                    yield name,baseline,key,d["baseline_ids"],d["trial_ids"],d
            elif key in ("plainopt","broadopt"):
                path=out/("wide-apps" if key=="broadopt" else "entry-apps")/(name+".json")
                if path.is_file():
                    d=read(path)
                    yield name,baseline,key,d["compare"],d["candidate"],d
            else:
                path=out/name/key/"scores.json"
                if name=="exporter" and key=="stack":
                    path=out/name/"scores.json"
                if name=="postgres" and not (out/name/"panel.json").exists():
                    continue
                if path.is_file():
                    d=read(path)
                    yield name,baseline,key,d["base"],d["changes"],d


def deltas(before,after):
    if len(before)!=len(after) or not before or min(before+after)<=0:
        raise ValueError("incomplete or nonpositive matched intervals")
    values=[100*(b/a-1) for a,b in zip(before,after)]
    return dict(cost_pct=rfloat(median(values)),low_pct=rfloat(min(values)),high_pct=rfloat(max(values)),
                lower=sum(b<a for a,b in zip(before,after)),runs=[rfloat(x) for x in values],
                before=before,after=after)


def compare(a,b,names):
    def collect(group,both):
        return [sum(t["cases"][n]["kernel"]+(t["cases"][n]["user"] if both else 0)
                    for n in names) for t in group]
    return {metric:deltas(collect(a,both),collect(b,both))
            for both,metric in [(False,"kernel"),(True,"total")]}


def agree(summary,expected):
    if abs(summary["cost_pct"]+expected)>1.1e-8:
        raise ValueError("matched cost differs from the accepted result")


def match(suite,baseline,key,left,right,doc,records,images):
    n=len(left)
    if n not in (7,9) or n!=len(right) or len(set(left+right))!=2*n:
        raise ValueError("incomplete or duplicated group")
    a,b=([records[k] for k in seq] for seq in (left,right))
    names=list(a[0]["cases"])[1:]
    if len(names)!={"standard":35,"applications":7,"exporter":3,"postgres":4}[suite]:
        raise ValueError("wrong panel size")
    for build,group in [(baseline,a),(key,b)]:
        for t in group:
            if (t["image"]!=images[build] or t.get("suite","standard")!=suite or
                list(t["cases"])!=["noop",*names] or t.get("arch","x86_64")!=a[0].get("arch","x86_64")):
                raise ValueError("mismatched comparison group")
            compare_runtime(a[0],t)
    standard={r["id"]:r for r in cases()}
    jobs={}
    for name in names:
        data=compare(a,b,[name])
        title=standard[name]["title"] if suite=="standard" else doc["cases"][name]["title"]
        if doc is not None:
            item=doc["workloads" if suite=="standard" else "cases"][name]
            agree(data["kernel"],item["change_pp"])
            if "combined_pp" in item:
                agree(data["total"],item["combined_pp"])
            before,after=("base","candidate") if suite=="standard" else ("before","after")
            if item[before]!=data["kernel"]["before"] or item[after]!=data["kernel"]["after"]:
                raise ValueError("job counts or pair order changed")
        jobs[name]=dict(title=title,**data)
    total=compare(a,b,names)
    if doc and "all" in doc:
        agree(total["kernel"],doc["all"]["change_pp"])
        if "kernel_plus_user" in doc:
            agree(total["total"],doc["kernel_plus_user"]["change_pp"])
        elif "combined" in doc:
            agree(total["total"],doc["combined"]["change_pp"])
        else:
            agree(total["total"],doc["all"]["combined_pp"])
    subsets={}
    if suite=="standard":
        masks={"non_monitor":[m for m in names if standard[m]["group"] not in ("monitor","utilities")],
               "train":[m for m in names if standard[m]["split"]=="train"],
               "holdout":[m for m in names if standard[m]["split"]!="train"]}
        for mask,ids in masks.items():
            values=compare(a,b,ids)
            subsets[mask]=dict(size=len(ids),**values)
            if doc:
                agree(values["kernel"],doc[mask]["change_pp"])
    return dict(build=key,reference=baseline,panel=suite,arch=a[0].get("arch","x86_64"),
                size=len(names),pairs=n,jobs=jobs,groups=subsets,estimates=total,
                base=left,changes=right,results=tag(doc) if doc is not None else None)


def csv_bytes(rows):
    out=io.StringIO(newline="")
    writer=csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def cohere(docs):
    result=[]
    for title,ids in [("Source changes",["stack","armstack","armplusstack","rvstack","broadstack"]),
                      ("Combined changes",["tuned","plainopt","broadopt"])]:
        for panel in PANELS:
            subset={d["build"]:d for d in docs if d["panel"]==panel and d["build"] in ids}
            if len(subset)<2:
                continue
            names=list(next(iter(subset.values()))["jobs"])
            if any(list(s["jobs"])!=names for s in subset.values()):
                raise ValueError("different job order across configurations")
            for metric in ["kernel","total"]:
                joint={"lower":[],"higher":[],"mixed":[]}
                for job in names:
                    values=[s["jobs"][job][metric]["cost_pct"] for s in subset.values()]
                    direction="lower" if max(values)<0 else ("higher" if min(values)>0 else "mixed")
                    joint[direction].append(job)
                result.append(dict(title=title,builds=list(subset),panel=panel,metric=metric,
                                   size=len(names),**joint))
    return result


def formatter_rows(root,records,images):
    """Attach only direct matched results from the later five-kernel experiment."""
    from formatter_fit import PAIRS
    path=root/"results/formatter-kernel.json"
    if not path.is_file():
        return []
    study=read(path)
    labels=[]
    if len(study["trials"])!=7 or len({h for block in study["trials"] for h in block.values()})!=35:
        raise ValueError("expected independent formatter groups")
    for role,(a,b) in PAIRS.items():
        left=[block[a] for block in study["trials"]]
        right=[block[b] for block in study["trials"]]
        item=match("standard",a,b,left,right,None,records,images)
        for group,result in [("all",item["estimates"]),*item["jobs"].items()]:
            measured=study["groups"]["all"] if group=="all" else study["jobs"][group]
            for field in ("kernel","total"):
                if (abs(measured[field][role]["cost_pct"]-result[field]["cost_pct"])>1e-8 or
                    max(abs(u-v) for u,v in zip(measured[field][role]["blocks"],result[field]["runs"],strict=True))>1e-8):
                    raise ValueError("different formatter pair "+role+" "+group)
        item.update(panel="formatters" if a=="base" else "substitution",contrast=role,results=tag(study))
        labels.append(item)
    return labels


def prepare(root,rows,receipts,check=False):
    records,by_name,raw=receipt_table(root,rows,receipts)
    images={e["build"]:e["update"]["image"] for e in rows}
    docs=[match(*p,records,images) for p in plans(root,rows,by_name)]
    titles=dict(PANELS)
    extra=formatter_rows(root,records,images)
    if extra:
        docs+=extra
        titles.update(formatters="Formatter variants",substitution="Replacing the digit edit")
    if (root/"results/collector-transfer.json").is_file():
        from collector_transfer import ARMS,RESULT
        study=read(root/RESULT)
        if len({h for cell in study["measurements"].values() for part in ("left","right")
                for h in cell[part]})!=28:
            raise ValueError("expected 28 independent collector boots")
        for context,(before,after) in ARMS.items():
            cell=study["measurements"][context]
            item=match("exporter",before,after,cell["left"],cell["right"],cell,records,images)
            if (item["estimates"]!=cell["all"]["details"] or
                any({k:v for k,v in row.items() if k!="title"}!=cell["cases"][name]["details"]
                    for name,row in item["jobs"].items())):
                raise ValueError("different collector measurements")
            item.update(panel="collectors",contrast=context,results=tag(study))
            docs.append(item)
        titles["collectors"]="Formatter changes in Node Exporter"
    flat=[]
    for d in docs:
        for name,group in [("all",d["estimates"]),*d["groups"].items(),*d["jobs"].items()]:
            for metric in ["kernel","total"]:
                v=group[metric]
                flat.append(dict(build=d["build"],reference=d["reference"],arch=d["arch"],
                                 panel=d["panel"],job=name,title=group.get("title",name),metric=metric,
                                 pairs=d["pairs"],median_cost_pct=v["cost_pct"],min_cost_pct=v["low_pct"],
                                 max_cost_pct=v["high_pct"],lower_in=v["lower"]))
    doc=dict(ledger=rows[-1]["hash"],panels=titles,comparisons=docs,directions=cohere(docs),
             registered=tag(receipts),intervals=len(raw))
    products={"instruction-counts.csv":csv_bytes(raw),"matched-effects.csv":csv_bytes(flat),
              "comparisons.json":(json.dumps(doc,sort_keys=True,indent=1,allow_nan=False)+"\n").encode()}
    for filename,blob in products.items():
        dest=root/"results"/filename
        if check:
            if dest.read_bytes()!=blob:
                raise ValueError("different comparison table "+filename)
        else:
            dest.write_bytes(blob)
    return doc


if __name__=="__main__":
    import argparse
    import boundaries
    from learn import ledger
    p=argparse.ArgumentParser()
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    receipts,_=boundaries.review(strict=args.check)
    summary=prepare(ROOT,ledger(ROOT),receipts,args.check)
    print(len(summary["comparisons"]),"comparisons from an inventory of",summary["intervals"],"intervals")
