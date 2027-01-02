"""Collect local interactive answers, or verify the frozen responses without a model download."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from .target import HERE,active
from .requests import REQUESTS
from .examples import visible
from .baseline import check_selection
from .protocol import receipt
from model import SERVER,FILES,FINGERPRINT
from shared import check,encode,filehash,record,save

OBS = HERE/"observations"
INDEX = HERE/"schedule.json"
WORKERS = 4


def schedule(create=False):
    active()
    from .engine import expected
    inputs = "requests.py examples.py cases.json fixtures.py references.py baseline.py collect.py score.py".split()
    prompts = {k:dict(request=text,sessions=list(map(receipt,visible(k))),
                      initial=expected(text,[],visible(k))["payload"]) for k,text in REQUESTS.items()}
    setup = dict(workers=WORKERS,steps=2,order=list(REQUESTS),selection=check_selection(),
                 prompts=prompts,server=SERVER,dependencies=FILES,backend=FINGERPRINT,
                 sources={k:filehash(HERE/k) for k in inputs})
    record(INDEX,encode(setup),create)
    return filehash(INDEX)


def prior(directory,name,partial=False):
    from .engine import expected,FINAL,select
    tests = visible(name)
    results = []
    for i in range(1,3):
        path = directory/f"{name}-{i}.json"
        if partial and not path.exists():
            break
        data = json.loads(path.read_bytes())
        m = data["model"]
        meta = expected(REQUESTS[name],results,tests)
        check(all(m[k]==v for k,v in meta.items()),"model parameter drift")
        check(data["task"]==name and data["index"]==i and data["schedule"]==filehash(INDEX),"response provenance")
        check(m["fingerprint"]==FINGERPRINT and m["engine"]=="local" and m["elapsed_ns"]>0 and
              0<m["usage"]["completion_tokens"]<=3600,"unexpected backend result")
        check(data["end_ns"]>data["start_ns"]>=0 and data["check_ns"]>0,"duration")
        result,_ = select(m["text"],tests)
        check(encode(data["selection"])==encode(result),"visible selection drift "+name)
        results.append(data)
        if result["decision"] in FINAL:
            break
    return results


def collect(directory,socket):
    from .engine import generate
    protocol = schedule()
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    check(not (directory/"collection.json").exists(),"collection is complete")
    invocation = max([0]+[json.loads(p.read_bytes())["invocation"] for p in directory.glob("*.json")])+1
    start = time.monotonic_ns()
    def process(name):
        rows = prior(directory,name,True)
        since = time.monotonic_ns()-start
        print("begin",name,len(rows),flush=True)
        def keep(step,item):
            nonlocal since
            now = time.monotonic_ns()-start
            entry = dict(task=name,index=step,invocation=invocation,start_ns=since,end_ns=now,
                         schedule=protocol,**item)
            save(directory/f"{name}-{step}.json",encode(entry))
            s = entry["selection"]
            print(name,step,round(item["model"]["elapsed_ns"]/1e9,1),
                  s["raw"]["status"],s["decision"],s.get("kind",""),flush=True)
            since = time.monotonic_ns()-start
        generate(REQUESTS[name],socket,visible(name),keep=keep,resume=rows)
    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        list(executor.map(process,REQUESTS))
    taken = time.monotonic_ns()-start
    files = {p.name:filehash(p) for p in directory.glob("*.json")}
    save(directory/"collection.json",encode(dict(schedule=protocol,invocations=invocation,records=files,
                                                 final_invocation_ns=taken)))
    print("done",len(files),"answers",flush=True)


def load(directory=OBS):
    ledger = json.loads((directory/"collection.json").read_bytes())
    check(ledger["schedule"]==schedule(),"protocol changed")
    history = {name:prior(directory,name) for name in REQUESTS}
    expected = {f"{name}-{i}.json" for name,rows in history.items() for i in range(1,len(rows)+1)}
    actual = {p.name:filehash(p) for p in directory.glob("*.json") if p.name!="collection.json"}
    check(expected==actual.keys() and ledger["records"]==actual,"collection incomplete")
    for rows in history.values():
        for row in rows:
            check(1<=row["invocation"]<=ledger["invocations"],"invocation")
            if row["invocation"]==ledger["invocations"]:
                check(row["end_ns"]<=ledger["final_invocation_ns"],"finish time")
    print(len(history),"interactive requests,",len(actual),"checked responses")
    return history


if __name__=="__main__":
    from .target import select as target
    target()
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("register","check","run","verify"))
    parser.add_argument("--directory",type=Path,default=OBS)
    parser.add_argument("--socket",type=Path)
    args = parser.parse_args()
    if args.action=="run":
        if not args.socket:
            parser.error("provide a local socket")
        collect(args.directory,args.socket)
    elif args.action=="verify":
        load(args.directory)
    else:
        print(schedule(args.action=="register"))
