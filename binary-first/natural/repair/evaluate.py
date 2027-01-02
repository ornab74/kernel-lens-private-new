"""Score preselected proposals, then lift, rebuild and compare each fully correct addition."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from blocks import native
from check import build, generated, run
from machine import evaluate
from portable.export import WRITER, pack_plan
from program import display
from readable import lift
from reader import decode, describe
from recover import recover
from shared import ROOT, check, encode, filehash, read_program, record, save, sha
from study.evaluate import observe, store
from study.validate import contracts as primary, receipt
from extra.data import contracts as followup
from .collect import HERE, MODES, PANELS, SELECTED, selections

DEST = HERE/"generated"
NATIVE = HERE/"native.json"
REBUILD = HERE/"rebuild.json"
BASE = {"study":ROOT/"study/autonomous/native.json","extra":ROOT/"extra/autonomous-native.json"}


def data(panel,target):
    return (primary if panel=="study" else followup)(target)


def one(panel,name,row,k,create):
    key = name+"-"+k
    text = json.loads((SELECTED/(key+".json")).read_bytes())["text"]
    plan,elf = generated(native(text))
    selections = [v["image"] for v in row["trials"].values() if str(v.get("choice"))==k]
    check(selections and set(selections)=={sha(elf)},"unexpected image")
    batch = list(data(panel,row["target"]))
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"app"
        save(path,elf,True)
        observations = {label:observe(path,x,y) for label,x,y in batch}
    passed = sum(o["ok"] for o in observations.values())
    result = dict(panel=panel,group=row["group"],request=name,target=row["target"],
                  assigned=len(batch),passed=passed,solved=passed==len(batch),image=describe(elf),
                  failures=[k for k,v in observations.items() if not v["ok"]])
    if result["solved"]:
        folder = DEST/key
        _,x,y = batch[0]
        source = ROOT/panel/"observations"/(name+"-1.json")
        prompt = json.loads(source.read_bytes())["model"]["request"]
        for f,b in (("app",elf),("input",x),("expected",y[1]),("request.txt",(prompt+"\n").encode()),
                    ("plan.act",pack_plan(plan))):
            record(folder/f,b,create)
        if create:
            (folder/"app").chmod(0o700)
        check((folder/"app").stat().st_mode&0o100,"missing executable bit")
    else:
        check(not (DEST/key).exists(),"failed program present")
    print(key,passed,"/",len(batch),"passed",result["failures"][:2],flush=True)
    return result,observations


def compare(row,baseline,selected,name):
    targets = {}
    for mode,p in row["policies"].items():
        calls = p["calls"]
        if p["method"]=="repair":
            k = name+"-"+str(p["selected"])
            status = selected[k]
        elif p["method"]=="model":
            check(baseline["visible"]=="MATCH" and calls==len(row["tokens"]),"model gate")
            k,status = None,baseline
        else:
            k,status = None,dict(solved=False)
        searched = [row["trials"][str(i)] for i in p["searches"]]
        yes = status["solved"]
        targets[mode] = dict(method=p["method"],solved=yes,program=k,calls=calls,
                             gain=yes and not baseline["solved"],loss=baseline["solved"] and not yes,
                             overfit=p["method"]!="none" and not yes,
                             saved_calls=len(row["tokens"])-calls,saved_tokens=sum(row["tokens"][calls:]),
                             omitted_model_ns=sum(row["model_ns"][calls:]),
                             model_ns=sum(row["model_ns"][:calls]),tokens=sum(row["tokens"][:calls]),
                             **{key:sum(x[key] for x in searched) for key in
                                ("tried","interpreted","executions","native","wall_ns","cpu_ns")})
    return dict(group=row["group"],baseline=baseline["solved"],**targets)


def assess(create):
    results,details,policies = {},{},{}
    for panel in PANELS:
        reference = json.loads(BASE[panel].read_bytes())["answers"]
        for name,row in selections(panel).items():
            baseline = reference[name]["attempts"][-1] if panel=="study" else reference[name][-1]
            for k in row["answers"]:
                key = name+"-"+k
                results[key],details[key] = one(panel,name,row,k,create)
            policies[name] = compare(row,baseline,results,name)
    check(len(policies)==28,"incorrect panel size")
    if DEST.exists():
        check({p.name for p in DEST.iterdir() if p.is_dir()}=={k for k,s in results.items() if s["solved"]},
              "unexpected program")
    totals = {}
    for group in ("original","paraphrase","additional","all"):
        rows = [r for r in policies.values() if group=="all" or r["group"]==group]
        outcomes = {}
        for mode in MODES:
            fields = set(rows[0][mode])-{"method","program"}
            outcomes[mode] = {k:sum(r[mode][k] for r in rows) for k in fields}
        totals[group] = dict(count=len(rows),baseline=sum(r["baseline"] for r in rows),**outcomes)
        print(group,*(totals[group][mode]["solved"] for mode in MODES),"of",len(rows))
    inputs = {p:dict(selected=filehash(SELECTED/(p+".json")),native=filehash(BASE[p])) for p in PANELS}
    store(NATIVE,details,dict(inputs=inputs,programs=results,requests=policies,totals=totals),create)


def rebuild(create):
    import subprocess
    reports,details,counts = {},{},Counter()
    for key,meta in json.loads(NATIVE.read_bytes())["programs"].items():
        if not meta["solved"]:
            continue
        folder = DEST/key
        raw = read_program(folder/"app")
        check(describe(raw)==meta["image"],"changed input")
        plan = decode(raw)
        # Two independent writers and two separate readers of the actual emitted machine code.
        packed = (folder/"plan.act").read_bytes()
        check(subprocess.check_output([WRITER],input=packed,timeout=5)==raw,"portable writer")
        plain = recover(raw)
        readable,graph = lift(raw)
        record(folder/"operations.txt",display(plan).encode(),create)
        observations = {}
        with TemporaryDirectory() as tmp:
            executables = {}
            for label,source in (("recovered",plain),("readable",readable)):
                record(folder/(label+".c"),source,create)
                for cc in ("gcc","tcc"):
                    target = Path(tmp)/(label+"-"+cc)
                    build(cc,source,target)
                    executables[target.name] = target
            for label,x,y in data(meta["panel"],meta["target"]):
                outputs = {k:run(path,x,10) for k,path in executables.items()}
                if label!="workload":
                    outputs["evaluator"] = evaluate(plan,x,budget=20_000_000)
                for name,pair in outputs.items():
                    check(pair==y,(key,name,label,receipt(pair),receipt(y)))
                    counts[name]+=1
                observations[label] = {n:receipt(value) for n,value in outputs.items()}
        check(len(observations)==meta["assigned"],"missing rebuild")
        reports[key] = dict(image=sha(raw),plain=sha(plain),readable=sha(readable),plan=sha(packed),
                            target=meta["target"],panel=meta["panel"],graph=graph,cases=len(observations))
        details[key] = observations
        print(key,len(observations),"cases checked",flush=True)
    store(REBUILD,details,dict(native=filehash(NATIVE),writer=filehash(WRITER),
                                applications=reports,counts=counts),create)
    print(counts)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("native","rebuild"))
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    (assess if args.phase=="native" else rebuild)(args.create)
