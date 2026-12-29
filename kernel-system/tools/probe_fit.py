#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Learn which source expansion to request from Kbuild, under a fixed probe budget."""
from collections import Counter,defaultdict
from pathlib import Path
import argparse
import csv
import io
import re
import posixpath

import numpy as np
from surface import ROOT,save,read,tag,load_gz,digest,rfloat
from provenance import write_gz
from localizer import COMMENT
from neighbors import stem
from learn import ledger
import source_probe as source
from source_probe import TRAIN,TEST,BUDGET,FEATURES,directory,tie,read_records

HOME=Path("models/source-probes")
LOCK=HOME/"before-armplus.json"
REQUEST=HOME/"requests.json"
AFTER=HOME/"after-armplus.json"
RESULT="results/source-probes.json"
FLAT="results/source-probes.csv"
CODE=("source_probe.py","probe_fit.py","localizer.py","neighbors.py","components_map.py","arm_extend.py")
METHODS=("learned","most_unresolved","uniform")
BUDGETS=(1,4,8,16,BUDGET)
RIDGE=2.


def policy(root):
    return dict(schema=1,features=FEATURES,training=TRAIN,target=TEST,regularization=RIDGE,
                budgets=BUDGETS,methods=METHODS,rounds=35,training_probes=source.TRAINING,
                cohort="Previously unseen module paths with exactly one matching release C object. Stay within the same Linux release.",
                objective="Maximize correct recovered files outside the primary C file. One preprocessing request costs one unit.",
                evidence="Unique file containing an expanded definition or alias and recorded by Kbuild for that object. Keep all ordinary primary bodies unchanged.",
                limit="Model scores prioritize work. They are not calibrated probabilities. The training set is a mixture of high-count, include-heavy and hash-sampled modules.",
                codes={k:digest(root/"tools"/k) for k in CODE},
                configurations={k:digest(root/"config"/v) for k,v in source.CONFIG.items()})


def def_location(data,opening):
    """Recognize a definition or a compiler alias, ignoring ordinary calls and prototypes."""
    depth=1
    stop=min(opening+8192,len(data))
    for at in range(opening+1,stop):
        b=data[at]
        if b==40:
            depth+=1
        elif b==41:
            depth-=1
            if depth==0:
                right=at+1
                while right<stop and data[right] in b" \t\n\r":
                    right+=1
                if right<stop and data[right]==123:
                    return right,"definition"
                if data.startswith(b"__attribute__",right):
                    tail=data[right:stop].split(b";",1)[0]
                    if b"{" not in tail and re.search(rb'\b(?:__)?alias(?:__)?\s*\(',tail):
                        return at,"alias"
                return None
        elif b in b"{};":
            break
    return None


def source_path(name,physical):
    prefix=physical.rstrip("/")+"/"
    if not name.startswith(prefix):
        return None
    p=posixpath.normpath(name[len(prefix):])
    return p if not p.startswith(("../","/")) and p.endswith((".c",".h")) else None


def origins(raw,physical,names,can_read):
    """Track GCC file/line markers. A symbol with incompatible locations gets no single line."""
    tokens=sorted({stem(n) for n in names})
    if not tokens or any(not source.TOKEN.fullmatch(n) for n in tokens):
        raise ValueError("invalid ELF tokens")
    pattern=re.compile(rb"\b("+b"|".join(re.escape(t.encode()) for t in tokens)+rb")\s*\(")
    found=defaultdict(set)
    current=None
    # Segments bounded by GCC directives avoid attributing a token to a later file.
    for marker in source.MARKER.finditer(raw):
        if current is not None:
            start,line,p=current
            if p and pattern.search(raw,start,marker.start()):
                segment(raw[start:marker.start()],p,line,pattern,found)
        p=source_path(marker[2].decode(errors="replace"),physical)
        current=marker.end(),int(marker[1]),p
    if current is not None:
        start,line,p=current
        if p and pattern.search(raw,start):
            segment(raw[start:],p,line,pattern,found)
    proposals={}
    for n in names:
        options=found[stem(n)]
        paths={p for p,_,_ in options}
        if len(paths)==1 and can_read(next(iter(paths))):
            path=next(iter(paths))
            lines={line for _,line,_ in options}
            proposals[n]=dict(path=path,line=min(lines) if len(lines)==1 else None,
                              kind="alias" if all(kind=="alias" for _,_,kind in options) else "definition")
    return proposals


def segment(raw,path,line,pattern,found):
    def masked(m):
        return re.sub(rb"[^\n]",b" ",m[0])
    clean=COMMENT.sub(masked,raw)
    for item in pattern.finditer(clean):
        where=def_location(clean,item.end()-1)
        if where:
            position,kind=where
            n=line+clean.count(b"\n",0,position)
            if n>0:
                found[item[1].decode()].add((path,n,kind))


def proposed(root,key,pool,choice,check=False):
    folder=directory(key,root)
    header=read(folder/"selected.json")
    rows=pool["rows"]
    if (header["features"]!=tag(pool) or header["selected"]!=choice
         or header["targets"]!=source.build_targets(rows,choice)
         or header["config"]!=digest(root/"config"/source.CONFIG[key])):
        raise ValueError("different compiler requests")
    graph_hash=read(root/"dependencies"/(key+".json"))["graph"]
    graph=load_gz(root/"dependencies"/(graph_hash+".json.gz"))
    if tag(graph)!=graph_hash:
        raise ValueError("different source dependencies")
    answers={}
    from bisect import bisect_left
    for idx,(module,raw,folder_name) in enumerate(source.expands(root,key)):
        row=rows[module]
        i=row["object_index"]
        if graph["sources"][i]!=row["path"]:
            raise ValueError("different primary C input")
        def related(p):
            if p not in graph["paths"]:
                return False
            ids=graph["readers"][graph["paths"][p]]
            n=bisect_left(ids,i)
            return n<len(ids) and ids[n]==i
        answers[module]=origins(raw,folder_name,row["names"],related)
        if (idx+1)%32==0:
            print("Expanded symbol requests checked",key,idx+1,flush=True)
    proof=dict(answers=answers,features=tag(pool),selection=tag(header),
               receipt=tag(read(folder/"receipt.json")),graph=graph_hash)
    path=folder/"proposals.json.gz"
    if not check and not path.exists():
        write_gz(path,proof)
    if load_gz(path)!=proof:
        raise ValueError("different preprocessed locations")
    return proof


def outcomes(root,key,pool,proof,check=False):
    """The first access in this probe experiment to the compiler's source labels."""
    folder=directory(key,root)
    if load_gz(folder/"proposals.json.gz")!=proof:
        raise ValueError("save the proposals before opening the labels")
    prior=read(root/"builds"/key/"build.json")
    table=load_gz(root/"builds"/key/"index.json.gz")
    if tag(table)!=prior["index_hash"]:
        raise ValueError("different debug locations")
    answers=proof["answers"]
    targets={}
    for name,path,line,size,b,m in table["symbols"]:
        if m not in answers or not path:
            continue
        identity=m,name
        if identity in targets:
            targets[identity]=None
        else:
            targets[identity]=(path,line)
    del table
    summaries={}
    details=[]
    for m in sorted(answers):
        row=pool["rows"][m]
        main=row["path"]
        c=Counter({k:0 for k in ("units","attempted","scorable","primary_right","wrong_primary",
                           "offered","correct","wrong","line_exact","line_offered","correct_external",
                           "lines_external","changed_wrong","unlabelled","withheld")})
        c["units"]=1
        for symbol in row["names"]:
            c["attempted"]+=1
            verified=targets.get((m,symbol))
            choice=answers[m].get(symbol)
            if not verified:
                c["unlabelled"]+=1
                continue
            path,line=verified
            c["scorable"]+=1
            c["primary_right" if path==main else "wrong_primary"]+=1
            if choice:
                offered=choice["path"]
                right=path==offered
                c["offered"]+=1
                c["correct" if right else "wrong"]+=1
                c["correct_external"]+=int(right and path!=main)
                c["changed_wrong"]+=int(offered!=main and not right)
                c["line_offered"]+=int(choice["line"] is not None)
                c["line_exact"]+=int(right and line==choice["line"])
                c["lines_external"]+=int(right and path!=main and line==choice["line"])
            else:
                c["withheld"]+=1
            details.append([m,symbol,choice,path,line])
        summaries[m]=dict(c)
    result=dict(prediction=tag(proof),scores=summaries,examples=details)
    path=folder/"scores.json.gz"
    if not check and not path.exists():
        write_gz(path,result)
    if load_gz(path)!=result:
        raise ValueError("different scored evidence")
    return result


def fit(examples):
    """Grouped logistic likelihood with a ridge penalty and a deterministic Newton solve."""
    x=np.asarray([r["features"] for r,c in examples],dtype=float)
    n=np.asarray([r["unresolved"] for r,c in examples],dtype=float)
    y=np.asarray([c["correct_external"] for r,c in examples],dtype=float)
    if (len(x)<2 or x.ndim!=2 or x.shape[1]!=len(FEATURES) or
        np.any(y<0) or np.any(y>n) or np.any(n<=0) or not np.all(np.isfinite(x))):
        raise ValueError("invalid response counts")
    w=np.zeros(x.shape[1],dtype=float)
    for _ in range(35):
        p=1/(1+np.exp(-np.clip(x@w,-35,35)))
        hessian=x.T@(x*(n*p*(1-p))[:,None])+RIDGE*np.eye(len(w))
        gradient=x.T@(n*p-y)+RIDGE*w
        change=np.linalg.solve(hessian,gradient)
        w-=change
        if np.max(np.abs(change))<1e-10:
            break
    if not np.all(np.isfinite(w)):
        raise ValueError("invalid training result")
    return dict(coefficients=list(map(rfloat,w)),features=FEATURES,examples=len(n),
                symbols=int(n.sum()),positives=int(y.sum()))


def observations(pool,result):
    return [(pool["rows"][key],score) for key,score in sorted(result["scores"].items())]


def design(root,check=False):
    folder=directory(TRAIN,root)
    pool=read_records(root,TRAIN)
    order=source.pilot(pool["rows"])
    raw=proposed(root,TRAIN,pool,order,check)
    answer=outcomes(root,TRAIN,pool,raw,check)
    state=fit(observations(pool,answer))
    doc=dict(schema=1,policy=policy(root),model=state,source=tag(pool),evidence=tag(answer),
             training=tag(read(folder/"selected.json")))
    # JSON has lists rather than tuples. Keep comparisons byte-independent.
    import json
    doc=json.loads(json.dumps(doc))
    if not check and not (root/LOCK).is_file():
        if (root/"builds"/TEST/"build.json").exists() or directory(TEST,root).exists():
            raise ValueError("cannot backdate the policy after the transfer build")
        save(root/LOCK,doc)
    if doc!=read(root/LOCK):
        raise ValueError("changed pre-Arm64 model")
    return doc


def ranked(rows,model):
    if model["features"]!=FEATURES:
        raise ValueError("changed probe features")
    w=np.array(model["coefficients"])
    scores={k:rfloat(row["unresolved"]/(1+np.exp(-np.clip(np.dot(row["features"],w),-35,35))))
            for k,row in rows.items()}
    tie_break={m:tie(m) for m in rows}
    top=lambda ranking:sorted(rows,key=lambda k:(-ranking[k],tie_break[k]))[:BUDGET]
    orders=dict(learned=top(scores),most_unresolved=top({k:r["unresolved"] for k,r in rows.items()}),
                uniform=top(dict.fromkeys(rows,0)))
    return dict(orders=orders,union=sorted({m for v in orders.values() for m in v}),
                estimated=scores)


def select(root,pool,write=False):
    frozen=read(root/LOCK)
    if tag(frozen["policy"])!=tag(policy(root)) or pool["build"]!=TEST:
        raise ValueError("different policy or build")
    spec=dict(locked=tag(frozen),candidates=tag(pool),**ranked(pool["rows"],frozen["model"]))
    if write and not (root/REQUEST).is_file():
        folder=directory(TEST,root)
        if any((folder/file).exists() for file in ("selected.json","receipt.json","scores.json.gz")):
            raise ValueError("probe results before selection")
        save(root/REQUEST,spec)
    if spec!=read(root/REQUEST):
        raise ValueError("changed request order")
    return spec


def sum_scores(order,rows):
    if len(order)!=len(set(order)):
        raise ValueError("double-counted probe")
    c=Counter()
    for key in order:
        c.update(rows[key])
    return dict(c)


def aggregate(root,check=False):
    old=read(root/LOCK)
    earlier=read_records(root,TRAIN)
    train=load_gz(directory(TRAIN,root)/"scores.json.gz")
    if tag(train)!=old["evidence"] or tag(earlier)!=old["source"]:
        raise ValueError("different training observations")
    pool=read_records(root,TEST)
    planned=select(root,pool)
    raw=proposed(root,TEST,pool,planned["union"],check)
    answer=outcomes(root,TEST,pool,raw,check)
    rows=answer["scores"]
    curves=[]
    for model in METHODS:
        for n in BUDGETS:
            order=planned["orders"][model][:n]
            curves.append(dict(method=model,budget=n,**sum_scores(order,rows)))
    examples=[]
    for m in planned["orders"]["learned"]:
        options=[(s,v,p,l) for a,s,v,p,l in answer["examples"] if a==m and v and
                 p==v["path"] and p!=pool["rows"][m]["path"]]
        if options:
            name,v,p,l=sorted(options,key=lambda r:(r[1]["line"]!=r[3],r[0]))[0]
            examples.append(dict(module=m,symbol=name,proposed=v,path=p,line=l,primary=pool["rows"][m]["path"]))
    report=dict(policy=tag(old),requests=tag(planned),outcomes=tag(answer),curves=curves,examples=examples[:12],
                calibration=sum_scores(sorted(train["scores"]),train["scores"]),
                single_object=pool["units"],eligible=len(pool["rows"]),requested=len(planned["union"]),
                all_probes=sum_scores(planned["union"],rows))
    learned=dict(parent=tag(old),observation=tag(report),model=fit(observations(earlier,train)+observations(pool,answer)))
    out=io.StringIO()
    writer=csv.DictWriter(out,list(curves[0]))
    writer.writeheader()
    writer.writerows(curves)
    if not check:
        save(root/RESULT,report)
        save(root/AFTER,learned)
        if not (root/FLAT).exists():
            (root/FLAT).write_bytes(out.getvalue().encode())
    if (read(root/RESULT)!=report or read(root/AFTER)!=learned or
            (root/FLAT).read_bytes()!=out.getvalue().encode()):
        raise ValueError("different compiler probe report")
    return report


def run(root=ROOT,recompute=False,source_tree=None,archive=None):
    entries=ledger(root)
    if recompute:
        for key in (TRAIN,TEST):
            source.write_pool(source.candidates(entries,key,root,source_tree,archive),root,True)
    design(root,True)
    return aggregate(root,True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("step",choices=("train","evaluate","verify"))
    a=p.parse_args()
    if a.step=="train":
        frozen=design(ROOT)
        print("Locked",tag(frozen),frozen["model"],flush=True)
    else:
        result=aggregate(ROOT) if a.step=="evaluate" else run()
        for r in result["curves"]:
            if r["budget"]==BUDGET:
                print(r["method"],r["units"],"units",r["correct_external"],"recovered files",r["wrong"],"wrong proposals")
