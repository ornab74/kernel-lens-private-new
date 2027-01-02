"""Register and archive one unedited 4B answer per existing request, before any tests."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from time import monotonic_ns

from extra.requests import REQUESTS
from local import LIMIT, payload, sample
from model import FINGERPRINT, PROGRAM
from shared import check, encode, filehash, record, save
from .serve import ALIAS, SERVER, MODEL, RUNTIME, SOURCES

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OBS = HERE/"observations"
PLAN = HERE/"schedule.json"
THREADS = 4
PANELS = ("study","extra","live")
FILES = """paired/PLAN.md paired/serve.py paired/collect.py paired/score.py paired/measure.py
paired/compare.py backup/manifest.json backup/pack.py model.py local.py session.py shared.py
study/schedule.json extra/schedule.json live/schedule.json study/timing-plan.json
live/timing-plan.json study/bench.py study/evaluate.py study/validate.py live/score.py live/measure.py
extra/requests.py extra/data.py live/engine.py live/protocol.py roundtrip.py
replication/examine.py replication/registry.json""".split()


def read(path):
    return json.loads(path.read_bytes())


def requests():
    for q in read(BASE/"study/schedule.json")["requests"]:
        yield q["name"], "study", q["group"], q["target"], q["request"], q["first_payload"]
    extra = read(BASE/"extra/schedule.json")
    check(list(REQUESTS)==extra["order"], "different supplemental requests")
    for k in extra["order"]:
        yield k, "extra", "supplement", k, REQUESTS[k][1], extra["prompts"][k]["payload"]
    live = read(BASE/"live/schedule.json")
    for k in live["order"]:
        row = live["prompts"][k]
        yield k, "live", "interactive", k, row["request"], row["initial"]


def settings(panel):
    return dict(seed=809317,guide_file="live/guide.txt") if panel=="live" else {}


def manifest():
    rows = {}
    for name,panel,group,target,text,first in requests():
        options = settings(panel)
        other = payload(text,**options)[0]
        check(other["payload"]==first and name not in rows, "unmatched original request "+name)
        four = payload(text,reasoning=False,**options)[0]
        rows[name] = dict(panel=panel,group=group,target=target,payload_9b=first,payload_4b=four["payload"])
    check(len(rows)==42, "prompt count")
    return dict(order=list(rows),requests=rows,source={p:filehash(BASE/p) for p in FILES},
                workers=THREADS,program=PROGRAM,server=SERVER,fingerprint=FINGERPRINT,
                weights={k:SOURCES[k][2] for k in (MODEL,RUNTIME)})


def freeze(create=False):
    record(PLAN,encode(manifest()),create)
    return filehash(PLAN)


def validate(model,panel,text,small=True):
    expected = payload(text,reasoning=not small,**settings(panel))[0]
    check(all(model[k]==v for k,v in expected.items()),"changed request, guide or sampling")
    check(model["engine"]==(ALIAS if small else "local") and model["fingerprint"]==FINGERPRINT,
          "wrong inference service")
    usage = model["usage"]
    check(usage["total_tokens"]==usage["prompt_tokens"]+usage["completion_tokens"]
          and 0<=usage["completion_tokens"]<=LIMIT and model["elapsed_ns"]>0, "bad token or timing record")
    check(isinstance(model["text"],str) and len(model["text"].encode())<=48000, "answer format")


def verified(path,item,protocol):
    name,panel,_,_,text,_ = item
    row = read(path)
    check(row["name"]==name and row["schedule"]==protocol and row["end_ns"]>row["start_ns"]>=0
          and row["invocation"]>0, "answer identity or duration")
    validate(row["model"],panel,text)
    return row


def load(directory=OBS):
    protocol = freeze()
    receipt = read(directory/"collection.json")
    check(receipt["schedule"]==protocol and receipt["invocations"]>0, "wrong collection")
    rows = {}
    for item in requests():
        name = item[0]
        path = directory/(name+".json")
        row = verified(path,item,protocol)
        check(row["invocation"]<=receipt["invocations"], "invocation id")
        if row["invocation"]==receipt["invocations"]:
            check(row["end_ns"]<=receipt["last_ns"], "late reply")
        rows[name] = row["model"]
    records = {p.name:filehash(p) for p in directory.glob("*.json") if p.name!="collection.json"}
    check(receipt["records"]==records and set(records)=={k+".json" for k in rows},"archive membership")
    return rows


def collect(directory,socket):
    protocol = freeze()
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    check(not (directory/"collection.json").exists(),"collection already completed")
    waiting,prior = [],[]
    for item in requests():
        path = directory/(item[0]+".json")
        if path.exists():
            prior.append(verified(path,item,protocol)["invocation"])
        else:
            waiting.append(item)
    invocation = max(prior,default=0)+1
    start = monotonic_ns()

    def submit(item):
        name,panel,_,_,text,_ = item
        tick = monotonic_ns()-start
        model = sample(text,socket,reasoning=False,**settings(panel))
        row = dict(schedule=protocol,name=name,invocation=invocation,start_ns=tick,
                   end_ns=monotonic_ns()-start,model=model)
        validate(model,panel,text)
        save(directory/(name+".json"),encode(row))
        print(name,model["finish"],model["usage"]["completion_tokens"],round(model["elapsed_ns"]/1e9,3),flush=True)

    with ThreadPoolExecutor(THREADS) as workers:
        list(workers.map(submit,waiting))
    elapsed = monotonic_ns()-start
    hashes = {p.name:filehash(p) for p in directory.glob("*.json")}
    check(set(hashes)=={q[0]+".json" for q in requests()},"unexpected records")
    save(directory/"collection.json",encode(dict(schedule=protocol,records=hashes,
                                                invocations=invocation,last_ns=elapsed)))
    print("Complete",len(load(directory)),"first answers")


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("register","check","run","verify"))
    cli.add_argument("--directory",type=Path,default=OBS)
    cli.add_argument("--socket",type=Path)
    args = cli.parse_args()
    if args.action=="run":
        if not args.socket:
            cli.error("provide a private --socket for the 4B service")
        collect(args.directory.resolve(),args.socket)
    elif args.action=="verify":
        print(len(load(args.directory.resolve())),"matched first requests")
    else:
        print(freeze(args.action=="register"))
