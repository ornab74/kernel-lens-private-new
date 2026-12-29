#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Separate first-appearance entry predictions from returning-name transfer."""
import argparse
from hashlib import sha256
from pathlib import Path

import localizer as rank
import rank_state
from first_model import Site,Model,POLICY,tally,count
from line_transfer import from_binary,verified_index,split
from neighbors import stem
from provenance import ROOT,digest,load_gz,write_gz
from surface import read,save,tag
from learn import ledger

HOME=Path("models/first-lines")
PLAN=HOME/"protocol.json"
RECORD=Path("analysis/first-lines")
TARGETS={"armplus":"reportpair","rvbase":"armplusstack"}
CODE=("tools/first_lines.py","tools/first_model.py","tools/line_transfer.py",
      "tools/localizer.py","tools/neighbors.py","tools/rank_state.py")
FORMAT=["module","name","bytes","binding","accepted_file","token","brace","first",
        "chosen","confidence","support","offer"]


def protocol(root,entries):
    seed=next((r for r in entries if r["build"]=="pairwrite"),None)
    if not seed:
        raise ValueError("the original training prefix is unavailable")
    return dict(version=1,through=seed["hash"],rule=POLICY,code={p:digest(root/p) for p in CODE},
                forecasts=TARGETS,columns=FORMAT,
                target="First uniquely resolved module and function identity, positive debug line in a non-generated file",
                allowed="Symbol name, module, size and binding, architecture and recorded Kbuild sources. No target labels.",
                exclusions="Abstain if the file ranker withholds its choice or no matching function body is present.",
                comparison="Compare the selected line with the name, opening brace and first token after it on identical eligible rows.",
                limit="An offset chosen in another architecture is an estimate. Only compiler locations may become navigation links.")


def put(path,data,check):
    if not check:
        save(path,data)
    if read(path)!=data:
        raise ValueError("different first-appearance result "+str(path))


def block(path,data,check):
    if not check and not path.exists():
        path.parent.mkdir(parents=True,exist_ok=True)
        write_gz(path,data)
    if load_gz(path)!=data:
        raise ValueError("different first-appearance data "+str(path))


class Text:
    """Read only the proposed file. The actual debug file is never an input."""
    def __init__(self,root,source,archive,keys):
        self.root=root
        self.source=source
        self.release=load_gz(root/"config/release.json.gz")["files"]
        self.bytes={}
        self.parsed={}
        if not source:
            from verify import stream
            wanted=set()
            for key in keys:
                for r in load_gz(root/"analysis/localizer"/(key+".json.gz")):
                    if r[6] and r[8]&2:
                        wanted.add(r[4])
            if wanted:
                self.bytes=stream(archive or root/"linux-6.12.123.tar.gz",wanted)

    def position(self,key,meta,path,name,token):
        changed=path in meta["changed"]
        sha=meta["delta"][path] if changed else self.release[path][1]
        file=path,sha
        if file not in self.parsed:
            if changed:
                raw=(self.root/"builds"/key/"source"/path).read_bytes()
            else:
                raw=(self.source/path).read_bytes() if self.source else self.bytes[path]
            if sha256(raw).hexdigest()!=sha:
                raise ValueError("unexpected C source "+path)
            lines={}
            found=rank.lexical(raw,lines)
            self.parsed[file]={k:(found[k][1],*v) for k,v in lines.items()}
        expected,b,f=self.parsed[file][stem(name)]
        if expected!=token:
            raise ValueError("accepted token changed")
        return b,f


def at_site(symbol,shape,arch,path,token,brace,first):
    return Site(*symbol,path,token,brace,first,*shape,arch) if brace else None


def row_for(model,symbol,shape,arch,path,token,brace,first):
    site=at_site(symbol,shape,arch,path,token,brace,first)
    if site:
        x=model.project(site)
        out=[x["line"],x["confidence"],x["support"],x["offer"]]
    else:
        out=[0,0,0,False]
    return [*symbol,*shape,path,token,brace,first,*out]


def project(root,item,key,meta,previous,model,source,archive,images,write):
    if write and not images:
        raise ValueError("a prospective projection requires the physical build")
    if images:
        features,duplicates=from_binary(root,key,meta,images)
    else:
        features,duplicates=split(verified_index(root,item,meta))
    if len(features)+duplicates!=meta["functions"]:
        raise ValueError("incomplete feature set")
    # Previous labels are used only for novelty, the file ranker and the
    # line histogram. This calculation runs before joining new debug labels.
    state,_,_=rank_state.existing(root,previous,rank_state.policy(root))
    ranking=rank.Ranker(state.weights)
    novel=sorted(features.keys()-state.identities)
    del state
    current=rank.Inputs(root,source,archive,[dict(build=key)],lines=True)
    graph=current.graph(key)
    compiled=dict(enumerate(graph["sources"]))
    signature=current.prepare(key,meta,dict(compiled=compiled))
    arch=meta.get("arch","x86_64")
    pending=[]
    for symbol in novel:
        shape=features[symbol]
        choices,_=rank.choices(current,symbol,*shape)
        best,_,_,accept=ranking.predict(choices)
        file,token,brace,first="",0,0,0
        if accept:
            file,token,mask=best
            if mask&2:
                brace,first=current.lines[file][stem(symbol[1])]
        pending.append(row_for(model,symbol,shape,arch,file,token,brace,first))
    plan=protocol(root,previous)
    last=previous[-1]
    if last["build"]!=TARGETS[key]:
        raise ValueError("prediction belongs to the wrong build sequence")
    frozen=dict(build=key,prior=last["hash"],protocol=tag(plan),image=meta["image"],elf=meta["elf"],
                config=meta["config"],compiler=digest(root/"dependencies"/(key+".json")),
                files=signature,ranker=tag(read(root/"models/localizer"/(last["build"]+".json"))),
                train=model.samples,weights=tag(model.dump()),rows=tag(pending),new=len(novel),
                unique=len(features),duplicate_rows=duplicates,proposed=sum(bool(r[6]) for r in pending),
                guarded=sum(r[11] for r in pending),mode="before registration")
    block(root/HOME/key/"predictions.json.gz",pending,not write)
    put(root/HOME/key/"before.json",frozen,not write)
    print("Projected",key,len(pending),"new names,",frozen["proposed"],"lines,",tag(frozen),flush=True)
    return frozen


def ready(root,key,previous,image):
    prefix=previous[-1]
    lock=HOME/key/"before.json"
    forecasts=HOME/key/"predictions.json.gz"
    expected=protocol(root,previous)
    record=read(root/lock)
    pending=load_gz(root/forecasts)
    if (read(root/PLAN)!=expected or record["protocol"]!=tag(expected)
            or record["prior"]!=prefix["hash"] or prefix["build"]!=TARGETS[key]
            or record["build"]!=key or record["image"]!=image
            or record["compiler"]!=digest(root/"dependencies"/(key+".json"))
            or record["mode"]!="before registration" or record["new"]!=len(pending)
            or record["rows"]!=tag(pending)):
        raise ValueError("unmatched first-appearance forecast")
    return [str(PLAN),str(lock),str(forecasts),*CODE]


def labelled(table):
    result={}
    for name,file,line,size,binding,module in table["symbols"]:
        identity=module,name
        result[identity]=(file,line,size,binding) if identity not in result else None
    return result


def score(root,item,meta,model,text,previous):
    key=item["build"]
    source_doc=read(root/"models/localizer"/(key+".json"))
    raw=load_gz(root/"analysis/localizer"/(key+".json.gz"))
    if tag(raw)!=source_doc["results"] or item["hash"]!=source_doc["ledger"]:
        raise ValueError("different historical file proposals")
    arch=meta.get("arch","x86_64")
    truth=labelled(verified_index(root,item,meta)) if raw or key in TARGETS else {}
    locked=None
    pending=None
    if key in TARGETS:
        ready(root,key,previous,meta["image"])
        locked=read(root/HOME/key/"before.json")
        if locked["weights"]!=tag(model.dump()) or locked["train"]!=model.samples:
            raise ValueError("different pre-update model")
        before=load_gz(root/HOME/key/"predictions.json.gz")
        pending={(r[0],r[1]):r for r in before}
        known={i for i in pending if truth.get(i) and truth[i][0]}
        if len(pending)!=len(before) or known!={(r[0],r[1]) for r in raw}:
            raise ValueError("first-appearance labels do not match the frozen set")
    metrics={group:tally() for group in ("all","built_in","modules")}
    update=Model()
    excluded=0
    outcomes=[]
    for sample in raw:
        mod,name,path,line=sample[:4]
        identity=mod,name
        location=truth[identity]
        if not location or location[:2]!=(path,line):
            raise ValueError("different compiler label")
        shape=location[2:]
        proposed,token,brace,first="",0,0,0
        if sample[6]:
            proposed,token=sample[4:6]
            if sample[8]&2:
                brace,first=text.position(key,meta,proposed,name,token)
        site=at_site(identity,shape,arch,proposed,token,brace,first)
        if pending is not None:
            row=row_for(model,identity,shape,arch,proposed,token,brace,first)
            if row!=pending[identity]:
                raise ValueError("projection changed while scoring "+str(identity))
        if line<=0 or path.startswith("@build/"):
            excluded+=1
            continue
        guess=model.project(site) if site else None
        for group in ("all","modules" if mod else "built_in"):
            count(metrics[group],site,guess,path,line,proposed)
        if site:
            update.learn(site,path,line)
        if pending is not None:
            outcomes.append([*row,path,line])
    return dict(build=key,ledger=item["hash"],ranker=tag(source_doc),prior=model.samples,
                forecast=tag(locked) if locked else None,excluded=excluded,metrics=metrics,
                labels=len(raw),added=update.samples,delta=tag(update.dump()),
                results=tag(outcomes) if locked else None),update.dump(),outcomes


def walk(entries,root=ROOT,source=None,archive=None,images=None,next_key=None,check=False):
    plan=protocol(root,entries)
    if not (root/PLAN).exists() and any((root/"builds"/k/"build.json").exists() for k in TARGETS):
        raise ValueError("policy requires unused transfer builds")
    put(root/PLAN,plan,check)
    if next_key:
        if (check or TARGETS[next_key]!=entries[-1]["build"]
                or any(r["build"]==next_key for r in entries)):
            raise ValueError("unexpected projection order")
    rank.validate(root,entries)
    need=[e["build"] for e in entries if check or not (root/RECORD/(e["build"]+".json")).exists()]
    text=Text(root,source,archive,need) if need else None
    previous=[]
    last=None
    model=Model()
    for item in entries:
        k=item["build"]
        meta=read(root/"builds"/k/"build.json")
        out=root/RECORD/(k+".json")
        learned=root/HOME/k/"update.json.gz"
        if k in need:
            if check and k in TARGETS:
                project(root,item,k,meta,previous,model,source,archive,images,False)
            doc,delta,results=score(root,item,meta,model,text,previous)
            block(learned,delta,check)
            if k in TARGETS:
                block(root/RECORD/(k+".json.gz"),results,check)
            doc.update(previous=last,protocol=tag(plan))
            put(out,doc,check)
            m=doc["metrics"]["all"]
            print(k,"eligible",m["eligible"],"token",m["token"],"brace",m["brace"],
                  "selected",m["selected"],"accepted",m["offered"],flush=True)
        else:
            doc=read(out)
            delta=load_gz(learned)
        if (doc["ledger"]!=item["hash"] or doc["previous"]!=last or doc["prior"]!=model.samples
            or doc["protocol"]!=tag(plan) or doc["ranker"]!=tag(read(root/"models/localizer"/(k+".json")))
            or doc["delta"]!=tag(delta)):
            raise ValueError("inconsistent entry-line model chain "+k)
        model.extend(delta)
        if model.samples!=doc["prior"]+doc["added"]:
            raise ValueError("incorrect entry-line update "+k)
        previous.append(item)
        last=tag(doc)
    if next_key:
        meta=read(root/"builds"/next_key/"build.json")
        project(root,None,next_key,meta,entries,model,source,archive,images,True)
    print("Learned",model.samples,"first appearances",tag(model.dump()),flush=True)
    return model


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    single=p.add_mutually_exclusive_group()
    single.add_argument("--source",type=Path)
    single.add_argument("--archive",type=Path)
    p.add_argument("--images",type=Path)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--next",choices=list(TARGETS))
    mode.add_argument("--check",action="store_true")
    opt=p.parse_args()
    walk(ledger(ROOT),ROOT,opt.source,opt.archive,opt.images,opt.next,opt.check)
