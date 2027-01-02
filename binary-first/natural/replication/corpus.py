"""Generate a disjoint replication corpus. No application proposals, binaries or model replies."""
from argparse import ArgumentParser
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from struct import pack

from shared import check,encode,filehash,record,save,sha
from live.protocol import flatten

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
REGISTRY = HERE/"registry.json"
COUNT = dict(study=4096,extra=4096,live=512)
SPACE = {"window","queue","pages","words","regions","routes","build","stack"}
FILES = ("backup/manifest.json replication/PLAN.md replication/corpus.py study/fixtures.py "
         "study/tasks.py study/references.py study/cases.json extra/data.py extra/answers.py "
         "extra/cases.json extra/requests.py live/fixtures.py live/protocol.py live/references.py "
         "live/requests.py live/cases.json").split()
SALT = "program-replication-1/"+filehash(BASE/"backup/manifest.json")


@dataclass
class Sample:
    data: bytes
    expected: bytes
    turns: list | None = None

    def stamp(self,h):
        pairs = self.turns if self.turns is not None else [(self.data,self.expected)]
        h.update(pack("<I",len(pairs)))
        for command,reply in pairs:
            h.update(pack("<II",len(command),len(reply)))
            h.update(command)
            h.update(reply)


def names():
    for panel in COUNT:
        for key in json.loads((BASE/panel/"cases.json").read_bytes()):
            yield panel,key


def draw(panel,name,rng,i):
    if panel=="live":
        from live.fixtures import random_commands,oracle
        rows = oracle(name,random_commands(name,rng.getrandbits(128),16+i%64))
        return Sample(*flatten(rows),rows)
    if panel=="study":
        from study.fixtures import random_case as generate,ORACLES
    else:
        from extra.data import sampled as generate,ORACLES
    data = generate(name,rng)
    if name in SPACE and i%2:
        fields = data.split()
        options = (b" ",b"\t",b"\n",b"  \t",b"\r\n")
        data = fields[0]+b"".join(rng.choice(options)+x for x in fields[1:])+b"\n"
    return Sample(data,ORACLES[name](data))


def corpus(panel,name):
    previous = json.loads((BASE/panel/"cases.json").read_bytes())[name]
    seed = sha((SALT+"/"+panel+"/"+name).encode())
    gen = Random(int(seed,16))
    seen = {v["input"] for v in previous.values()}
    first = len(seen)
    samples,h = [],sha256()
    for i in range(COUNT[panel]*10):
        case = draw(panel,name,gen,i)
        digest = sha(case.data)
        if digest in seen:
            continue
        seen.add(digest)
        samples.append(case)
        case.stamp(h)
        if len(samples)==COUNT[panel]:
            break
    check(len(samples)==COUNT[panel]==len(seen)-first,"insufficient distinct inputs")
    info = dict(seed=seed,stream=h.hexdigest(),count=len(samples),excluded=first,
                duplicates=i+1-len(samples),input_bytes=sum(len(s.data) for s in samples),
                output_bytes=sum(len(s.expected) for s in samples),commands=sum(len(s.turns or []) for s in samples))
    return info,samples


def specification():
    return {path:filehash(BASE/path) for path in FILES}


def obtain(panel,name):
    data = json.loads(REGISTRY.read_bytes())
    check(specification()==data["specification"],"changed input generators")
    info,samples = corpus(panel,name)
    check(info==data["tasks"][panel+"/"+name],"replication corpus changed")
    return samples


def register(create):
    rows = {}
    for panel,name in names():
        info,_ = corpus(panel,name)
        key = panel+"/"+name
        rows[key] = info
        print(key,info["count"],info["commands"],"commands",info["duplicates"],"skipped",flush=True)
    tests = sum(x["count"] for x in rows.values())
    commands = sum(x["commands"] for x in rows.values())
    check(len(rows)==32 and tests==102400,"replication breadth")
    record(REGISTRY,encode(dict(specification=specification(),tasks=rows,tests=tests,commands=commands)),create)
    print(tests,"task-input pairs",commands,"commands",filehash(REGISTRY))


def export(panel,name,index,output):
    rows = obtain(panel,name)
    check(0<=index<len(rows),"out of range")
    case = rows[index]
    output.mkdir(mode=0o700)
    save(output/"input",case.data)
    save(output/"expected",case.expected)
    if case.turns is not None:
        save(output/"session.json",encode([[x[:-1].decode(),y[:-1].decode()] for x,y in case.turns]))
    print(panel,name,index,"input",sha(case.data),"expected",sha(case.expected))


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action",required=True)
    sub.add_parser("check")
    sub.add_parser("register")
    p = sub.add_parser("case")
    p.add_argument("panel",choices=tuple(COUNT))
    p.add_argument("task")
    p.add_argument("index",type=int)
    p.add_argument("output",type=Path)
    args = cli.parse_args()
    if args.action=="case":
        export(args.panel,args.task,args.index,args.output)
    else:
        register(args.action=="register")
