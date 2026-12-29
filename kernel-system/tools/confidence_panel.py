#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare fixed entry-line forecasts to compiler labels, including every abstention from review."""
from pathlib import Path
from tempfile import TemporaryDirectory

from counter_panel import publish
import entry_confidence as ec
import first_lines as fl
from surface import ROOT,load_gz,read,save,tag

RESULT=Path("results/entry-confidence.json")
DETAIL=Path("results/entry-confidence.csv")
COHORTS={"all":0,"above_99":990000,"above_9996":ec.CUTOFF}
DISPLAY={"original":"Original","disjoint":"Count once","empirical":"Past accuracy"}


def accuracy(items,pos):
    n=len(items)
    if not n:
        return dict(n=0,misses=0,expected=0,brier=None)
    # Use integer arithmetic up to the final division. All scores are
    # quantized in millionths, so exact zero and one require no clipping.
    err=sum((row[pos]-ec.SCALE*correct)**2 for row,correct in items)
    return dict(n=n,misses=sum(not ok for row,ok in items),
                expected=sum(ec.SCALE-row[pos] for row,ok in items)/ec.SCALE,
                brier=err/(n*ec.SCALE**2))


def score(forecast,values,pending,labels):
    if (forecast["predictions"]!=tag(values) or forecast["estimated"]!=len(values)
            or forecast["review"]!=ec.reviews(values,pending)):
        raise ValueError("different review order")
    proposals={tuple(r[:2]):i for i,r in enumerate(pending)}
    truth={}
    for r in labels:
        i=proposals.get(tuple(r[:2]))
        if (i is None or i in truth or r[:-2]!=pending[i] or not r[-2]
                or r[-2].startswith("@build/") or r[-1]<=0):
            raise ValueError("invalid label join")
        truth[i]=(r[-2],r[-1])
    if len(proposals)!=len(pending) or [r[0] for r in values]!=[i for i,r in enumerate(pending) if r[8]]:
        raise ValueError("projection missing or duplicated")
    details=[]
    items=[]
    verdict={}
    for row in values:
        i,*scores=row
        base=pending[i]
        path,num=truth.get(i,("",0))
        if num:
            ok=(path,num)==(base[4],base[8])
            verdict[i]=ok
            items.append((row,ok))
        details.append(dict(build=forecast["build"],stage=forecast["stage"],ordinal=i,
                         module=base[0] or "vmlinux",symbol=base[1],file=base[4],line=base[8],
                         **{k:s/ec.SCALE for k,s in zip(ec.METHODS,scores)},
                         actual_file=path,actual_line=num or "",exact=int(verdict[i]) if num else ""))
    stats={}
    for pos,k in enumerate(ec.METHODS,1):
        target=forecast["review"]["methods"][k]
        chosen=target["indices"]
        first=target["first"]
        if first:
            first=dict(first,exact=verdict.get(first["index"]))
        part=dict(first=first,asked=len(chosen),labelled=sum(i in verdict for i in chosen),
                  misses=sum(verdict.get(i) is False for i in chosen))
        stats[k]=dict(review=part,**{name:accuracy([(r,ok) for r,ok in items if r[1]>=lo],pos)
                                  for name,lo in COHORTS.items()})
    return dict(forecast=tag(forecast),stage=forecast["stage"],sample=forecast["samples"],
                proposed=len(values),no_label=len(values)-len(items),methods=stats),details


def evaluate(root,entries):
    doc=ec.prepare(root,entries)
    records={}
    details=[]
    for i,item in enumerate(entries):
        k=item["build"]
        if k not in (ec.DEV,ec.TARGET):
            continue
        forecast,values,pending=ec.frozen(root,entries[:i],k,doc)
        if k==ec.TARGET:
            files=[ec.CODE,str(ec.PLAN),str(ec.BASE/k/"before.json"),str(ec.BASE/k/"scores.json.gz")]
            if any(f not in item["files"] for f in files):
                raise ValueError("missing confidence forecast in journal")
        result=read(root/fl.RECORD/(k+".json"))
        labels=load_gz(root/fl.RECORD/(k+".json.gz"))
        if (result["results"]!=tag(labels) or result["ledger"]!=item["hash"]
            or result["forecast"]!=forecast["source"] or forecast["image"]!=item["update"]["image"]):
            raise ValueError("confidence scoring inputs differ")
        report,rows=score(forecast,values,pending,labels)
        actual=report["methods"]["original"]["all"]
        m=result["metrics"]["all"]
        if (m["eligible"],m["selected"])!=(actual["n"],actual["n"]-actual["misses"]):
            raise ValueError("different confidence cohort")
        details.extend(rows)
        records[k]=dict(report,result=tag(result))
    return dict(policy=tag(doc),builds=records),details


def data(root,entries):
    if not (root/ec.PLAN).exists():
        return None
    report,_=evaluate(root,entries)
    return report


def export(root,entries,check=False):
    summary,rows=evaluate(root,entries)
    for name,writer,content in ((RESULT,save,summary),(DETAIL,lambda p,x:publish(p,x,False),rows)):
        if check:
            if name==RESULT:
                if read(root/name)!=content:
                    raise ValueError("confidence report differs")
            else:
                publish(root/name,content,True)
        else:
            with TemporaryDirectory(dir=(root/name).parent) as folder:
                tmp=Path(folder)/name.name
                writer(tmp,content)
                tmp.replace(root/name)
    return summary


def report(root,entries,parts,table):
    series=export(root,entries)["builds"]
    parts+=["## Which source estimates deserved another check?","",
            "Each method rates the **same** chosen file and line. A wrong file also counts as a miss. "
            "The original estimate uses nested groups. Count once removes each more specific group from its parent. "
            "Past accuracy uses the previous builds’ measured hit rate in the original score range, with a half count on each outcome.","",
            "The ARM results were available during method development. The RISC-V policy was set before that build. "
            "The primary measure is the mean squared probability error (Brier score) over all testable proposals. Smaller is better. "
            "The last three columns use one fixed subset selected by the original score of at least 99.96%.",""]
    def brier(q):
        return f"{q:.8f}" if q is not None else "—"
    table(["Build","Estimate","All tested","Brier score","High scores","Expected misses","Actual misses"],
          [[k,DISPLAY[name],f'{a["n"]:,}',brier(a["brier"]),f'{h["n"]:,}',f'{h["expected"]:.4f}',str(h["misses"])]
           for k,x in series.items() for name in ec.METHODS for m in [x["methods"][name]]
           for a,h in [(m["all"],m["above_9996"])]])
    parts+=["For each estimate, the proposed first check is the least certain member of that fixed subset. "
            "The larger review budget is 1% of the subset, rounded up. An unavailable label leaves a blank review slot. "
            "Review results never change another source location.",""]
    def first(q):
        if q is None:
            return ["—","No candidate"]
        text={None:"Unknown",True:"Matched",False:"Missed"}[q["exact"]]
        return [f'`{q["module"] or "vmlinux"} / {q["symbol"]}`',text]
    table(["Build","Estimate","First check","Outcome","Misses found / checked","No label"],
          [[k,DISPLAY[name],*first(m["first"]),f'{m["misses"]} / {m["labelled"]}',str(m["asked"]-m["labelled"])]
           for k,x in series.items() for name in ec.METHODS for m in [x["methods"][name]["review"]]])
    parts+=["These results concern compiler source locations only. A single architecture change and a few errors give little information about future reliability.","",
            "[All scored estimates](results/entry-confidence.csv) · [Full breakdown](results/entry-confidence.json) · [Policy](models/entry-confidence/plan.json)",""]


if __name__=="__main__":
    from learn import ledger
    for k,d in export(ROOT,ledger(ROOT))["builds"].items():
        for name in ec.METHODS:
            x=d["methods"][name]
            h=x["above_9996"]
            print(k,name,"Brier",x["all"]["brier"],"high",h["n"],"expected",h["expected"],"missed",h["misses"])
