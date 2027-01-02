"""Accept inclusive counted loops in a new or saved batch model response."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys

from local import sample
from proof import example
from repair.ask import admit,paths,finish
from session import screen
from shared import check,encode,save,sha
from .translate import normalize


def run(args):
    visible,held = paths(args.case),paths(args.test)
    admit(visible,held)
    check(len(set(args.cc))==len(args.cc),"repeated compiler")
    dest = args.directory
    dest.mkdir(mode=0o700)
    if args.response:
        record = json.loads(example(args.response))
        check(isinstance(record,dict),"answer must be a JSON object")
        row = record.get("model",record)
    else:
        check(args.socket,"give --socket with --prompt")
        prompt = sys.stdin.read(8193).strip() if args.prompt=="-" else args.prompt
        row = sample(prompt,args.socket)
    check(isinstance(row,dict) and isinstance(row.get("text"),str),"missing answer")
    save(dest/"response.json",encode(row))
    text = row["text"]
    result,raw = screen(text,visible)
    save(dest/"original.json",encode(result))
    label = "MATCH"
    if result["status"]=="FORMAT":
        text,operations = normalize(text)
        result,raw = screen(text,visible)
        save(dest/"converted.json",encode(dict(text=text,changes=operations,result=result,origin=sha(row["text"].encode()))))
        label = "TRANSLATED"
    if result["status"]!="MATCH" or raw is None:
        print(result["status"],"No program released.",file=sys.stderr)
        return 2
    return finish(dest,text,raw,label,visible,held,args.cc)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("directory",type=Path,help="new output directory")
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--prompt",help="ordinary request or - for stdin")
    group.add_argument("--response",type=Path,help="saved JSON model response")
    cli.add_argument("--socket",type=Path)
    cli.add_argument("--case",type=Path,nargs=2,required=True,action="append")
    cli.add_argument("--test",type=Path,nargs=2,default=[],action="append")
    cli.add_argument("--cc",choices=("gcc","tcc"),action="append",default=[])
    try:
        sys.exit(run(cli.parse_args()))
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        cli.error(str(exc))
