#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Learn a performance prior for a new x86 build from earlier changes.

A unit of evidence is a uniquely mapped, executed function in which the
compiler produced the same observed size transition. It never asserts
that machine code or programs are equivalent.
"""
import argparse
from pathlib import Path
import numpy as np
from changes import compare
from surface import Surface, ROOT, read, save, tag, load_gz, rfloat
from learn import ledger, score

PRIOR = "history.json"
ROLES = {"single","composite"}


def coefficients(target,dictionaries):
    """Bounded ridge projection. Each previous response can contribute at most once."""
    if not dictionaries:
        return np.zeros(0),0.,0.
    universe=sorted(set(target).union(*dictionaries))
    x=np.asarray([[d.get(t,0.) for d in dictionaries] for t in universe],dtype=float)
    y=np.asarray([target.get(t,0.) for t in universe],dtype=float)
    if not len(y) or not (y@y):
        return np.zeros(len(dictionaries)),0.,0.
    k=x.T@x
    diag=np.maximum(.0001,np.diag(k)*.01)
    a=k+np.diag(diag)
    b=x.T@y
    w=np.zeros(len(dictionaries))
    for i in range(15000):
        old=w.copy()
        for j in range(len(w)):
            w[j]=np.clip(w[j]+(b[j]-a[j]@w)/a[j,j],0.,1.)
        if np.max(abs(old-w))<1e-11:
            break
    else:
        raise ValueError("change fit failed to converge")
    support=float(np.sum(y[np.any(x!=0,axis=1)]**2)/(y@y))
    residual=float(np.linalg.norm(x@w-y)/np.linalg.norm(y))
    return w,support,residual


class History:
    def __init__(self,root=ROOT):
        self.s=s=Surface(root)
        self.root=root
        self.records=ledger(root)
        self.prior=[e for e in self.records if e["update"]["role"] in ROLES]
        self.cache={}
        self.loc=load_gz(root/"results/base/fields.json.gz")["loc"]
        self.mass=dict(zip(s.names,s.hits[s.train].sum(0).astype(int).tolist()))

    def signature(self,key):
        if key in self.cache:
            return self.cache[key]
        path=self.root/"analysis"/key/"binary.json"
        if not path.exists():
            save(path,compare(self.root,key))
        diff=read(path)
        if (diff["baseline"]!="base" or diff["build"]!=key or
            diff["after"]!=read(self.root/"builds"/key/"build.json")["image"]
            or diff["before"]!=self.s.baseline[0]["image"]):
            raise ValueError("binary comparison differs")
        signature={}
        source_only=diff["files"] and not (self.root/"results"/key/"compiler.json").is_file()
        for entry in diff["entries"]:
            path,name=entry["path"],entry["name"]
            count=self.mass.get(name,0)
            if not count or not entry["before"] or self.loc.get(name,[None])[0]!=path:
                continue
            if source_only and not (entry["changed_source"] or entry.get("header_dependency")):
                continue
            token=(path,name,entry["before"],entry["after"] or 0)
            signature[token]=float(np.sqrt(np.log1p(count)))
        self.cache[key]=(signature,tag(diff))
        return self.cache[key]

    def estimates(self,entry):
        key=entry["build"]
        dest=self.root/"models"/key
        s=self.s
        if entry["update"]["role"]=="single":
            model=read(dest/"training.json")
            if model["targets"]!=[s.ids[i] for i in s.train]:
                raise ValueError("different training set")
            return np.asarray([model["cases"][n]["predicted_pp"] for n in s.ids])
        plan=read(dest/"forecast.json")
        prior=np.asarray([plan["cases"][n]["predicted_pp"] for n in s.ids])
        data=read(self.root/"results"/key/"outcomes.json")
        y=np.asarray([data["workloads"][s.ids[i]]["change_pp"] for i in s.train])
        fit=s.fit(plan["spec"]["members"],s.train,y,data["repeats"],prior=prior)
        return np.asarray([fit["cases"][n]["predicted_pp"] for n in s.ids])

    def predict(self,key,limit=None):
        root,s=self.root,self.s
        earlier=[]
        for e in self.prior:
            if e["build"]==key or (limit is not None and e["number"]>=limit):
                break
            earlier.append(e)
        current,sig=self.signature(key)
        matches=[self.signature(e["build"]) for e in earlier]
        w,overlap,residual=coefficients(current,[m[0] for m in matches])
        contributions=[]
        predictions=np.zeros(len(s.ids))
        for amount,e,(_,delta) in zip(w,earlier,matches):
            values=self.estimates(e)
            predictions+=amount*values
            contributions.append(dict(build=e["build"],ledger=e["hash"],comparison=delta,
                                   coefficient=rfloat(amount),response=tag(values.tolist())))
        state=("no prior evidence" if not current or not overlap else
               "limited overlap" if overlap<.50 or residual>.7 else "matched changes")
        return dict(build=key,comparison=sig,observed=len(current),training=s.input_hash,
                    support=rfloat(overlap),relative_residual=rfloat(residual),state=state,
                    history=contributions,targets=[s.ids[i] for i in s.train],
                    cases={name:dict(predicted_pp=rfloat(v)) for name,v in zip(s.ids,predictions)})

    def check(self,key):
        root=self.root
        locked=read(root/"models"/key/PRIOR)
        bound=locked["start"]
        if type(bound)!=int or not (0<bound<=len(self.records)):
            raise ValueError("invalid starting revision")
        if self.records[bound-1]["hash"]!=locked["chain"]:
            raise ValueError("different starting history")
        position=next((e["number"] for e in self.records if e["build"]==key),len(self.records))
        if bound>position or locked["prior"]!=self.predict(key,limit=bound):
            raise ValueError("prior used a later revision or changed evidence")
        return locked

    def update(self,e):
        root,s,key=self.root,self.s,e["build"]
        dest=root/"models"/key
        locked=(dest/PRIOR).exists()
        prior=self.check(key)["prior"] if locked else self.predict(key)
        actual=read(root/"results"/key/"outcomes.json")
        z=np.asarray([prior["cases"][n]["predicted_pp"] for n in s.ids])
        y=np.asarray([actual["workloads"][n]["change_pp"] for n in s.ids])
        scores={"before":score(s,prior,y)}
        for stage in ("early","training"):
            if not (dest/(stage+".json")).is_file():
                continue
            reg=read(dest/(stage+".json"))
            ids=[s.ids.index(n) for n in reg["targets"]]
            if not set(ids)<=set(s.train.tolist()):
                raise ValueError("evaluation jobs in calibration")
            prediction=z+np.asarray(reg["A"])@(np.asarray(reg["labels"])-z[ids])
            doc=dict(cases={n:dict(predicted_pp=rfloat(v)) for n,v in zip(s.ids,prediction)})
            scores[stage]=score(s,doc,y)
        summary=dict(build=key,ledger=e["hash"],frozen_before_counts=locked,prior=prior,scores=scores)
        save(root/"analysis"/key/"history.json",summary)
        print("Memory",key,"frozen" if locked else "replay",prior["state"],
              [(d["build"],round(d["coefficient"],3)) for d in prior["history"] if d["coefficient"]>.0001],
              "initial MAE",scores["before"]["mae_pp"],flush=True)
        return summary


def freeze(key,root=ROOT):
    history=History(root)
    path=root/"models"/key/PRIOR
    if path.is_file():
        return history.check(key)
    if any(e["build"]==key for e in history.records):
        raise ValueError("already observed")
    # No counts of this intervention are allowed to exist at forecast time.
    if any(read(t)["mode"]=="measure" for t in (root/"logs"/key).glob("*/trial.json")):
        raise ValueError("cannot freeze a new prediction after counts")
    item=dict(start=len(history.records),chain=history.records[-1]["hash"],prior=history.predict(key))
    save(path,item)
    print("Frozen cross-change prior",key,item["prior"]["state"],tag(item),flush=True)
    return item


def review(root=ROOT):
    h=History(root)
    updates=[h.update(e) for e in h.prior]
    doc=dict(head=h.records[-1]["hash"],sequence=[dict(build=d["build"],update=tag(d)) for d in updates])
    save(root/"analysis/memory"/(doc["head"]+".json"),doc)
    return updates


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--freeze")
    args=p.parse_args()
    if args.freeze:
        freeze(args.freeze)
    else:
        review()
