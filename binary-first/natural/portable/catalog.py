"""Export and check the portable inputs for each successful program without deriving them from an ELF."""
from argparse import ArgumentParser
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from check import run
from direct import image
from program import parse
from blocks import proposal
from reader import decode
from shared import ROOT, check, encode, filehash, read_program, record, save, sha
from study.tasks import TASKS
from study.collect import ARCHIVE
from study.fixtures import visible
from study.evaluate import OUTPUT, PROGRAMS
from extra.requests import REQUESTS
from extra.data import visible as extra_visible
from extra.collect import OBS
from extra.verify import folder
from .export import HERE, WRITER, build, pack_plan, read_answer

GROUPS = ("assistant","autonomous","supplement")


@dataclass
class Example:
    name: str
    target: str
    folder: Path
    plan: object
    extra: bool

    def examples(self):
        return extra_visible(self.target) if self.extra else visible(self.target)


def examples(group):
    if group == "assistant":
        for name in TASKS:
            yield Example(name,name,ROOT/"examples"/name,
                          parse((ROOT/"study/assisted"/(name+".ops")).read_text()),False)
        for name in REQUESTS:
            yield Example(name,name,folder("assistant")/name,
                          proposal((ROOT/"extra/assisted"/(name+".txt")).read_text()),True)
    elif group == "autonomous":
        for name, response in json.loads((OUTPUT/"native.json").read_bytes())["answers"].items():
            last = response["attempts"][-1]
            if not last["solved"] or response["group"] == "negative":
                continue
            path = ARCHIVE/f"{name}-{last['step']}.json"
            yield Example(name,response["target"],PROGRAMS/name,read_answer(path,"reply"),False)
    elif group == "supplement":
        for name, attempts in json.loads((ROOT/"extra/autonomous-native.json").read_bytes())["answers"].items():
            if attempts[-1]["solved"]:
                path = OBS/f"{name}-{len(attempts)}.json"
                yield Example(name,name,folder("autonomous")/name,read_answer(path,"reply"),True)
    else:
        raise ValueError(group)


def inventory(group, create=False, static=True):
    digest = json.loads((HERE/"build.json").read_bytes())["writer"]
    check(filehash(WRITER)==digest,"portable writer identity")
    results = {}
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        writers = [WRITER]
        if static:
            writers.append(build(tmp,True))
        for ex in examples(group):
            binary = read_program(ex.folder/"app")
            check(image(ex.plan) == binary, "Python writer mismatch")
            data = pack_plan(ex.plan)
            path = HERE/"plans"/group/(ex.name+".act")
            record(path,data,create)
            for w in writers:
                output = subprocess.run([w],input=data,capture_output=True,timeout=5,check=True)
                check(not output.stderr and output.stdout==binary and decode(output.stdout)==ex.plan, "portable mismatch")
            dest = directory/ex.name
            save(dest,output.stdout,True)
            for x,y in ex.examples():
                check(run(dest,x) == y, "wrong example output")
            results[ex.name] = dict(application=sha(binary),plan=sha(data),bytes=len(data),
                                    application_bytes=len(binary),target=ex.target,extra=ex.extra)
    manifest = dict(writer=digest, applications=results)
    record(HERE/(group+".json"),encode(manifest),create)
    print(group, len(results), "programs,",len(writers),"portable builds,",2*len(results),"examples checked")
    return results


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("group",choices=GROUPS)
    cli.add_argument("--create",action="store_true")
    cli.add_argument("--skip-static",action="store_true", help="skip the extra development build of the static version")
    args = cli.parse_args()
    inventory(args.group,args.create,not args.skip_static)
