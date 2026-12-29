#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the per-build model chain and compress text alignment for the offline viewer."""
from collections import Counter,defaultdict
from itertools import permutations
from pathlib import Path
from line_model import TERMS,matching_lines,train
from line_transfer import HOME,PLAN,POLICY,DETAIL,METHODS,GROUPS,rule,checked_keys,bytes_context,decode_counts
from surface import read,save,tag,digest,load_gz

LABELS={"returning":"Returning functions","architecture":"First on this architecture",
        "edited":"Compiler labels in edited files","transition":"Changed source since last label",
        "choice":"Different entry proposals","built_in":"Built into the kernel",
        "module":"Loadable modules","all":"All verified functions","new":"No matching history",
        "missed_all":"No correct location among candidates"}


def ready(root,entries):
    return bool(entries) and (root/HOME/entries[-1]["build"]/"scored.json").is_file()


def intervals(mapping):
    rows=[]
    for n,(dest,anchor) in sorted(mapping.items()):
        shift=dest-n
        if rows and n==rows[-1][1]+1 and rows[-1][2:]==[shift,int(anchor)]:
            rows[-1][1]=n
        else:
            rows.append([n,n,shift,int(anchor)])
    return rows


def transitions(root,keys,source):
    _,inputs,edition=bytes_context(root,keys,source,None)
    variants=defaultdict(set)
    for c in inputs.values():
        for p,v in c.changes.items():
            variants[p].update((v,"release"))
    out={}
    for path,choices in variants.items():
        def raw(k):
            return edition.read(path,None if k=="release" else k)
        out[path]={a+">"+b:intervals(matching_lines(raw(a),raw(b))) for a,b in permutations(sorted(choices),2)}
    return out


def review(root,entries):
    plan=read(root/PLAN)
    keys=checked_keys(root,plan,entries)
    policy=read(root/POLICY)
    if tag(policy)!=tag(rule(root,plan)):
        raise ValueError("different line predictor")
    previous=None
    model=Counter()
    docs={}
    weights=train(model)
    for entry,key in zip(entries,keys,strict=True):
        source=root/HOME/key
        frozen=read(source/"forecast.json")
        score=read(source/"scored.json")
        path=root/DETAIL/(key+".json.gz")
        if (frozen["build"]!=score["build"] or frozen["build"]!=key or
            tag(frozen)!=score["forecast"] or previous!=frozen["previous"] or
            frozen["policy"]!=tag(policy) or frozen["prior"]!=entry["previous"] or
            score["image"]!=entry["update"]["image"] or frozen["image"]!=score["image"] or
            score["ledger"]!=entry["hash"] or frozen["weights"]!=weights or
            frozen["context"]!=score["context"] or frozen["comparisons"]!=sum(model.values()) or
            digest(path)!=score["details"]):
            raise ValueError("inconsistent line forecast for "+key)
        if frozen["mode"]=="before registration":
            rel=HOME/key/"forecast.json"
            if entry["files"].get(str(rel))!=digest(root/rel):
                raise ValueError("the registration did not include the forecast for "+key)
        details=load_gz(path)
        delta=decode_counts(details["feedback"])
        model.update(delta)
        weights=train(model)
        if (weights!=score["weights"] or details["build"]!=key or sum(delta.values())!=score["new_comparisons"]
            or sum(model.values())!=score["total_comparisons"] or
            score["tested"]+score["generated"]+score["unresolved"]!=frozen["eligible"]):
            raise ValueError("incorrect update for "+key)
        for name in GROUPS:
            row=score["cohorts"][name]
            if (row["tested"]!=row["offered"]+row["abstained"]
                    or any(sum(row[m].values())!=row["offered"] for m in METHODS)):
                raise ValueError("incomplete location scores")
        previous=tag(score)
        from next_lines import verified
        future=verified(root,entry,frozen)
        docs[key]=dict(forecast=frozen,after=score,independent=future is not None)
    return docs


def combined(docs,keys,group):
    pool=Counter()
    for key in keys:
        row=docs[key]["after"]["cohorts"][group]
        for field in ("tested","offered","abstained"):
            pool[field]+=row[field]
        for method in METHODS:
            pool.update({method+"_"+f:n for f,n in row[method].items()})
    return dict(pool)


def table(docs):
    for k,doc in docs.items():
        a=doc["after"]
        f=doc["forecast"]
        for group in GROUPS:
            mode="additional experiment" if doc["independent"] else f["mode"]
            yield dict(build=k,mode=mode,group=group,**combined(docs,[k],group),
                       duplicate_entries=f["excluded_duplicate"],unresolved=a["unresolved"],
                       generated=a["generated"],previous_training=f["comparisons"],
                       new_training=a["new_comparisons"],ledger=a["ledger"],forecast=a["forecast"])


def examples(root,docs):
    for k in docs:
        sheet=load_gz(root/DETAIL/(k+".json.gz"))
        for mod,name,prev,old,new,choices,last,nearest,fit,truth in sheet["examples"]:
            fields={}
            for method,point in zip((*METHODS,"verified"),(last,nearest,fit,truth)):
                fields[method+"_path"],fields[method+"_line"]=point or ("","")
            yield dict(build=k,module=mod or "vmlinux",symbol=name,prior=prev or "",
                       prior_edition=(old or "release") if prev else "",
                       target_edition_of_prior_file=(new or "release") if prev else "",
                       distinct_proposals=choices,**fields)


def data(root,entries,source):
    if not ready(root,entries):
        return None
    docs=review(root,entries)
    keys=[k for k,v in docs.items() if v["forecast"]["mode"]=="before registration"]
    return dict(features=list(TERMS),motions=transitions(root,list(docs),source),evaluation=keys,
                totals={g:combined(docs,keys,g) for g in GROUPS} if keys else {},
                builds={k:dict(weights=v["forecast"]["weights"],mode=v["forecast"]["mode"],independent=v["independent"],
                               changes=v["forecast"]["context"][3],forecast=v["after"]["forecast"],
                               scored=v["after"]["cohorts"]["returning"],
                               counts=v["after"]["total_comparisons"]) for k,v in docs.items()})


def report(root,rows,parts,table):
    keys=[r["build"] for r in rows if r["group"]=="returning" and r["mode"]=="before registration"]
    parts+=["## Predicting a source line after a change","",
            "The model sees the current function name, module, code size, binding, architecture, configuration "
            "and reviewed source edits. It can copy a previous entry line or follow identical text to a new line. "
            "Only an earlier compiler label can supply a location. Each kernel's labels become training data after scoring.",""]
    if keys:
        selected=[r for r in rows if r["group"]=="returning" and r["build"] in keys]
        parts+=[f"For {len(keys)} new builds the forecasts were recorded before registration. "
                "We read their symbol tables separately and checked the predicted locations against the compiler "
                "index later. This is a test of transfer across builds. Many functions recur unchanged.",""]
        table(["Build","Returning","Copy last, exact","Align closest, exact","Learned, exact","Wrong line","Wrong file"],
              [[r["build"],*(f"{r[f]:,}" for f in ("tested","last_exact","nearest_exact","learned_exact",
                                                   "learned_wrong_line","learned_wrong_file"))] for r in selected])
        totals=defaultdict(Counter)
        for r in rows:
            if r["build"] in keys:
                totals[r["group"]].update({k:v for k,v in r.items() if isinstance(v,int)})
        t=totals["returning"]
        parts+=[f"Across {t['tested']:,} returning function observations the learned choice matched "
                f"**{t['learned_exact']:,}** file and line pairs. Relative to copying the last location it changed "
                f"the number of exact matches by {t['learned_exact']-t['last_exact']:+,}. "
                f"Relative to the closest build with line alignment, the change was {t['learned_exact']-t['nearest_exact']:+,}. "
                f"Another {totals['new']['tested']:,} verified observations had no earlier label for the same function "
                "and module. They received no estimate.","",
                "Groups overlap. A transition means that the file from the last observed location changed edition. "
                "The last three columns count exact matches among offers. Missing or generated locations and repeated names "
                "are accounted for separately in the download.",""]
        table(["Population","Verified labels","Offers","Copy last","Align closest","Learned"],
              [[LABELS[key],*(f"{totals[key][f]:,}" for f in
                 ("tested","offered","last_exact","nearest_exact","learned_exact"))]
               for key in ("all","built_in","module","architecture","edited","transition","choice","missed_all")])
    elif not any(r["mode"]=="additional experiment" for r in rows):
        parts+=["This edition contains a retrospective replay. No later build has been scored prospectively.",""]
    later=[r for r in rows if r["group"]=="returning" and r["mode"]=="additional experiment"]
    if later:
        parts+=["### Additional reviewed changes","",
                "These independent forecasts precede registration of each local change. They are scored separately "
                "from the original evaluation. Each verified label can inform the next change.",""]
        table(["Experiment","Returning","Copy last, exact","Align closest, exact","Learned, exact","Wrong line","Wrong file"],
              [[f"[{r['build']}](models/{r['build']}/before-lines.json)",
                *(f"{r[f]:,}" for f in ("tested","last_exact","nearest_exact","learned_exact",
                                         "learned_wrong_line","learned_wrong_file"))] for r in later])
    parts+=["An exact match identifies the line the compiler assigned to the function entry. "
            "Inlining and macros can put it in a different file from the apparent function definition. "
            "The explorer opens only verified locations. Ask `Line history for seq_put_decimal_ull_width` to follow one example.","",
            "[Plan](models/line-transfer/plan.json) · [Method](METHODS.md#learning-to-transfer-source-lines) · "
            "[All groups](results/line-transfer.csv) · [Edited files and disagreement examples](results/line-examples.csv) · "
            "[Weights after each build](results/line-weights.csv)",""]


def assemble(root,source,images):
    """An independent lab binds a new replay to its own first ledger entry."""
    from line_transfer import walk
    from learn import ledger
    entries=ledger(root)
    if not entries:
        raise ValueError("register the first kernel before replay")
    if not (root/PLAN).exists():
        save(root/PLAN,dict(first=1,head=entries[0]["hash"],history=[entries[0]["build"]],
                            evaluation=[],mode="independent chronological replay"))
    walk(root,entries,source=source,images=images,retro=True)
    review(root,entries)


if __name__=="__main__":
    import argparse
    from surface import ROOT
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path)
    parser.add_argument("--images",type=Path)
    options=parser.parse_args()
    assemble(ROOT,options.source,options.images)
