"""Identity of assistant proposals, frozen before the test implementations."""
from argparse import ArgumentParser
import json
from .target import HERE,BASE,active
from .requests import REQUESTS

ASSISTED = HERE/"assisted"
PROPOSALS = ASSISTED/"initial.json"


def check_selection():
    from shared import check,filehash
    sources = json.loads((HERE/"selection.json").read_bytes())
    check(all(filehash(BASE/p)==v for p,v in sources.items()),"interactive generator changed")
    return filehash(HERE/"selection.json")


def confirm(create=False):
    from shared import record,encode,check,filehash
    from .engine import code
    from reader import describe
    active()
    answers = {}
    for name in REQUESTS:
        path = ASSISTED/(name+".txt")
        raw = code(path.read_text())
        answers[name] = dict(answer=filehash(path),image=describe(raw))
    check(len({v["image"]["sha256"] for v in answers.values()})==len(REQUESTS)==8,"reused image")
    record(PROPOSALS,encode(dict(selection=check_selection(),prompts=filehash(HERE/"requests.py"),
                                 answers=answers)),create)
    return answers


if __name__=="__main__":
    from .target import select
    select()
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create",action="store_true")
    data = confirm(cli.parse_args().create)
    for name,answer in data.items():
        print(name,answer["image"]["application_bytes"],"application bytes")
