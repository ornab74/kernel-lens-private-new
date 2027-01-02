"""Check changed proposals, lift new successes and replay the replication corpus."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from blocks import native
from check import generated
from paired.score import cases,recheck
from replication import examine
from replication.corpus import REGISTRY,obtain
from roundtrip import reconstruct
from shared import check,encode,filehash,read_program,record,save,sha
from study.evaluate import observe,store
from .select import BASE,HERE,decisions,freeze,read

NATIVE,REBUILD,FRESH = (HERE/f for f in ("native.json","rebuild.json","replication.json"))
APPS = HERE/"generated"


def source(entry):
    key = entry["name"]
    if entry["model"]=="4b":
        return read(BASE/"paired/batch-native.json")["answers"][key]
    if entry["panel"]=="study":
        return read(BASE/"study/autonomous/native.json")["answers"][key]["attempts"][0]
    return read(BASE/"extra/autonomous-native.json")["answers"][key][0]


def assess(create):
    results,details = {},{}
    for key,entry in decisions().items():
        baseline = source(entry)
        proposal = entry["result"]
        state = proposal["decision"]
        q = results[key] = dict(original=baseline["visible"],baseline=baseline["solved"],
                                selected=state,solved=baseline["solved"])
        if state!="TRANSLATED":
            if state=="ORIGINAL":
                check(baseline["visible"] in ("MISMATCH","MATCH") and
                      baseline["image"]["sha256"]==proposal["image"],"raw score mismatch")
            else:
                check(state==baseline["visible"] and not q["solved"],"unmodified decision")
            continue
        check(q["original"]=="FORMAT" and not q["solved"],"changed parseable answer")
        data = cases(entry["panel"],entry["target"])
        _,raw = generated(native(proposal["text"]))
        check(sha(raw)==proposal["image"],"new translation")
        with TemporaryDirectory() as tmp:
            image = Path(tmp)/"app"
            save(image,raw,True)
            rows = {k:observe(image,x,y) for k,x,y in data}
        failed = [k for k,v in rows.items() if not v["ok"]]
        check(len(rows)==baseline["assigned"]==len(data),"number of tests")
        q.update(solved=not failed,assigned=len(rows),passed=len(rows)-len(failed),failures=failed)
        details[key] = rows
        if not failed:
            folder = APPS/key
            record(folder/"app",raw,create)
            if create:
                (folder/"app").chmod(0o700)
            record(folder/"reply.json",encode(dict(text=proposal["text"])),create)
        print(key,q["passed"],"/",len(rows),failed[:3],flush=True)
    store(NATIVE,details,dict(protocol=freeze(),answers=results),create)


def accepted():
    entries = decisions()
    report = read(NATIVE)
    check(report["protocol"]==freeze() and report["answers"].keys()==entries.keys(),"native inventory")
    selected = {k for k,q in report["answers"].items() if q["selected"]=="TRANSLATED" and q["solved"]}
    check(selected==({p.name for p in APPS.iterdir()} if APPS.exists() else set()),"generated directory mismatch")
    for key in sorted(selected):
        entry = entries[key]
        folder = APPS/key
        check(filehash(folder/"app")==entry["result"]["image"] and
              read(folder/"reply.json")=={"text":entry["result"]["text"]},"changed candidate")
        yield key,entry,folder


def rebuild(create,audit=False):
    results,details = {},{}
    for key,entry,folder in accepted():
        raw = read_program(folder/"app")
        _,_,files,_ = reconstruct(raw,False)
        for name,body in files.items():
            record(folder/name,body,create)
        n = read(NATIVE)["answers"][key]["assigned"]
        results[key] = dict(image=sha(raw),files={k:sha(v) for k,v in files.items()},cases=n)
        if not audit:
            with TemporaryDirectory() as tmp:
                work = Path(tmp)
                examine.programs(folder,work,False)
                inputs = cases(entry["panel"],entry["target"])
                check(n==len(inputs),"wrong number of tests")
                details[key] = recheck(work,inputs,False)
            print(key,n*4,"successful C checks",flush=True)
    header = dict(native=filehash(NATIVE),applications=results)
    if audit:
        check(all(read(REBUILD)[k]==v for k,v in header.items()),"different rebuild data")
    else:
        store(REBUILD,details,header,create)


def replicate(create,audit=False):
    results = read(FRESH)["results"] if audit else {}
    registry = read(REGISTRY)["tasks"]
    for key,entry,folder in accepted():
        panel,target = entry["panel"],entry["target"]
        if not audit:
            tests = obtain(panel,target)
            with TemporaryDirectory() as tmp:
                work = Path(tmp)
                examine.programs(folder,work,False)
                results[key] = {p:examine.evaluate(work/p,tests) for p in examine.PHASES}
        count = registry[panel+"/"+target]["count"]
        examine.check_record(results[key],count)
        print(key,sum(q["ok"] for q in results[key].values()),"/",5*count,"fresh processes",flush=True)
    check(results.keys()==read(REBUILD)["applications"].keys(),"fresh input count")
    record(FRESH,encode(dict(registry=filehash(REGISTRY),rebuild=filehash(REBUILD),results=results)),create)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("native","rebuild","replicate","audit"))
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    if args.phase=="audit":
        rebuild(False,True)
        replicate(False,True)
    else:
        dict(native=assess,rebuild=rebuild,replicate=replicate)[args.phase](args.create)
