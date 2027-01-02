"""Compare a fully verified executable and four C rebuilds against a fresh corpus."""
from argparse import ArgumentParser
from base64 import b64decode,b64encode
from collections import Counter
import json
from pathlib import Path
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory

from shared import check,encode,filehash,read_program,record,save,sha
from live.protocol import observe
from .corpus import HERE,BASE,REGISTRY,obtain,specification

BATCH = ("assistant","autonomous","supplement","repairs")
LIVE = ("live-assistant","live-local")
GROUPS = BATCH+LIVE
SOURCES = ("readable","recovered")
COMPILERS = ("gcc","tcc")
PHASES = ("native",)+tuple(s+"-"+c for s in SOURCES for c in COMPILERS)
RESULTS = HERE/"results"
TIMEOUT = 10
FILES = ("replication/examine.py shared.py reader.py recover.py readable.py check.py direct.py "
         "live/target.py live/engine.py live/protocol.py").split()


def catalog(group):
    if group in LIVE:
        return BASE/("live/"+group[5:]+"-portable.json")
    if group=="repairs":
        return BASE/"repair/rebuild.json"
    return BASE/("portable/"+group+".json")


def apps(group):
    items = json.loads(catalog(group).read_bytes())["applications"]
    for key,row in items.items():
        if group in LIVE:
            parent = "examples" if group=="live-assistant" else "generated"
            folder = BASE/"live"/parent/key
            panel,name,digest = "live",key,row["file"]
        elif group=="repairs":
            folder = BASE/"repair/generated"/key
            panel,name,digest = row["panel"],row["target"],row["image"]
        else:
            panel = "extra" if row["extra"] else "study"
            parent = "examples" if group=="assistant" else "generated"
            folder = (BASE/"extra" if row["extra"] else BASE)/parent/key
            name,digest = row["target"],row["application"]
        check(folder.parent.name in ("examples","generated") and filehash(folder/"app")==digest,"application")
        yield key,folder,panel,name,digest


def programs(folder,work,live):
    from check import build
    from direct import image
    from reader import decode
    from readable import lift
    from recover import recover
    raw = read_program(folder/"app")
    plan = decode(raw)
    if live:
        from live.engine import allowed
        allowed(plan)
    check(image(plan)==raw,"decoded plan does not match application")
    save(work/"native",raw,True)
    recovered = {"readable":lift(raw)[0],"recovered":recover(raw)}
    for title,source in recovered.items():
        check(source==(folder/(title+".c")).read_bytes(),"unexpected recovered C")
        for compiler in COMPILERS:
            build(compiler,source,work/(title+"-"+compiler))


def test(exe,i,case):
    from check import run
    if case.turns is not None:
        row,_ = observe(exe,case.turns,fragment=bool(i%2),timeout=TIMEOUT)
        if row["ok"]:
            return "ok",{}
        kind = "timeout" if row["reason"] in ("response timeout","not accepting command input","did not exit at EOF") else "failed"
        return kind,row
    try:
        code,data = run(exe,case.data,TIMEOUT)
    except TimeoutExpired:
        return "timeout",{}
    except ValueError as e:
        return "failed",dict(error=str(e))
    if code==0 and data==case.expected:
        return "ok",{}
    return "failed",dict(status=code,observed=sha(data),size=len(data))


def evaluate(path,cases):
    # One 2-bit outcome per fresh process. The unused value 3 detects an invalid record.
    bits = bytearray((len(cases)+3)//4)
    first = None
    counts = Counter()
    for i,case in enumerate(cases):
        state,details = test(path,i,case)
        counts[state]+=1
        bits[i//4] |= ("ok","failed","timeout").index(state)<<(2*(i%4))
        if state!="ok" and first is None:
            first = dict(index=i,state=state,stdin=sha(case.data),expected=sha(case.expected),details=details)
    return dict(ok=counts["ok"],failed=counts["failed"],timeout=counts["timeout"],
                first=first,observations=b64encode(bits).decode("ascii"))


def check_record(data,n):
    check(tuple(sorted(data))==tuple(sorted(PHASES)),"unexpected build set")
    for phase,result in data.items():
        bits = b64decode(result["observations"],validate=True)
        check(len(bits)*4==n,"incomplete case vector")
        outcomes = [byte>>nbit & 3 for byte in bits for nbit in (0,2,4,6)]
        bins = Counter(outcomes)
        labels = ("ok","failed","timeout")
        check(not bins[3] and all(result[k]==bins[i] for i,k in enumerate(labels)),"outcome counts")
        index = next((j for j,v in enumerate(outcomes) if v),None)
        if index is None:
            check(result["first"] is None,"unexpected failure")
        else:
            check(result["first"]["index"]==index and result["first"]["state"]==labels[outcomes[index]],
                  "unreported failure")


def evaluate_group(group,action,output):
    registry = json.loads(REGISTRY.read_bytes())
    check(specification()==registry["specification"],"different generator")
    directory = output/group
    create = action=="create"
    counts,records,totals = Counter(),{},Counter()
    binding = dict(group=group,registry=filehash(REGISTRY),catalog=filehash(catalog(group)),timeout=TIMEOUT,
                   sources={p:filehash(BASE/p) for p in FILES})
    for key,folder,panel,name,digest in apps(group):
        task = panel+"/"+name
        spec = registry["tasks"][task]
        n = spec["count"]
        meta = dict(group=group,name=key,task=task,image=digest,expected=spec["stream"],assigned=n,
                    sources={s:filehash(folder/(s+".c")) for s in SOURCES},protocol=sha(encode(binding)))
        path = directory/(key+".json")
        if action=="replay" or (create and not path.exists()):
            samples = obtain(panel,name)
            with TemporaryDirectory() as tmp:
                work = Path(tmp)
                programs(folder,work,panel=="live")
                phases = {p:evaluate(work/p,samples) for p in PHASES}
            record(path,encode(dict(meta=meta,results=phases)),create)
        stored = json.loads(path.read_bytes())
        check(stored["meta"]==meta,"unexpected file binding")
        results = stored["results"]
        check_record(results,n)
        for phase,current in results.items():
            counts[phase]+=current["ok"]
            totals["timeouts"]+=current["timeout"]
        native = results["native"]["ok"]
        complete = all(r["ok"]==n for r in results.values())
        records[key] = dict(record=filehash(path),task=task,passed=complete)
        totals["programs"]+=1
        totals["complete"]+=complete
        totals["assigned"]+=n
        totals["commands"]+=spec["commands"]
        if action!="audit":
            print(group,key,native,"/",n,"full agreement" if complete else "see record",flush=True)
    check(not directory.exists() or {p.stem for p in directory.glob("*.json")}==records.keys(),"unexpected entries")
    summary = dict(binding=binding,applications=records,counts=counts,totals=totals)
    record(output/(group+".json"),encode(summary),create)
    print(group,len(records),"applications",totals["complete"],"all five implementations exact,",
          sum(counts.values()),"of",totals["assigned"]*len(PHASES),"executions",flush=True)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("create","replay","audit"))
    cli.add_argument("group",choices=GROUPS+("all",))
    cli.add_argument("--output",type=Path,default=RESULTS)
    args = cli.parse_args()
    if args.group=="all":
        check(args.action=="audit","run each ABI in a fresh process")
    elif args.group in LIVE:
        from live.target import select
        select()
    for group in (GROUPS if args.group=="all" else [args.group]):
        evaluate_group(group,args.action,args.output.resolve())
