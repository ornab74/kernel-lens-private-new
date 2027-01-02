"""Replay two repair policies. All selection happens before the scorer imports the withheld cases."""
from argparse import ArgumentParser
import json

from blocks import proposal
from direct import image
from shared import ROOT, check, encode, filehash, record, sha
from study import collect as study
from extra import collect as extra
from .search import search

HERE = ROOT/"repair"
SCHEDULE = HERE/"schedule.json"
PANELS = ("study","extra")
SELECTED = HERE/"selected"
MODES = ("early","late")


def freeze(create=False):
    names = "PLAN.md notation.py edits.py search.py ask.py collect.py evaluate.py measure.py".split()
    from study.bench import schedule
    spec = dict(panels=[study.freeze(),extra.freeze()],timing=schedule(),modes=MODES,
                cohort=filehash(ROOT/"cohort.py"),portable=filehash(ROOT/"portable/emit"),
                files={n:filehash(HERE/n) for n in names})
    record(SCHEDULE,encode(spec),create)
    return filehash(SCHEDULE)


def dataset(panel):
    if panel=="study":
        history = study.load()
        for name,group,target,prompt in study.panel():
            if group!="negative":
                yield name,group,target,history[name],study.examples_for(group,target)
    else:
        history = extra.load()
        for name in extra.REQUESTS:
            yield name,"additional",name,history[name],extra.visible(name)


def policy(history,examples):
    trials,answers,index = {},{},{}
    policies = {}

    def consider(i):
        if i not in trials:
            first = [x["model"]["text"] for x in history[:i]]
            winner,info = search(first,examples)
            if winner is not None:
                digest = sha(image(proposal(winner)))
                index.setdefault(digest,len(index)+1)
                key = index[digest]
                answers.setdefault(str(key),winner)
                info.update(image=digest,choice=key)
            trials[i] = info
        return trials[i]

    for mode in MODES:
        used = []
        key = None
        for i,row in enumerate(history,1):
            status = row["outcome"]["status"]
            if status not in ("MISMATCH","FORMAT"):
                break
            if mode=="late" and i<len(history):
                continue
            info = consider(i)
            used.append(i)
            status = info["decision"]
            if status!="EXHAUSTED":
                key = info.get("choice")
                break
        policies[mode] = dict(calls=i,method="repair" if key else "model" if status=="MATCH" else "none",
                              selected=key,searches=used,decision=status)
    return policies,{str(i):t for i,t in trials.items()},answers


def collect(panel,create):
    spec = freeze()
    path = SELECTED/(panel+".json")
    evidence = (study.ARCHIVE if panel=="study" else extra.OBS)/"collection.json"
    saved = {} if create else json.loads(path.read_bytes())["requests"]
    requests = {}
    for name,group,target,history,examples in dataset(panel):
        policies,trials,answers = policy(history,examples)
        for trial,info in trials.items():
            if not create:
                previous = saved[name]["trials"][trial]
                for k in ("wall_ns","cpu_ns"):
                    check(type(previous[k]) is int and previous[k]>0,"bad timer")
                    info[k] = previous[k]
        selections = {}
        for k,text in answers.items():
            f = SELECTED/f"{name}-{k}.json"
            record(f,encode(dict(text=text)),create)
            selections[k] = filehash(f)
        tokens = [x["model"]["usage"]["completion_tokens"] for x in history]
        elapsed = [x["model"]["elapsed_ns"] for x in history]
        requests[name] = dict(group=group,target=target,policies=policies,trials=trials,answers=selections,
                              tokens=tokens,model_ns=elapsed)
        print(name,*(mode+"="+p["method"]+str(p["calls"]) for mode,p in policies.items()),flush=True)
    check(len(requests)==(20 if panel=="study" else 8),"request count")
    record(path,encode(dict(protocol=spec,source=filehash(evidence),requests=requests)),create)
    print(panel,len(requests),"requests",sum(len(q["answers"]) for q in requests.values()),"selected variants")


def selections(panel):
    f = SELECTED/(panel+".json")
    report = json.loads(f.read_bytes())
    evidence = (study.ARCHIVE if panel=="study" else extra.OBS)/"collection.json"
    check(report["protocol"]==freeze() and report["source"]==filehash(evidence),"changed selection inputs")
    for name,row in report["requests"].items():
        keys = {str(p["selected"]) for p in row["policies"].values() if p["selected"] is not None}
        check(keys==row["answers"].keys(),"unused or missing selection")
        for k,digest in row["answers"].items():
            path = SELECTED/f"{name}-{k}.json"
            check(filehash(path)==digest,"changed proposal")
    return report["requests"]


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("panel",choices=(*PANELS,"register","check"))
    parser.add_argument("--create",action="store_true")
    args = parser.parse_args()
    if args.panel in PANELS:
        collect(args.panel,args.create)
    else:
        print(freeze(args.panel=="register"))
