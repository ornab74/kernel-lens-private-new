"""Re-evaluate saved development responses with their original input grammars."""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from blocks import native
from check import generated, run
from shared import ROOT, check, encode, filehash, record, save, sha
from . import blocks_v3, blocks_v4
from .pilot import HERE, tasks

CONVERT = {1: lambda x: x, 2: lambda x: x, 3: blocks_v3.native, 4: blocks_v4.native, 5: native}


def responses(full=True):
    for i, name in enumerate(("first", "second", "third"), 1):
        yield name, i, "num"
    for group, version in (("four",3), ("e",4), ("r",4), ("open",4), ("deep",4), ("long",5)):
        if group == "long" and not full:
            continue
        for i, key in enumerate(tasks, 1):
            yield f"{group}{i}", version, key


def audit(full):
    history = {}
    for name, v, key in responses(full):
        guide = HERE/f"guide-v{v}.txt" if v < 5 else ROOT/"guide.txt"
        filename = HERE/(name+".json")
        row = json.loads(filename.read_bytes())
        check(row["guide"] == filehash(guide), name+" guide")
        check(row["request"] == json.loads((HERE/f"e{1+list(tasks).index(key)}.json").read_bytes())["request"],
              "pilot prompt mismatch")
        result = dict(sha256=filehash(filename), guide=v, task=key, engine=row["engine"],
                      seconds=round(row["elapsed_ns"]/1e9,3), tokens=row["usage"]["completion_tokens"],
                      cases=len(tasks[key]), correct=0)
        try:
            _, raw = generated(CONVERT[v](row["text"]))
        except ValueError as exc:
            result.update(outcome="FORMAT", message=str(exc))
        else:
            with TemporaryDirectory() as temp:
                path = Path(temp)/"program"
                save(path, raw, True)
                matches = [run(path, data) == expected for data, expected in tasks[key]]
                result.update(outcome="MATCH" if all(matches) else "MISMATCH", image=sha(raw),
                              correct=sum(matches), matches=matches)
        print(name, key, result["outcome"], result["correct"], "/", result["cases"], result.get("message", ""))
        history[name] = result
    return history


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--early", action="store_true")
    args = cli.parse_args()
    rows = audit(not args.early)
    if not args.early:
        record("development/results.json", encode(rows), args.create)
