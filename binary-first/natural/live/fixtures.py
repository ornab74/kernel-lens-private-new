"""Independent edge cases, deterministic random transcripts, and long in-memory replays."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from random import Random

from shared import check,encode,record
from .examples import EXAMPLES,visible
from .protocol import flatten,receipt,transcript
from .references import ORACLES
from .requests import REQUESTS
from .target import HERE

INDEX = HERE/"cases.json"
COUNT = {"bins":12000,"draft":5000,"tickets":2000,"meter":50000,"canvas":5000,
         "median":10000,"calendar":2000,"lexicon":2000}
EDGES = {
    "bins":[["IN X 1000000000000","IN x 5","MOVE X x 1000000000000","OUT x 1000000000005","SHOW X"],
            ["OUT 01 1","IN 01 3","MOVE 01 1 3","MOVE 1 01 1","MOVE 01 1 2","SHOW 01","SHOW 1"]],
    "draft":[["APPEND "+("x"*300),"CUT 0","UNDO","UNDO","REDO","CUT 302","UNDO","REDO"],
             ["REDO","APPEND  a  b ","APPEND ","UNDO","SHOW","UNDO","UNDO","REDO","APPEND new","REDO"]],
    "tickets":[["OPEN 9999999999 0","OPEN 3 0","CANCEL 4","NEXT","CANCEL 9999999999","PEEK","NEXT","NEXT"],
               ["OPEN 18 7","OPEN 51 8","OPEN 7 8","CANCEL 51","OPEN 1 9","NEXT","NEXT","NEXT","CANCEL 18"]],
    "meter":[["10 a","10 b","11 a","12 a","15 a","19 a","20 a","20 a","21 a","22 a"],
             [str(t)+" zero" for t in [0,0,0,1,1,1,9,10,10,10,11,15,19,20,10000000100]]],
    "canvas":[["SHOW","FILL 0 0 8 8","FLIP 7 7","FLIP 0 0","SHOW","CLEAR","SHOW"],
              ["FILL 5 0 3 6","FILL 4 4 3 3","FLIP 6 4","FLIP 4 4","SHOW","FILL 0 7 8 1","SHOW"]],
    "median":[["ADD -100","ADD 100","ADD 100","DEL -100","DEL 100","GET","DEL 100","DEL -100","RESET"],
              ["ADD 7","ADD 6","ADD 4","ADD 4","ADD 7","ADD 7","DEL 7","DEL 7","DEL 7","GET","RESET","ADD -1"]],
    "calendar":[["BOOK 9 0 1000000","BOOK 10 0 1","FREE 999999 1000000","COUNT","CANCEL 9","BOOK 11 0 1"],
                ["BOOK 51 7 11","BOOK 4 14 15","FREE 11 14","BOOK 6 1 20","CANCEL 6","CANCEL 4","CANCEL 4","COUNT"]],
    "lexicon":[["DROP z","ADD to","ADD tool","ADD tooth","DROP to","FIND to","ADD to","FIND to","FIND top"],
               ["ADD z","ADD "+"a"*30,"ADD "+"a"*29,"FIND a","FIND "+"a"*30,"DROP "+"a"*30,"FIND "+"a"*30]],
}


def random_commands(name,seed,n):
    rng = Random(int.from_bytes(sha256(f"interactive-v1 {name} {seed}".encode()).digest()[:12],"little"))
    pick,integer = rng.choice,rng.randint
    result = []
    second = 0
    ids = []
    # A private length-only reference prevents invalid edits beyond the document size.
    lengths = [0]
    head = 0
    lex = list(dict.fromkeys("".join(rng.choices("abcdfghjklmn",k=integer(1,10))) for _ in range(480)))
    keys = ["item"+str(i) for i in range(32 if n>100 else 5)]
    for i in range(n):
        if name=="bins":
            a,b = rng.sample(keys,2)
            op = pick(["IN","IN","OUT","SHOW","MOVE","MOVE"])
            q = integer(1,200)
            cmd = "SHOW "+a if op=="SHOW" else f"MOVE {a} {b} {q}" if op=="MOVE" else f"{op} {a} {q}"
        elif name=="draft":
            cmd = pick(["UNDO","REDO","APPEND","APPEND","APPEND","CUT","SHOW"])
            if cmd=="UNDO":
                head = max(0,head-1)
            elif cmd=="REDO":
                head = min(len(lengths)-1,head+1)
            elif cmd!="SHOW":
                if cmd=="CUT" or lengths[head]>=280:
                    k = integer(0,15)
                    cmd = "CUT "+str(k)
                    size = max(0,lengths[head]-k)
                else:
                    s = "".join(rng.choices('abc  ()/;  %."XYZ ',k=integer(1,12)))
                    cmd = "APPEND "+s
                    size = lengths[head]+len(s)
                del lengths[head+1:]
                lengths.append(size)
                head+=1
        elif name=="tickets":
            cmd = pick(["OPEN"]*5+["CANCEL"]*2+["PEEK","NEXT","NEXT"])
            if cmd=="OPEN":
                ident = (n-i)*101+9
                ids.append(ident)
                cmd = f"OPEN {ident} {integer(0,9)}"
            elif cmd=="CANCEL":
                cmd = "CANCEL "+str(pick(ids+[70001]))
        elif name=="meter":
            second+=pick([0,0,0,0,0,0,0,1,1,2,10] if i%300==0 else [0,0,0,0,0,0,1])
            cmd = str(second)+" "+pick(["mia","Li","Li","mia","MIA","Lee"])
        elif name=="canvas":
            op = pick(["FILL","FILL","FLIP","FLIP","SHOW","CLEAR"])
            x,y = integer(0,7),integer(0,7)
            cmd = op if op in ("SHOW","CLEAR") else f"{op} {x} {y}"
            if op=="FILL":
                cmd += f" {integer(1,8-x)} {integer(1,8-y)}"
        elif name=="median":
            op = pick(["ADD"]*10+["DEL"]*6+["GET"]*3+["RESET"])
            cmd = op if op in ("GET","RESET") else f"{op} {integer(-100,100)}"
        elif name=="calendar":
            cmd = pick(["BOOK"]*4+["FREE","CANCEL","CANCEL","COUNT"])
            start = integer(0,999800 if n>100 else 120)
            end = start+integer(1,200 if n>100 else 24)
            if cmd=="CANCEL":
                cmd = "CANCEL "+str(pick(ids+[77777777]))
            if cmd=="BOOK":
                ident = (i+1)*9
                ids.append(ident)
                cmd = f"BOOK {ident} {start} {end}"
            elif cmd=="FREE":
                cmd = f"FREE {start} {end}"
        else:
            check(name=="lexicon","unknown fixture")
            word = pick(lex) if n>100 else pick(lex[:18])
            op = pick(["ADD","ADD","FIND","DROP","FIND"])
            arg = word if op!="FIND" else word[:integer(1,len(word))]
            cmd = op+" "+arg
        result.append(cmd)
    return result


def oracle(name,commands):
    return transcript(list(zip(commands,ORACLES[name](commands),strict=True)))


def cases(name):
    for i,rows in enumerate(visible(name)):
        check(rows==oracle(name,[q[0] for q in EXAMPLES[name][i]]),"visible expectation "+name)
        yield "visible-"+str(i),rows
    yield "empty",[]
    for i,commands in enumerate(EDGES[name]):
        yield "edge-"+str(i),oracle(name,commands)
    for i in range(16):
        yield "random-"+str(i),oracle(name,random_commands(name,i,16+i))
    yield "workload",oracle(name,random_commands(name,1901,COUNT[name]))


def contracts(name):
    table = json.loads(INDEX.read_bytes())[name]
    keys = []
    for label,rows in cases(name):
        check(receipt(rows)==table[label],"case mismatch "+name+" "+label)
        keys.append(label)
        yield label,rows
    check(set(keys)==table.keys() and len(keys)==len(table)==22,"case count")


def snapshot(create):
    check(set(EDGES)==set(COUNT)==set(REQUESTS)==set(EXAMPLES)==set(ORACLES),"task coverage")
    registry = {name:{k:receipt(v) for k,v in cases(name)} for name in REQUESTS}
    for name,table in registry.items():
        check(len({r["input"] for r in table.values()})==len(table)==22,"duplicate session for "+name)
    record(INDEX,encode(registry),create)
    print(len(registry),"programs",sum(map(len,registry.values())),"sessions",
          sum(r["commands"] for g in registry.values() for r in g.values()),"commands")


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create",action="store_true")
    snapshot(cli.parse_args().create)
