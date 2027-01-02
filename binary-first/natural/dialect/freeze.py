"""Fix the two first-response translations before any withheld checks."""
from argparse import ArgumentParser
import json

from shared import ROOT,check,encode,filehash,record,sha
from session import screen
from study.fixtures import visible
from .translate import normalize

HERE = ROOT/"dialect"
CASES = ("queue","regions")
PLAN = HERE/"selection.json"
FILES = ("dialect/PLAN.md dialect/translate.py dialect/freeze.py dialect/__main__.py "
         "repair/notation.py blocks.py program.py session.py study/schedule.json study/cases.json "
         "replication/registry.json").split()


def freeze(create=False):
    answers = {}
    for name in CASES:
        source = ROOT/"study/observations"/(name+"-1.json")
        original = json.loads(source.read_bytes())
        check(original["index"]==1 and original["name"]==name and original["outcome"]["status"]=="FORMAT",
              "wrong source")
        text = original["model"]["text"]
        examples = visible(name)
        check(screen(text,examples)[0]["status"]=="FORMAT","original response status")
        answer,changes = normalize(text)
        result,image = screen(answer,examples)
        check(result["status"]=="MATCH" and image,"visible contract")
        path = HERE/"proposals"/(name+".json")
        record(path,encode(dict(text=answer)),create)
        answers[name] = dict(original=filehash(source),input=sha(text.encode()),proposal=filehash(path),
                             changes=changes,output=sha(image),language_ns=original["model"]["elapsed_ns"],
                             visible=[dict(data=sha(x),answer=sha(y[1])) for x,y in examples])
    record(PLAN,encode(dict(inputs={p:filehash(ROOT/p) for p in FILES},answers=answers)),create)
    return filehash(PLAN)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create",action="store_true")
    print(freeze(cli.parse_args().create))
