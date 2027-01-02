"""Score the preselected two development translations apart from all primary results."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from blocks import native
from check import build,generated,run
from machine import evaluate
from portable.export import WRITER,pack_plan
from program import display
from readable import lift
from reader import decode,describe
from recover import recover
from replication import examine
from replication.corpus import obtain,REGISTRY
from shared import ROOT,check,encode,filehash,read_program,record,save,sha
from study.evaluate import observe,store
from study.validate import contracts,receipt
from .freeze import CASES,HERE,PLAN,freeze

NATIVE = HERE/"native.json"
REBUILD = HERE/"rebuild.json"
APPS = HERE/"generated"
FRESH = HERE/"replication.json"
BASELINE = ROOT/"study/autonomous/native.json"


def direct(create):
    frozen = freeze()
    panel = json.loads(PLAN.read_bytes())["answers"]
    base = json.loads(BASELINE.read_bytes())["answers"]
    entries,results = {},{}
    for name in CASES:
        first = base[name]["attempts"][0]
        check(first["visible"]=="FORMAT" and not first["solved"],"different comparison")
        proposal = (HERE/"proposals"/(name+".json")).read_bytes()
        answer = json.loads(proposal)["text"]
        _,binary = generated(native(answer))
        check(sha(binary)==panel[name]["output"],"translated bytes differ")
        tests = list(contracts(name))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"application"
            save(path,binary,True)
            rows = {k:observe(path,x,y) for k,x,y in tests}
        failures = [k for k,d in rows.items() if not d["ok"]]
        entries[name] = dict(assigned=len(tests),passed=len(tests)-len(failures),failed=failures,
                             solved=not failures,image=describe(binary))
        results[name] = rows
        folder = APPS/name
        if not failures:
            first = json.loads((ROOT/"study/observations"/(name+"-1.json")).read_bytes())
            for k,data in (("app",binary),("input",tests[0][1]),("expected",tests[0][2][1]),
                           ("reply.json",proposal),("request.txt",(first["model"]["request"]+"\n").encode())):
                record(folder/k,data,create)
            if create:
                (folder/"app").chmod(0o700)
        else:
            check(not folder.exists(),"entry for a failed case")
        print(name,entries[name]["passed"],"/",len(tests),failures[:3])
    store(NATIVE,results,dict(selection=frozen,primary=filehash(BASELINE),answers=entries),create)


def lift_files(name):
    folder = APPS/name
    binary = read_program(folder/"app")
    plan = decode(binary)
    answer = json.loads((folder/"reply.json").read_bytes())["text"]
    check((plan,binary)==generated(native(answer)),"changed translation")
    readable,graph = lift(binary)
    files = {"operations.txt":display(plan).encode(),"plan.act":pack_plan(plan),
             "recovered.c":recover(binary),"readable.c":readable}
    return binary,plan,files,graph


def rebuild(create):
    reports,details,counts = {},{},Counter()
    base = json.loads(NATIVE.read_bytes())["answers"]
    for name,entry in base.items():
        if not entry["solved"]:
            continue
        binary,plan,files,graph = lift_files(name)
        check(describe(binary)==entry["image"],"unexpected input image")
        check(subprocess.check_output([WRITER],input=files["plan.act"],timeout=10)==binary,"portable emission")
        for k,data in files.items():
            record(APPS/name/k,data,create)
        rows = {}
        with TemporaryDirectory() as d:
            workspace = Path(d)
            for source in examine.SOURCES:
                for cc in examine.COMPILERS:
                    build(cc,files[source+".c"],workspace/(source+"-"+cc))
            for label,x,y in contracts(name):
                outputs = {k:run(workspace/k,x,10) for k in examine.PHASES[1:]}
                if label!="workload":
                    outputs["evaluator"] = evaluate(plan,x,budget=20000000)
                check(all(r==y for r in outputs.values()),"rebuild failure "+name+" "+label)
                counts.update(outputs.keys())
                rows[label] = {k:receipt(r) for k,r in outputs.items()}
        check(len(rows)==entry["assigned"],"incomplete cases")
        reports[name] = dict(image=sha(binary),target=name,panel="study",plan=sha(files["plan.act"]),
                             files={k:sha(v) for k,v in files.items()},cases=len(rows),graph=graph)
        details[name] = rows
    store(REBUILD,details,dict(native=filehash(NATIVE),applications=reports,counts=counts),create)
    print(len(reports),"translations checked",counts)


def inventory():
    entries = json.loads(REBUILD.read_bytes())["applications"]
    expected = {n for n,r in json.loads(NATIVE.read_bytes())["answers"].items() if r["solved"]}
    actual = {p.name for p in APPS.iterdir()} if APPS.exists() else set()
    check(expected==actual==set(entries),"development roster")
    for name,meta in entries.items():
        binary,_,files,graph = lift_files(name)
        check(meta["image"]==sha(binary) and meta["graph"]==graph,"reprediction")
        check((APPS/name/"reply.json").read_bytes()==(HERE/"proposals"/(name+".json")).read_bytes(),"proposal")
        for file,data in files.items():
            check(sha(data)==meta["files"][file] and (APPS/name/file).read_bytes()==data,"regenerated files")
    return entries


def replicate(action,create):
    report = {} if action=="replicate" else json.loads(FRESH.read_bytes())["results"]
    for name in inventory():
        n = json.loads(REGISTRY.read_bytes())["tasks"]["study/"+name]["count"]
        if action=="replicate":
            rows = obtain("study",name)
            with TemporaryDirectory() as d:
                tmp = Path(d)
                examine.programs(APPS/name,tmp,False)
                report[name] = {k:examine.evaluate(tmp/k,rows) for k in examine.PHASES}
        examine.check_record(report[name],n)
        print(name,n,"fresh inputs", {k:v["ok"] for k,v in report[name].items()},flush=True)
    check(report.keys()==inventory().keys(),"replication roster")
    record(FRESH,encode(dict(results=report,rebuild=filehash(REBUILD),registry=filehash(REGISTRY))),create)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("native","rebuild","replicate","audit"))
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    if args.action=="native":
        direct(args.create)
    elif args.action=="rebuild":
        rebuild(args.create)
    else:
        replicate(args.action,args.create)
