"""Create a checked Linux program. Try small edits before paying for another model response."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check import build, run
from local import LIMIT
from portable.export import pack_plan
from proof import example
from program import display
from readable import lift
from reader import decode, describe
from recover import recover
from session import generate, screen
from shared import check, encode, read_program, save, sha
from .search import MAX_BYTES, MAX_EXAMPLES, search


def paths(files):
    return [(example(x),(0,example(y))) for x,y in files]


def admit(visible,tests):
    check(1<=len(visible)<=MAX_EXAMPLES, "give 1 to 8 visible examples")
    check(all(max(len(x),len(y))<=MAX_BYTES for x,(_,y) in visible),"visible pairs must each fit in 1 KiB")
    check(len(set(x for x,_ in visible+tests))==len(visible)+len(tests),
          "examples and held-back tests require distinct inputs")


def choose(output,texts,cases):
    text = texts[-1]
    result,raw = screen(text,cases)
    status = result["status"]
    save(output/f"visible-{len(texts)}.json",encode(result))
    print(f"Answer {len(texts)} {status}",file=sys.stderr,flush=True)
    if status=="MATCH":
        return text,raw,status
    if status not in ("MISMATCH","FORMAT"):
        return None,None,status
    proposal,info = search(texts,cases)
    save(output/f"search-{len(texts)}.json",encode(info))
    print("Search",info["decision"],"after",info["interpreted"],"programs",file=sys.stderr,flush=True)
    if proposal is None:
        return None,None,info["decision"]
    confirm,raw = screen(proposal,cases)
    check(confirm["status"]=="MATCH" and raw is not None, "repair failed recheck")
    return proposal,raw,"REPAIRED"


def validate_native(path,cases):
    details = []
    for x,(expected_status,y) in cases:
        status,out = run(path,x,timeout=10)
        details.append(dict(stdin=sha(x),expected=sha(y),actual=sha(out),status=status,
                            passed=(status,out)==(expected_status,y)))
    return details


def finish(folder,text,raw,status,visible,tests,compilers=()):
    """No C until native acceptance. Never return a runnable file after a failed check."""
    with TemporaryDirectory() as temp:
        root = Path(temp)
        save(root/"app",raw,True)
        results = validate_native(root/"app",visible+tests)
        save(folder/"native.json",encode(dict(visible=results[:len(visible)],tests=results[len(visible):])))
        if not all(r["passed"] for r in results):
            print("Independent check failed. See native.json. No file released.",file=sys.stderr)
            return 2
        stored = read_program(root/"app")
        check(raw==stored,"temporary image changed")
        plan = decode(stored)
        readable,structure = lift(stored)
        files = {"readable.c":readable,"recovered.c":recover(stored),"operations.txt":display(plan).encode(),
                 "plan.act":pack_plan(plan),"answer.txt":text.encode()}
        builds = {}
        for source in ("readable.c","recovered.c"):
            save(root/source,files[source])
            for cc in compilers:
                target = root/(source+"-"+cc)
                build(cc,files[source],target)
                rows = validate_native(target,visible+tests)
                key = source+"-"+cc
                save(folder/(key+".json"),encode(rows))
                check(all(r["passed"] for r in rows),"C comparison failed, see "+key+".json")
                builds[key] = len(rows)
        manifest = dict(selection=status,verified_visible=len(visible),held_back=len(tests),rebuilt=builds,
                        hashes={k:sha(v) for k,v in files.items()},image=describe(stored),structure=structure)
    for name,contents in files.items():
        save(folder/name,contents)
    save(folder/"manifest.json",encode(manifest))
    save(folder/"app",raw,True)
    print(f"{status} • {len(visible)} visible • {len(tests)} held back • {len(raw)} bytes")
    print(sha(raw),folder/"app")
    if not tests:
        print("Only selection examples were supplied. Check independent inputs before use.",file=sys.stderr)
    return 0


def create(args):
    cases,tests = paths(args.case),paths(args.test)
    admit(cases,tests)
    output = args.directory
    output.mkdir(mode=0o700)
    reports,texts = [],[]
    if args.cmd=="ask":
        request = sys.stdin.read(8193).strip() if args.request=="-" else args.request
        attempts = args.attempts
    else:
        attempts = len(args.response)
        check(1<=attempts<=4,"replay takes one to four saved responses")
    for i in range(attempts):
        if args.cmd=="ask":
            reports,_ = generate(request,args.socket,cases,i+1,LIMIT,resume=reports)
            result = reports[-1]
        else:
            result = json.loads(example(args.response[i]))
            check(isinstance(result,dict),"response must be an object")
        row = result.get("model",result)
        check(isinstance(row,dict) and isinstance(row.get("text"),str),"missing answer")
        save(output/f"attempt-{i+1}.json",encode(result))
        texts.append(row["text"])
        candidate,raw,status = choose(output,texts,cases)
        if candidate is not None:
            return finish(output,candidate,raw,status,cases,tests,args.cc)
        if status!="EXHAUSTED":
            break
    print("No program released. See",output,file=sys.stderr)
    return 2


def main():
    cli = ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="cmd",required=True)
    ask = commands.add_parser("ask", help="request a model proposal on a local Unix socket")
    ask.add_argument("request",help="free-form prompt or - to read stdin")
    ask.add_argument("--socket",type=Path,required=True)
    ask.add_argument("--attempts",type=int,choices=(1,2,3,4),default=1)
    replay = commands.add_parser("replay",help="check and repair an existing response file")
    for p in (ask,replay):
        p.add_argument("directory",type=Path,help="new output directory")
        p.add_argument("--case",type=Path,action="append",nargs=2,required=True,metavar=("INPUT","EXPECTED"),
                       help="visible small example for selection and feedback")
        p.add_argument("--test",type=Path,action="append",nargs=2,default=[],metavar=("INPUT","EXPECTED"),
                       help="independent check, withheld until selection has stopped")
        p.add_argument("--cc",choices=("gcc","tcc"),action="append",default=[],
                       help="also compile and check both recovered C forms after native checks")
    replay.add_argument("response",type=Path,nargs="+",help="JSON files in chronological order")
    args = cli.parse_args()
    try:
        check(len(set(args.cc))==len(args.cc),"repeated compiler")
        return create(args)
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    sys.exit(main())
