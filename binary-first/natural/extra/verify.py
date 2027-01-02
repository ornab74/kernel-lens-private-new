"""Check first and final native answers and independently rebuild both recovered representations."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from blocks import native
from check import generated, build, run
from machine import evaluate
from program import display
from readable import lift
from reader import decode, describe
from recover import recover
from shared import check, encode, filehash, read_program, record, save, sha
from study.evaluate import trial, observe, store
from study.validate import receipt
from .baseline import HERE, ASSISTED, identity
from .collect import OBS, load
from .data import INDEX, contracts
from .requests import REQUESTS


def folder(group):
    return HERE/("examples" if group == "assistant" else "generated")


def assistant(name, cases):
    text = (ASSISTED/(name+".txt")).read_text()
    _, elf = generated(native(text))
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"program"
        save(path,elf,True)
        results = {label:observe(path,data,truth) for label,data,truth in cases}
    passed = sum(obs["ok"] for obs in results.values())
    stat = dict(assigned=len(cases), ran=len(results), passed=passed, solved=passed==len(cases),
                image=describe(elf))
    return stat, results, elf, text


def save_program(group, name, text, elf, first, create):
    dest = folder(group)/name
    _, x, (_,y) = first
    for f,data in (("request.txt",(REQUESTS[name][1]+"\n").encode()), ("input",x), ("expected",y),
                   ("app",elf), ("reply.json",encode(dict(text=text)))):
        record(dest/f,data,create)
    if create:
        (dest/"app").chmod(0o700)
    check((dest/"app").stat().st_mode & 0o100, "not executable")


def assess(group, create):
    if group == "assistant":
        evidence = ASSISTED/"initial.json"
        check(encode(identity()) == evidence.read_bytes(),"changed assistant replies")
        rows = {}
    else:
        evidence = OBS/"collection.json"
        rows = load()
    detail, summary = {}, {}
    for name in REQUESTS:
        cases = list(contracts(name))
        states, detail[name] = [], []
        if group == "assistant":
            report, comparisons, elf, text = assistant(name,cases)
            states.append(report)
            detail[name].append(comparisons)
        else:
            for row in rows[name]:
                report, comparisons, elf = trial(row,cases)
                text = row["model"]["text"]
                states.append(report)
                detail[name].append(comparisons)
        if states[-1]["solved"]:
            save_program(group,name,text,elf,cases[0],create)
        summary[name] = states
        print(name, " ".join(f'{s["passed"]}/{s["assigned"]}' for s in states), flush=True)
    success = {name for name,states in summary.items() if states[-1]["solved"]}
    if folder(group).exists():
        check(success == {p.name for p in folder(group).iterdir() if p.is_dir()}, "wrong set of applications")
    totals = {label:{k:sum(states[i][k] for states in summary.values()) for k in ("assigned","ran","passed","solved")}
              for label,i in (("first",0),("final",-1))}
    store(HERE/(group+"-native.json"),detail,dict(totals=totals, cases=filehash(INDEX), evidence=filehash(evidence),
                                                answers=summary), create)
    print(totals)


def rebuild(group, create):
    raw = HERE/(group+"-native.json")
    table = json.loads(raw.read_bytes())
    check(table["cases"] == filehash(INDEX), "changed references")
    reports, detail, counts = {}, {}, Counter()
    for name in REQUESTS:
        chosen = table["answers"][name][-1]
        if not chosen["solved"]:
            continue
        work = folder(group)/name
        image = read_program(work/"app")
        check(describe(image) == chosen["image"], "incorrect ELF")
        plan = decode(image)
        plain = recover(image)
        readable, graph = lift(image)
        record(work/"operations.txt", display(plan).encode(), create)
        results = {}
        with TemporaryDirectory() as tmp:
            executables = {}
            for label, source in (("recovered",plain),("readable",readable)):
                record(work/(label+".c"),source,create)
                for cc in ("gcc","tcc"):
                    method = label+"-"+cc
                    child = Path(tmp)/method
                    build(cc,source,child)
                    executables[method] = child
            for key, data, truth in contracts(name):
                outputs = {k:run(app,data,10) for k,app in executables.items()}
                if key != "workload":
                    outputs["evaluator"] = evaluate(plan,data,budget=20_000_000)
                for method,result in outputs.items():
                    check(result == truth,(name,key,method,receipt(result),receipt(truth)))
                    counts[method] += 1
                results[key] = {k:receipt(v) for k,v in outputs.items()}
        check(len(results) == chosen["assigned"],"case total")
        reports[name] = dict(image=sha(image),plain=sha(plain),readable=sha(readable),graph=graph,cases=len(results))
        detail[name] = results
        print(name, len(results), "four verified compiler builds", flush=True)
    store(HERE/(group+"-rebuild.json"),detail,dict(native=filehash(raw), applications=reports, checks=dict(counts)),
          create)
    print(dict(counts))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("group",choices=["assistant","autonomous"])
    cli.add_argument("phase",choices=["native","rebuild"])
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    (assess if args.phase=="native" else rebuild)(args.group,args.create)
