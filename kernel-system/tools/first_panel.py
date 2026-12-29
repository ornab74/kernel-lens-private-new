#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check consecutive model updates and summarize first-appearance source lines."""
from pathlib import Path
from tempfile import TemporaryDirectory
from first_lines import (HOME,PLAN,RECORD,TARGETS,Model,Site,count,protocol,ready,row_for,tally)
from counter_panel import publish
from surface import ROOT,read,tag,load_gz

TABLE=Path("results/first-lines.csv")
SCORES=Path("results/first-lines-confidence.csv")
DETAIL=Path("results/first-lines-predictions.csv")
LABELS={"all":"All","built_in":"Built in","modules":"Modules"}


def confirm(rows,model,arch):
    scores={k:tally() for k in LABELS}
    update=Model()
    identities=set()
    for row in rows:
        mod,name,size,binding,file,token,brace,first,target,confidence,support,offer,path,line=row
        identity=mod,name
        if (identity in identities or not path or path.startswith("@build/") or line<=0
            or bool(file)!=bool(token) or bool(brace)!=bool(first)
            or (brace and not file) or type(offer)!=bool):
            raise ValueError("bad first-appearance record")
        identities.add(identity)
        if row_for(model,identity,(size,binding),arch,file,token,brace,first)!=row[:-2]:
            raise ValueError("different line selection or confidence")
        site=Site(mod,name,file,token,brace,first,size,binding,arch) if brace else None
        pick=dict(line=target,offer=offer,confidence=confidence)
        for group in ("all","modules" if mod else "built_in"):
            count(scores[group],site,pick,path,line,file)
        if site:
            update.learn(site,path,line)
    return scores,update.dump()


def validate(doc):
    all_rows=doc["metrics"]["all"]
    if (doc["labels"]!=doc["excluded"]+all_rows["tested"] or doc["added"]!=all_rows["eligible"]
        or set(doc["metrics"])!=set(LABELS)):
        raise ValueError("inconsistent first-appearance population")
    for k,v in all_rows.items():
        if k!="confidence" and sum(doc["metrics"][g][k] for g in ("built_in","modules"))!=v:
            raise ValueError("inconsistent built-in and module counts")
    for r in doc["metrics"].values():
        if (sum(c["n"] for c in r["confidence"])!=r["eligible"]
            or sum(c["exact"] for c in r["confidence"])!=r["selected"]
            or r["brace"]+r["gains"]-r["losses"]!=r["selected"]
            or not 0<=r["offered_exact"]<=r["offered"]<=r["eligible"]<=r["assigned"]<=r["tested"]
            or not 0<=r["selected"]<=r["file_correct"]<=r["assigned"]):
            raise ValueError("inconsistent first-appearance results")


def review(root,entries):
    rule=read(root/PLAN)
    if rule!=protocol(root,entries):
        raise ValueError("different first-appearance protocol")
    model=Model()
    previous=[]
    docs={}
    last=None
    for item in entries:
        k=item["build"]
        doc=read(root/RECORD/(k+".json"))
        validate(doc)
        delta=load_gz(root/HOME/k/"update.json.gz")
        if (doc["prior"]!=model.samples or doc["previous"]!=last or doc["protocol"]!=tag(rule)
            or doc["delta"]!=tag(delta) or doc["ledger"]!=item["hash"] or doc["build"]!=k
            or doc["ranker"]!=tag(read(root/"models/localizer"/(k+".json")))):
            raise ValueError("inconsistent source-line record for "+k)
        results=[]
        if k in TARGETS:
            deps=ready(root,k,previous,item["update"]["image"])
            if any(p not in item["files"] for p in deps):
                raise ValueError("missing forecast from registered build")
            meta=read(root/"builds"/k/"build.json")
            before=read(root/HOME/k/"before.json")
            pending=load_gz(root/HOME/k/"predictions.json.gz")
            issued={(r[0],r[1]):r for r in pending}
            results=load_gz(root/RECORD/(k+".json.gz"))
            if (doc["forecast"]!=tag(before) or before["weights"]!=tag(model.dump())
                or before["train"]!=model.samples or tag(results)!=doc["results"]
                or len(pending)!=len(issued) or any(issued[r[0],r[1]]!=r[:-2] for r in results)
                or confirm(results,model,meta.get("arch","x86_64"))!=(doc["metrics"],delta)):
                raise ValueError("first-appearance projection replay differs "+k)
        elif doc["forecast"] or doc["results"]:
            raise ValueError("unexpected transfer claim "+k)
        docs[k]=dict(document=doc,rows=results)
        model.extend(delta)
        if model.samples!=doc["prior"]+doc["added"]:
            raise ValueError("incomplete first-appearance update")
        previous.append(item)
        last=tag(doc)
    return docs


def data(root,entries):
    if not (root/PLAN).exists():
        return None
    docs=review(root,entries)
    return dict(protocol=tag(read(root/PLAN)),builds={
      k:dict(prior=d["document"]["prior"],forecast=d["document"]["forecast"],
             counts=d["document"]["metrics"]["all"],rows=d["rows"])
      for k,d in docs.items() if d["document"]["forecast"] or d["document"]["metrics"]["all"]["tested"]})


def tables(docs):
    rows=[]
    bins=[]
    raw=[]
    for k,d in docs.items():
        doc=d["document"]
        for cohort,r in doc["metrics"].items():
            key=dict(build=k,mode="transfer" if doc["forecast"] else "history",group=cohort)
            rows.append(dict(**key,prior=doc["prior"],**{f:v for f,v in r.items() if f!="confidence"},
                             ledger=doc["ledger"],forecast=doc["forecast"] or ""))
            for b in r["confidence"]:
                if not b["n"]:
                    continue
                bins.append(dict(**key,minimum_score=b["lower"]/1e6,n=b["n"],correct=b["exact"],
                                wrong=b["n"]-b["exact"],mean_score=b["score_sum"]/b["n"]/1e6,
                                observed=b["exact"]/b["n"]))
        for r in d["rows"]:
            mod,name,size,binding,file,token,brace,first,selected,conf,n,offered,path,line=r
            raw.append(dict(build=k,module=mod or "vmlinux",symbol=name,size=size,binding=binding,
                         file=file,token=token or "",brace=brace or "",first=first or "",
                         prediction=selected or "",score=conf/1e6 if selected else "",support=n,
                         offered=int(offered),actual_file=path,actual_line=line,
                         exact=int(file==path and selected==line) if selected else ""))
    return rows,bins,raw


def export(root,entries,check=False):
    docs=review(root,entries)
    for path,series in zip((TABLE,SCORES,DETAIL),tables(docs)):
        if series:
            if check:
                publish(root/path,series,True)
            else:
                # The derived tables grow with the journal. Replace each file
                # atomically so earlier hard-linked previews retain their data.
                with TemporaryDirectory(dir=root/path.parent) as where:
                    tmp=Path(where)/path.name
                    publish(tmp,series,False)
                    tmp.replace(root/path)
        elif (root/path).exists():
            raise ValueError("unexpected first-appearance table")
    return docs


def report(root,entries,parts,table):
    docs=export(root,entries)
    parts+=["## Locating an entry the model has never seen","",
            "The returning-function study needs an earlier label for the same name and module. This experiment starts when that label is missing. "
            "The source ranker first proposes a file. If the text contains a matching definition, a second model chooses the name, the opening brace or the first token after the brace. A file mismatch counts as a miss. Only verified compiler entries open in the source viewer.","",
            "Rows marked **Transfer** used the actual executable symbols and compiler inputs. Their proposed locations were recorded before the build joined the journal. Historical rows teach the model and illustrate its behavior. The three rules and the model below use exactly the same eligible cases. The tested column also includes entries where no line was available to choose.",""]
    table(["Build","Stage","Tested","Eligible","Name","Brace","First token","Model","Gained / lost vs brace"],
          [[k,"Transfer" if d["document"]["forecast"] else "History",*(f"{m[n]:,}" for n in
             ("tested","eligible","token","brace","statement","selected")),f"{m['gains']:,} / {m['losses']:,}"]
           for k,d in docs.items() for m in [d["document"]["metrics"]["all"]] if m["tested"]])
    checked=[(k,d["document"]["metrics"]["all"]) for k,d in docs.items() if d["document"]["forecast"]]
    if checked:
        parts+=["The more selective rule requires a score of at least 0.90 and 40 examples in the code-size and binding group. Counts in the last column refer to all estimates scoring at least 0.99. High scores are estimates, with no guarantee on another platform.",""]
        table(["Build","Offered","Correct","Wrong","Withheld from all tested","Misses / estimates at 0.99 or higher"],
              [[f"[{k}](models/first-lines/{k}/before.json)",
                f"{m['offered']:,}",f"{m['offered_exact']:,}",f"{m['offered']-m['offered_exact']:,}",
                f"{m['tested']-m['offered']:,}",
                f"{sum(b['n']-b['exact'] for b in hi):,} / {sum(b['n'] for b in hi):,}"]
               for k,m in checked for hi in [[v for v in m["confidence"] if v["lower"]>=990000]]])
        parts+=["[Individual predictions and compiler labels](results/first-lines-predictions.csv)",""]
    parts+=["[All cohorts](results/first-lines.csv) · [Reliability by score](results/first-lines-confidence.csv) · [Method](METHODS.md#first-appearances-in-a-new-build)",""]


if __name__=="__main__":
    from learn import ledger
    print("Checked",len(export(ROOT,ledger(ROOT))),"first-appearance records")
