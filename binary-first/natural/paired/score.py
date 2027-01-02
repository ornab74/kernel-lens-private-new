"""Test every new 4B first response. Recover source in a separate stage after native scoring."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from shared import check,encode,filehash,read_program,record,sha
from .collect import HERE,OBS,freeze,load,read,requests

PROGRAMS = HERE/"generated"
KINDS = ("batch","live")


def cases(panel,target):
    if panel=="live":
        from live.fixtures import contracts
    elif panel=="extra":
        from extra.data import contracts
    else:
        from study.validate import contracts
    return list(contracts(target))


def first(model,panel,group,target):
    text = model["text"]
    if panel=="live":
        from live.engine import code,screen
        from live.examples import visible
        from live.score import measure
        verdict,_ = screen(text,visible(target))
        raw = code(text) if "image" in verdict else None
        state,details = measure(raw,cases(panel,target))
        state["visible"] = verdict["status"]
    else:
        from session import screen
        if group=="negative":
            # No examples means no execution, even for an unwanted proposed program.
            decision = screen(text,[])[0]["status"]
            return dict(visible=decision,solved=decision==target),{},None
        if panel=="extra":
            from extra.data import visible
        else:
            from study.fixtures import visible
        from study.evaluate import trial
        verdict,_ = screen(text,visible(target))
        state,details,raw = trial(dict(model=model,outcome=verdict,index=1),cases(panel,target))
        del state["check_ns"]
        del verdict["check_ns"]
    if "message" in verdict:
        state["message"] = verdict["message"]
    check(not state["solved"] or (state["visible"]=="MATCH" and raw is not None), "inconsistent verdict")
    return state,details,raw


def assess(kind,create):
    from study.evaluate import store
    models = load()
    answers,observations = {},{}
    for name,panel,group,target,_,_ in requests():
        if (panel=="live")!=(kind=="live"):
            continue
        state,details,raw = first(models[name],panel,group,target)
        answers[name] = dict(panel=panel,group=group,target=target,**state)
        observations[name] = details
        folder = PROGRAMS/name
        if group!="negative" and state["solved"]:
            record(folder/"app",raw,create)
            record(folder/"reply.json",encode(dict(text=models[name]["text"])),create)
            if create:
                (folder/"app").chmod(0o700)
            check((folder/"app").stat().st_mode&0o100,"program mode")
        else:
            check(not folder.exists(),"unverified application")
        print(name,state["visible"],state.get("passed","-"),state.get("assigned","-"),state["solved"],flush=True)
    summary = dict(answers=answers,schedule=freeze(),collection=filehash(OBS/"collection.json"))
    store(HERE/(kind+"-native.json"),observations,summary,create)


def accepted(kind):
    report = read(HERE/(kind+"-native.json"))
    check(report["schedule"]==freeze() and report["collection"]==filehash(OBS/"collection.json"),"native ledger")
    expected = {k for k,p,*_ in requests() if (p=="live")==(kind=="live")}
    check(report["answers"].keys()==expected, "response coverage")
    for name,info in report["answers"].items():
        if info["group"]!="negative" and info["solved"]:
            check(info["passed"]==info["assigned"]==info["ran"] and info["assigned"]>0,"incomplete tests")
            yield name,info,PROGRAMS/name


def recheck(work,rows,interactive):
    from replication.examine import PHASES
    from live.score import exercise
    from study.evaluate import observe
    results = {}
    for phase in PHASES[1:]:
        outcomes = {}
        for key,*values in rows:
            result = exercise(work/phase,*values) if interactive else observe(work/phase,*values)
            check(result["ok"],(phase,key,result))
            outcomes[key] = result
        results[phase] = outcomes
    return results


def rebuild(kind,create=False,inspect=False):
    from reader import describe
    from replication.examine import programs
    from roundtrip import reconstruct
    from study.evaluate import store
    summary,details = {},{}
    for name,q,folder in accepted(kind):
        raw = read_program(folder/"app")
        check(describe(raw)==q["image"],"wrong application")
        _,_,files,_ = reconstruct(raw,kind=="live")
        for path,data in files.items():
            record(folder/path,data,create)
        answer = read(folder/"reply.json")["text"]
        check(answer==read(OBS/(name+".json"))["model"]["text"],"changed response")
        summary[name] = dict(image=sha(raw),files={f:sha(v) for f,v in files.items()},cases=q["assigned"])
        if not inspect:
            inputs = cases(q["panel"],q["target"])
            check(len(inputs)==q["assigned"],"native coverage")
            with TemporaryDirectory() as tmp:
                path = Path(tmp)
                programs(folder,path,kind=="live")
                details[name] = recheck(path,inputs,kind=="live")
            print(name,4*len(inputs),"successful C checks",flush=True)
    path = HERE/(kind+"-rebuild.json")
    meta = dict(applications=summary,native=filehash(HERE/(kind+"-native.json")))
    if inspect:
        check(all(read(path)[k]==v for k,v in meta.items()),"changed rebuilds")
    else:
        store(path,details,meta,create)
    print(kind,len(summary),"binary to C round trips")


def replicate(kind,create=False,audit=False):
    from replication.corpus import REGISTRY,obtain
    from replication.examine import PHASES,check_record,evaluate,programs
    registry = read(REGISTRY)
    archive = HERE/(kind+"-replication.json")
    results = read(archive)["results"] if audit else {}
    tasks = {}
    for name,q,folder in accepted(kind):
        panel,target = q["panel"],q["target"]
        task = panel+"/"+target
        n = registry["tasks"][task]["count"]
        tasks[name] = dict(task=task,image=filehash(folder/"app"),n=n)
        if not audit:
            inputs = obtain(panel,target)
            with TemporaryDirectory() as tmp:
                path = Path(tmp)
                programs(folder,path,kind=="live")
                results[name] = {p:evaluate(path/p,inputs) for p in PHASES}
        check_record(results[name],n)
        ok = sum(x["ok"] for x in results[name].values())
        print(name,ok,"/",5*n,"additional processes passed",flush=True)
    check(set(tasks)==set(results),"extra replication data")
    meta = dict(registry=filehash(REGISTRY),applications=tasks,results=results,
                rebuild=filehash(HERE/(kind+"-rebuild.json")))
    record(archive,encode(meta),create)


def activate(kind):
    if kind=="live":
        from live.target import select
        select()


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("kind",choices=KINDS)
    parser.add_argument("phase",choices=("native","rebuild","replicate","audit"))
    parser.add_argument("--create",action="store_true")
    args = parser.parse_args()
    activate(args.kind)
    if args.phase=="audit":
        rebuild(args.kind,inspect=True)
        replicate(args.kind,audit=True)
    else:
        dict(native=assess,rebuild=rebuild,replicate=replicate)[args.phase](args.kind,args.create)
