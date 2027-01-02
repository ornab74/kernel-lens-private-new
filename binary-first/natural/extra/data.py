"""Frozen additional cases. Examples used for feedback are always the first two per task."""
from argparse import ArgumentParser
import csv
from io import StringIO
import json
from random import Random

from shared import ROOT, check, encode, record, sha
from study.fixtures import real
from .answers import ORACLES, timecode
from .baseline import HERE
from .requests import REQUESTS

SEED = 671893
INDEX = HERE/"cases.json"


def ppm(width, height, pixels):
    return f"P6\n{width} {height}\n255\n".encode()+bytes(pixels)


def pair(first, second):
    return f"{len(first)} {len(second)}\n".encode()+b"".join(line+b"\n" for line in first+second)


def cues(offset, rows):
    raw = b"%d\n" % offset
    return raw+b"".join(b"%d\n" % (100+j)+timecode(start)+b" --> "+timecode(end)+b"\n"+text+b"\n\n"
                        for j,(start,end,text) in enumerate(rows))


def small():
    return {
        "grayturn": [ppm(2,1,[255,0,0,0,0,255]), ppm(1,2,[32,9,10,0,255,0]),
                     ppm(1,1,[0,0,0]), ppm(1,1,[255,255,255]), ppm(2,3,range(18)), ppm(4,2,range(24,0,-1))],
        "routesum": [b"200\t2\t/b?i=1\n404\t7\t/a\n403\t5\t/b?i=2\n", b"",
                     b"399\t0\t/k\n400\t0\t/k\n", b"599\t5\t/a??b\n200\t6\t/a\n",
                     b"100\t12345678901\t/xy", b"".join(b"200\t0\t/r%d\n" % n for n in range(16))],
        "footprint": [b"z\t3\t0\tfs/b\na\t67\t1\tarch/a\nz\t9\t1\tfs/b\n", b"n\t0\t-\troot\n",
                      b"", b"a\t123\t.\t/here\nb\t999\t.\t\n", b"a\t0\t0\tbin/a\nb\t0\t0\tbin/b",
                      b"z\t1099511627776\t2\ta/x/y\nz\t5\t2\ta/b/y\nz\t78\t2\tb/x/y\n"],
        "bootgap": [b"[   1.000001] a\njunk\n[ 1.001002] b\n[0.123456] c\n",
                    b"[ 1.000000] only\n", b"", b"[1.000000]\n[1.000000]\n[1.000000]",
                    b"[2.000000]\n[1.000000]\n[0.000000]\n",
                    b"[-1.000000]\n[1.000000]\n[1.1234567]\n[2.000000]\n[3.000000]\n",
                    b"[1234567890.123456]\n[999999998.999999]\n[999999999.000001]"],
        "csvjson": [b'a,"b,c","d""e",\n', b'\n"q\\x",1\r\n', b"", b'""\n', b' , ,  zz  ,\r\n',
                    b',,,', b'"""",",",a\\b,"""one"""\r\n'],
        "transact": [b"SET x 1\nBEGIN\nSET x 2\nGET x\nROLLBACK\nGET x\nCOUNT\n",
                     b"BEGIN\nSET y 0\nBEGIN\nDEL y\nCOMMIT\nCOUNT\nROLLBACK\nGET y\n",
                     b"", b"DEL q\nCOUNT\nGET q\n", b"SET x -7\nSET x 8\nGET x\nDEL x\nDEL x\nCOUNT",
                     b"BEGIN\n"*32+b"SET a 2\n"+b"COMMIT\n"*31+b"GET a\nROLLBACK\nGET a\n",
                     b"SET x -9223372036854775808\nGET x\nBEGIN\nDEL x\nSET x 2\nROLLBACK\nGET x\n"],
        "linediff": [pair([b"A",b"B"],[b"B",b"A"]), pair([b"hi",b"",b" x "],[b"hi",b" x ",b"!"]),
                     pair([],[]), pair([],[b""]), pair([b"",b"a"],[]), pair([b"a",b"a"],[b"a"]),
                     pair([b"a ",b" b",b"c"],[b"a",b"b",b" c"])],
        "subtitles": [cues(-1500,[(100,900,b"cut"),(900,2100,b"line A\n   line B")]),
                      cues(250,[(59950,60502,b"snow")]), cues(-1,[]), cues(0,[(0,1,b"0")]),
                      cues(-2000,[(0,2000,b"gone"),(2000,2001,b"last")]),
                      cues(199,[(3599999,3610808,b"first\nsecond")]),
                      cues(-7,[(359999867,359999999,b"99 hours")])],
    }


FIXED = small()


def visible(name):
    return [(x,(0,ORACLES[name](x))) for x in FIXED[name][:2]]


def csvrows(rows, endings="\r\n"):
    output = StringIO(newline="")
    csv.writer(output,lineterminator=endings).writerows(rows)
    return output.getvalue().encode("ascii")


def sampled(name, rng, large=False):
    r, pick = rng.randrange, rng.choice
    n = r(2,28)
    if name == "grayturn":
        w,h = r(1,15),r(1,15)
        return ppm(w,h,rng.randbytes(w*h*3))
    if name == "routesum":
        return b"".join(b"%d\t%d\t/path%d?q=%d\n" % (r(100,600),r(0,60),r(23),r(50)) for j in range(3*n))
    if name == "footprint":
        return b"".join(b"sy%d\t%d\t3\t%s\n" % (r(9),r(500),pick([b"file", b"/f", b"", b"a/d/f",b"b/g",
                                                                   b"b/f", b"x/x",b"Z/t",b"b/q"])) for j in range(n))
    if name == "bootgap":
        patterns = (b"[%d.%06d] ok",b"[    %d.%06d]",b"[%d.%05d]...", b"[%d.%06dx]", b" [%d.%06d]",
                    b"[+%d.%06d]",b"[ %d.%06d]more",b"[%d.%06d ] ",b"[ %d.%06d]")
        return b"".join(pick(patterns) % (r(0,30),r(0,99999))+b"\n" for _ in range(n*2))
    if name == "csvjson":
        symbols = ',,""\\//a!!3 XYZ  '
        return csvrows([["".join(rng.choices(symbols,k=r(16))) for i in range(r(1,9))] for j in range(n)],
                       pick(["\n","\r\n"]))
    if name == "transact":
        depth = 0
        rows = []
        for j in range(125000 if large else n*5):
            k = f"item{r(1000 if large else 8)}"
            op = pick(["SET","SET","GET","GET","COUNT","DEL","BEGIN","END"])
            if op == "BEGIN" and depth < (12 if large else 5):
                rows.append("BEGIN")
                depth += 1
            elif op == "END" and depth:
                rows.append(pick(["COMMIT","ROLLBACK"]))
                depth -= 1
            elif op == "SET":
                rows.append(f"SET {k} {r(-1_000_000,1_000_000)}")
            elif op in ("DEL","GET"):
                rows.append(op+" "+k)
            else:
                rows.append("COUNT")
        return ("\n".join(rows)+"\n"+"ROLLBACK\n"*depth+"COUNT\n").encode()
    if name == "linediff":
        words = [b"alpha",b"",b"beta",b"  ",b"\tA",b"alpha ",b"2"]
        return pair(rng.choices(words,k=n),rng.choices(words,k=r(1,29)))
    if name == "subtitles":
        times = [(100003 + i*2000 if large else r(0,10000000)) for i in range(12000 if large else n)]
        return cues(r(-300000,300000),[(x,x+r(1,3800),pick([b"Two lines\nwith words",b"---",b"  Hi",b"42",
                                                           "Bücher und Café".encode(),b"note ---> A"])) for x in times])
    raise ValueError(name)


def workload(name):
    if name == "grayturn":
        return real("inputs/png.gz")
    if name == "routesum":
        return real("inputs/requests.tsv.gz")
    if name == "footprint":
        return real("inputs/symbols.tsv.gz")
    if name == "bootgap":
        return real("wide/inputs/find.gz")
    if name == "csvjson":
        # Use actual symbol records, with their path and name combined to exercise quoting.
        data = real("inputs/symbols.tsv.gz").decode("ascii").splitlines()
        return csvrows([(f"{path},{symbol}", size, line) for symbol,size,line,path in
                        (row.split("\t") for row in data)])
    if name == "linediff":
        base = ROOT/"examples/ledger"
        return pair(*[(base/p).read_bytes().splitlines() for p in ("recovered.c","readable.c")])
    return sampled(name, Random(SEED*7+list(REQUESTS).index(name)), True)


def cases(name):
    seen = set()
    for i, raw in enumerate(FIXED[name]):
        tag = f"visible-{i}" if i < 2 else f"edge-{i-2}"
        check(raw not in seen, "repeated edge case")
        seen.add(raw)
        yield tag, raw, (0,ORACLES[name](raw))
    rng = Random(SEED+list(REQUESTS).index(name))
    for j in range(24):
        raw = sampled(name, rng)
        while raw in seen:
            raw = sampled(name, rng)
        seen.add(raw)
        yield "generated-"+str(j), raw, (0,ORACLES[name](raw))
    raw = workload(name)
    check(raw not in seen, "repeated workload")
    yield "workload", raw, (0,ORACLES[name](raw))


def receipt(data, answer):
    return dict(input=sha(data), size=len(data), expected=sha(answer[1]), length=len(answer[1]), status=answer[0])


def contracts(name):
    registered = json.loads(INDEX.read_bytes())[name]
    seen = set()
    for key,x,y in cases(name):
        check(receipt(x,y) == registered[key], "different extra case")
        seen.add(key)
        yield key,x,y
    check(seen == set(registered), "case coverage")


def register(create=False):
    check(list(ORACLES) == list(REQUESTS) == list(FIXED), "different applications")
    registry = {name:{k:receipt(x,y) for k,x,y in cases(name)} for name in REQUESTS}
    record(INDEX, encode(registry), create)
    for k, v in registry.items():
        print(k,len(v),v["workload"]["size"],v["workload"]["length"])
    print(sum(len(v) for v in registry.values()),"contracts")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    register(**vars(cli.parse_args()))
