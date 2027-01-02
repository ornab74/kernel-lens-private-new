"""Require the offline JavaScript implementations to agree with the independent answers."""
from argparse import ArgumentParser
import json
import subprocess

from shared import check, encode, filehash, record
from extra.data import contracts as more
from study.validate import contracts
from live.fixtures import contracts as sessions
from live.protocol import flatten
from .bundle import HERE, b64, data


def audit(demo=False):
    payload = data(demo)
    cases = {}
    for app in payload["apps"]:
        name = app["target"]
        if name not in cases and app.get("live"):
            cases[name] = []
            for k,rows in sessions(name):
                if k=="workload":
                    continue
                x,y = flatten(rows)
                cases[name].append([k,b64(x),b64(y),[len(reply) for _,reply in rows]])
        elif name not in cases:
            generator = more if app["extra"] else contracts
            cases[name] = [[k,b64(x),b64(y)] for k,x,(status,y) in generator(name) if k!="workload" and status==0]
        check(len(cases[name])+1 == app["cases"],"preview coverage")
    raw = encode(dict(data=payload,cases=cases))
    result = json.loads(subprocess.check_output(["node",HERE/"audit.js"],input=raw,timeout=120))
    result.update(sources={n:filehash(HERE/n) for n in ("audit.py","audit.js","bundle.py","writer.js","simulate.js")})
    print(result["programs"],"ELF identities and both C sources,",result["tests"],"in-browser test inputs")
    return result


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--demo",action="store_true")
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    result = audit(args.demo)
    if not args.demo:
        record(HERE/"checks.json",encode(result),args.create)
