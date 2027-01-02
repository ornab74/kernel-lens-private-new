"""Score interactive and batch behavior first. Recover source only for fully verified applications."""
from argparse import ArgumentParser
from collections import Counter
import gzip
import json
from pathlib import Path
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory

from .target import HERE,active
from .baseline import ASSISTED,PROPOSALS,confirm
from .collect import OBS,load
from .fixtures import INDEX,contracts
from .requests import REQUESTS
from .protocol import flatten,observe
from shared import check,encode,filehash,read_program,record,save,sha

GROUPS = ("assistant","local")


def keep(path,data,meta,create):
    raw = encode(data)
    archive = path.with_suffix(".json.gz")
    if create and not archive.exists():
        save(archive,gzip.compress(raw,mtime=0))
    check(gzip.decompress(archive.read_bytes())==raw,"transcript evidence differs")
    record(path,encode(dict(observations=sha(raw),**meta)),create)


def output(group,name):
    return HERE/("examples" if group=="assistant" else "generated")/name


def exercise(path,rows,plan=None,short=True):
    from check import run
    from machine import evaluate
    x,y = flatten(rows)
    result = {}
    for k,raw in (("burst",x),("unterminated",x[:-1] if x and not x.endswith(b"\n\n") else None)):
        if raw is None:
            continue
        try:
            status,reply = run(path,raw,timeout=10)
            result[k] = dict(ok=status==0 and reply==y,status=status,output=sha(reply))
        except (ValueError,TimeoutExpired) as error:
            result[k] = dict(ok=False,failure=type(error).__name__)
    if result["burst"]["ok"]:
        for label,flag in (("serial",False),("fragmented",True)):
            obs,_ = observe(path,rows,fragment=flag,timeout=3)
            result[label] = obs
            if not obs["ok"]:
                break
        if plan is not None and short:
            try:
                status,reply = evaluate(plan,x,budget=20_000_000)
                result["interpreter"] = dict(ok=status==0 and reply==y,status=status,output=sha(reply))
            except ValueError as error:
                result["interpreter"] = dict(ok=False,failure=str(error))
    return dict(ok=all(r["ok"] for r in result.values()),modes=result)


def measure(raw,cases):
    from reader import decode,describe
    if raw is None:
        return dict(solved=False,passed=0,assigned=len(cases),ran=0),{}
    plan = decode(raw)
    details = {}
    with TemporaryDirectory() as tmp:
        dest = Path(tmp)/"app"
        save(dest,raw,True)
        for label,rows in cases:
            details[label] = exercise(dest,rows,plan,short=label!="workload")
    failures = [k for k,v in details.items() if not v["ok"]]
    return dict(solved=not failures,passed=len(details)-len(failures),assigned=len(cases),
                ran=len(details),failures=failures,image=describe(raw)),details


def store_program(group,name,text,raw,first,create):
    dest = output(group,name)
    session = [[x[:-1].decode(),y[:-1].decode()] for x,y in first]
    for k,v in (("app",raw),("request.txt",(REQUESTS[name]+"\n").encode()),
                ("reply.json",encode(dict(text=text))),("session.json",encode(session))):
        record(dest/k,v,create)
    if create:
        (dest/"app").chmod(0o700)
    check((dest/"app").stat().st_mode&0o100,"application mode")


def assess(group,create):
    from .engine import code
    active()
    manual = group=="assistant"
    evidence = PROPOSALS if manual else OBS/"collection.json"
    history = confirm() if manual else load()
    details,summary = {},{}
    for name in REQUESTS:
        cases = list(contracts(name))
        seen,tests,raws = {},{},[]
        def score(text):
            if text is None:
                return measure(None,cases)[0],None
            raw = code(text)
            key = sha(raw)
            if key not in seen:
                stat,tests[key] = measure(raw,cases)
                seen[key] = stat
            return seen[key],raw
        if manual:
            chosen = (ASSISTED/(name+".txt")).read_text()
            chosen_method = "assistant"
            final,image = score(chosen)
            check(history[name]["image"]==final["image"],"changed assistant bytes")
            raws.append(final)
        else:
            for row in history[name]:
                native = row["selection"]["raw"]
                candidate = row["model"]["text"] if "image" in native else None
                status,_ = score(candidate)
                if candidate is not None:
                    check(native["image"]==status["image"],"changed raw model bytes")
                raws.append(status)
            selection = history[name][-1]["selection"]
            chosen,chosen_method = selection.get("answer"),selection.get("kind","none")
            final,image = score(chosen)
        if final["solved"]:
            store_program(group,name,chosen,image,cases[0][1],create)
        else:
            check(not output(group,name).exists(),"unverified program in output")
        details[name] = tests
        summary[name] = dict(raw=raws,selected=final,method=chosen_method,
                             commands=sum(len(rows) for _,rows in cases))
        print(group,name,chosen_method,"first",raws[0]["passed"],"final",final["passed"],"/",len(cases),
              final.get("failures",[])[:2],flush=True)
    totals = dict(first=sum(q["raw"][0]["solved"] for q in summary.values()),
                  final=sum(q["selected"]["solved"] for q in summary.values()),
                  assigned=sum(q["selected"]["assigned"] for q in summary.values()),
                  passed=sum(q["selected"]["passed"] for q in summary.values()),
                  successful_methods=Counter(q["method"] for q in summary.values() if q["selected"]["solved"]))
    keep(HERE/(group+"-native.json"),details,
         dict(cases=filehash(INDEX),source=filehash(evidence),answers=summary,totals=totals),create)
    print(totals)


def rebuild(group,create):
    from check import build
    from readable import lift
    from recover import recover
    from reader import describe,decode
    from program import display
    active()
    path = HERE/(group+"-native.json")
    report = json.loads(path.read_bytes())
    check(report["cases"]==filehash(INDEX),"changed sessions")
    details,apps,counts = {},{},Counter()
    for name,q in report["answers"].items():
        if not q["selected"]["solved"]:
            continue
        dest = output(group,name)
        raw = read_program(dest/"app")
        check(q["selected"]["image"]==describe(raw),"unexpected native image")
        plain = recover(raw)
        structured,graph = lift(raw)
        record(dest/"operations.txt",display(decode(raw)).encode(),create)
        with TemporaryDirectory() as tmp:
            details[name] = {}
            cases = list(contracts(name))
            for kind,source in (("readable",structured),("recovered",plain)):
                record(dest/(kind+".c"),source,create)
                for cc in ("gcc","tcc"):
                    label = kind+"-"+cc
                    exe = Path(tmp)/label
                    build(cc,source,exe)
                    checks = {}
                    for key,rows in cases:
                        checkset = exercise(exe,rows)
                        check(checkset["ok"],(name,label,key,checkset))
                        counts["sessions"]+=1
                        counts["serial_commands"]+=len(rows)
                        counts["fragmented_commands"]+=len(rows)
                        counts["batches"]+=int("unterminated" in checkset["modes"])+1
                        checks[key] = checkset
                    details[name][label] = checks
                    print(group,name,label,len(checks),"sessions",flush=True)
        apps[name] = dict(image=sha(raw),plain=sha(plain),structured=sha(structured),graph=graph,
                          answer=filehash(dest/"reply.json"))
    keep(HERE/(group+"-rebuild.json"),details,dict(native=filehash(path),applications=apps,counts=counts),create)
    print(counts)


if __name__=="__main__":
    from .target import select
    select()
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("group",choices=GROUPS)
    cli.add_argument("phase",choices=("native","rebuild"))
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    (assess if args.phase=="native" else rebuild)(args.group,args.create)
