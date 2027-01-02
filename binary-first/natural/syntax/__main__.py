"""Propose one Linux program. No tests influence the choice. Validate before releasing an executable."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

from local import sample
from proof import example
from repair.ask import finish,paths
from roundtrip import reconstruct
from shared import check,encode,save
from .accept import inspect


def create(args):
    dest = args.directory
    check(not args.cc or args.test,"provide a test when requesting compiler checks")
    check(len(set(args.cc))==len(args.cc),"repeated compiler")
    dest.mkdir(mode=0o700)
    if args.response:
        data = json.loads(example(args.response))
        check(isinstance(data,dict),"need a response object")
        model = data.get("model",data)
    else:
        check(args.socket,"provide the local model socket")
        request = sys.stdin.read(8193).strip() if args.prompt=="-" else args.prompt
        model = sample(request,args.socket)
    check(isinstance(model,dict) and isinstance(model.get("text"),str),"no answer")
    save(dest/"response.json",encode(model))
    begin = perf_counter_ns()
    row,raw = inspect(model["text"])
    save(dest/"decision.json",encode(dict(row,elapsed_ns=perf_counter_ns()-begin)))
    if raw is None:
        print(row["decision"],"No accepted program.",file=sys.stderr)
        return 2
    if not args.test:
        _,_,files,_ = reconstruct(raw,False)
        save(dest/"candidate.elf",raw)
        for key,value in files.items():
            save(dest/key,value)
        print(row["decision"],"Unverified proposal. Saved without execute permission. Supply --test to check behavior.")
        return 0
    tests = paths(args.test)
    check(len(set(x for x,_ in tests))==len(tests),"repeated input")
    return finish(dest,row.get("text",model["text"]),raw,row["decision"],[],tests,args.cc)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("directory",type=Path,help="fresh folder")
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--prompt",help="natural-language request or - to read stdin")
    group.add_argument("--response",type=Path,help="replay one JSON response")
    cli.add_argument("--socket",type=Path)
    cli.add_argument("--test",nargs=2,type=Path,action="append",default=[],metavar=("INPUT","EXPECTED"))
    cli.add_argument("--cc",choices=("gcc","tcc"),action="append",default=[])
    try:
        sys.exit(create(cli.parse_args()))
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        cli.error(str(error))
