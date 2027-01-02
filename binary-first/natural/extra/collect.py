"""Independent collection of the follow-up using the frozen primary generator."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from local import payload
from session import FINISHED, generate
from shared import check, encode, filehash, record, save, sha
from study.collect import N, freeze as original, verify
from .baseline import HERE
from .data import visible
from .requests import REQUESTS

OBS = HERE/"observations"
PROTOCOL = HERE/"schedule.json"


def freeze(create=False):
    prompts = {name:dict(language=lang, payload=payload(text)[0]["payload"],
                         visible=[[sha(x),code,sha(y)] for x,(code,y) in visible(name)])
               for name,(lang,text) in REQUESTS.items()}
    inputs = "PLAN.md requests.py answers.py baseline.py assisted/initial.json collect.py data.py cases.json verify.py".split()
    plan = dict(primary=original(), prompts=prompts, order=list(REQUESTS), workers=N, attempts=3,
                files={name:filehash(HERE/name) for name in inputs})
    record(PROTOCOL,encode(plan), create)
    return filehash(PROTOCOL)


def history(path, name, partial=False):
    rows, cases = [], visible(name)
    for i in range(3):
        file = path/f"{name}-{i+1}.json"
        if partial and not file.exists():
            break
        row = json.loads(file.read_bytes())
        check(row["name"] == name and row["schedule"] == filehash(PROTOCOL) and row["index"] == i+1,
              "answer identity")
        verify(row, REQUESTS[name][1], i, rows, cases)
        rows.append(row)
        if row["outcome"]["status"] in FINISHED:
            break
    return rows


def run(directory, socket):
    protocol = freeze()
    directory.mkdir(exist_ok=True, parents=True,mode=0o700)
    check(not (directory/"collection.json").exists(),"use an empty directory for a new collection")
    batch = 1+max((json.loads(p.read_bytes())["invocation"] for p in directory.glob("*.json")),default=0)
    start = time.monotonic_ns()

    def process(name):
        prior = history(directory,name,True)
        begin = time.monotonic_ns()
        print("begin", name, len(prior), flush=True)

        def keep(index,row):
            elapsed = time.monotonic_ns()-start
            report = dict(name=name, index=index+1, invocation=batch, started_ns=begin-start, since_start_ns=elapsed,
                          schedule=protocol, **row)
            save(directory/f"{name}-{index+1}.json",encode(report))
            print(name,index+1,row["model"]["usage"]["completion_tokens"],row["outcome"]["status"],flush=True)

        generate(REQUESTS[name][1],socket,visible(name),3,emit=keep,resume=prior)

    with ThreadPoolExecutor(N) as threads:
        list(threads.map(process, REQUESTS))
    elapsed = time.monotonic_ns()-start
    files = {p.name:filehash(p) for p in directory.glob("*.json")}
    save(directory/"collection.json", encode(dict(schedule=protocol,invocations=batch,records=files,
                                                  final_invocation_ns=elapsed)))
    print("done", len(files), "answers", flush=True)


def load(directory=OBS):
    receipt = json.loads((directory/"collection.json").read_bytes())
    check(receipt["schedule"] == freeze(), "changed protocol")
    rows = {name:history(directory,name) for name in REQUESTS}
    expected = {f"{k}-{i+1}.json" for k,entries in rows.items() for i in range(len(entries))}
    check(set(receipt["records"]) == expected == {p.name for p in directory.glob("*.json")} - {"collection.json"},
          "incomplete or extra files")
    for kind,entries in rows.items():
        for i,entry in enumerate(entries,1):
            path = directory/f"{kind}-{i}.json"
            check(receipt["records"][path.name] == filehash(path), "answer hash changed")
            check(1 <= entry["invocation"] <= receipt["invocations"] and entry["since_start_ns"] > entry["started_ns"],
                  "invalid time origin")
            if entry["invocation"] == receipt["invocations"]:
                check(entry["since_start_ns"] <= receipt["final_invocation_ns"], "timestamp after completion")
    print(len(rows), "requests", len(expected), "answers")
    return rows


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["register","run","verify","check"])
    cli.add_argument("--socket", type=Path)
    cli.add_argument("--directory", type=Path, default=OBS)
    args = cli.parse_args()
    if args.action == "run":
        if not args.socket:
            cli.error("provide --socket")
        run(args.directory,args.socket)
    elif args.action == "verify":
        load(args.directory)
    else:
        print(freeze(args.action == "register"))
