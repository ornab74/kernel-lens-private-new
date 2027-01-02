"""Generate and recover interactive Linux applications in a private process."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .target import select as select_target

select_target()

from check import build
from program import display
from readable import lift
from reader import decode,describe
from recover import recover
from shared import check,encode,read_program,save,sha
from .engine import allowed,bounded,code,generate,select
from .protocol import flatten,observe,transcript


def read(path):
    with path.open("rb") as f:
        data = f.read(2**20+1)
    check(len(data)<=2**20,"JSON file over 1 MiB")
    return json.loads(data)


def verify(path,tests,dest):
    results = []
    for test in tests:
        for fragment in (False,True):
            obs,_ = observe(path,test,fragment=fragment)
            results.append(dict(fragmented=fragment,**obs))
            if not obs["ok"]:
                save(dest,encode(results))
                raise ValueError("session failed, see "+str(dest))
    save(dest,encode(results))


def deliver(output,selection,examples,tests,compilers):
    answer = selection["answer"]
    raw = code(answer)
    alltests = examples+tests
    with TemporaryDirectory() as temp:
        work = Path(temp)
        save(work/"app",raw,True)
        verify(work/"app",alltests,output/"native.json")
        stored = read_program(work/"app")
        check(stored==raw,"file changed")
        plain = recover(stored)
        readable,graph = lift(stored)
        files = {"answer.txt":answer.encode(),"recovered.c":plain,"readable.c":readable,
                 "operations.txt":display(allowed(decode(stored))).encode()}
        for name in ("recovered.c","readable.c"):
            for cc in compilers:
                key = name+"-"+cc
                build(cc,files[name],work/key)
                verify(work/key,alltests,output/(key+".json"))
    meta = dict(selection=selection["kind"],visible=len(examples),withheld=len(tests),compilers=compilers,
                image=describe(raw),graph=graph,files={k:sha(v) for k,v in files.items()})
    for name,buf in files.items():
        save(output/name,buf)
    save(output/"manifest.json",encode(meta))
    save(output/"app",raw,True)
    print(f"{len(raw)} bytes • {len(alltests)} sessions • {selection['kind']}")
    print(sha(raw),output/"app")
    if not tests:
        print("No independent test supplied. Check behavior before use.",file=sys.stderr)


def run(args):
    if args.command in ("read","recover"):
        raw = read_program(args.image)
        plan = allowed(decode(raw))
        if args.command=="read":
            print(json.dumps(describe(raw),indent=2))
            print(display(plan))
        else:
            save(args.output,lift(raw)[0] if args.structured else recover(raw))
        return 0
    examples,tests = [[transcript(read(f)) for f in group] for group in (args.case,args.test)]
    bounded(examples)
    check(len(set(flatten(t)[0] for t in examples+tests))==len(examples)+len(tests),
          "give distinct sessions")
    check(len(set(args.cc))==len(args.cc),"repeated compiler")
    dest = args.directory
    dest.mkdir(mode=0o700)
    if args.command=="replay":
        response = read(args.response)
        check(isinstance(response,dict),"invalid response JSON")
        text = response.get("selection",{}).get("answer") if isinstance(response.get("selection",{}),dict) else None
        item = response.get("model",response)
        if text is None:
            check(isinstance(item,dict),"invalid response")
            text = item.get("text")
        check(isinstance(text,str),"missing answer text")
        selection,_ = select(text,examples)
        if selection.get("kind")=="model":
            selection["kind"] = "saved answer"
    else:
        prompt = sys.stdin.read(8193).strip() if args.request=="-" else args.request
        def keep(i,row):
            save(dest/f"attempt-{i}.json",encode(row))
            print("Answer",i,row["selection"]["decision"],file=sys.stderr,flush=True)
        reports = generate(prompt,args.socket,examples,args.attempts,keep=keep)
        selection = reports[-1]["selection"]
    save(dest/"selection.json",encode(selection))
    if "answer" not in selection:
        print(selection["decision"],"No program accepted.",file=sys.stderr)
        return 2
    deliver(dest,selection,examples,tests,args.cc)
    return 0


def main():
    cli = ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command",required=True)
    ask = sub.add_parser("ask",help="send an ordinary request to a local model")
    ask.add_argument("request",help="prompt or - for stdin")
    ask.add_argument("--socket",type=Path,required=True)
    ask.add_argument("--attempts",type=int,default=2,choices=(1,2))
    replay = sub.add_parser("replay",help="make an ELF from a saved response without inference")
    replay.add_argument("response",type=Path)
    for cmd in (ask,replay):
        cmd.add_argument("directory",type=Path,help="new output folder")
        cmd.add_argument("--case",type=Path,action="append",default=[],help="visible session JSON")
        cmd.add_argument("--test",type=Path,action="append",default=[],help="session reserved for final verification")
        cmd.add_argument("--cc",action="append",choices=("gcc","tcc"),default=[],help="rebuild both C forms after verification")
    r = sub.add_parser("read",help="decode a generated ELF without running it")
    c = sub.add_parser("recover",help="recover standalone C from the interactive ELF and ABI")
    for cmd in (r,c):
        cmd.add_argument("image",type=Path)
    c.add_argument("output",type=Path)
    c.add_argument("--structured",action="store_true")
    args = cli.parse_args()
    try:
        return run(args)
    except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
        cli.error(str(exc))


if __name__=="__main__":
    sys.exit(main())
