"""Record the assistant's first replies and predicted image hashes before testing behavior."""
from argparse import ArgumentParser
from blocks import native
from check import generated
from reader import describe
from shared import ROOT, encode, filehash, record, sha
from .requests import REQUESTS

HERE = ROOT/"extra"
ASSISTED = HERE/"assisted"


def identity():
    result = {}
    for name, (_,prompt) in REQUESTS.items():
        answer = ASSISTED/(name+".txt")
        _, image = generated(native(answer.read_text()))
        result[name] = dict(prompt=sha(prompt.encode()), proposal=filehash(answer), **describe(image))
    return result


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    replies = identity()
    record(ASSISTED/"initial.json", encode(replies), cli.parse_args().create)
    print({name:result["actions"] for name,result in replies.items()})
