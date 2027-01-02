"""Compile the structured C lift under GCC and TinyCC and compare all assigned cases."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from check import build, run
from readable import lift
from shared import ROOT, check, filehash, read_program, record, sha
from .evaluate import OUTPUT, PROGRAMS, store
from .validate import contracts, receipt


def applications(group):
    if group == "assistant":
        for task, original in json.loads((ROOT/"study/native.json").read_bytes())["status"].items():
            yield task, task, ROOT/"examples"/task, original["image"]
    else:
        native = json.loads((OUTPUT/"native.json").read_bytes())["answers"]
        for name, row in json.loads((OUTPUT/"rebuild.json").read_bytes())["applications"].items():
            yield name, native[name]["target"], PROGRAMS/name, row["image"]


def main(group, create=False):
    counts, checks, summary, detail = Counter(), Counter(), {}, {}
    for name, target, folder, hash_elf in applications(group):
        elf = read_program(folder/"app")
        check(sha(elf) == hash_elf, "unrecognized application")
        src, graph = lift(elf)
        record(folder/"readable.c", src, create)
        counts.update(graph)
        comparisons = {}
        with TemporaryDirectory() as path:
            files = {cc: Path(path)/cc for cc in ("gcc","tcc")}
            for cc, p in files.items():
                build(cc, src, p)
            for label, data, expected in contracts(target):
                outcomes = {}
                for cc, app in files.items():
                    got = run(app, data, 10)
                    check(got == expected, (name, label, cc, receipt(got), receipt(expected)))
                    checks[cc] += 1
                    outcomes[cc] = receipt(got)
                comparisons[label] = outcomes
        detail[name] = comparisons
        summary[name] = dict(source=sha(src), image=hash_elf, counts=graph, cases=len(comparisons))
        print(name, "reconstructed", graph["loops"], "loops,", graph["gotos"], "gotos,", len(comparisons), "cases",
              flush=True)
    meta = dict(checks=dict(checks), applications=summary, counts=dict(counts),
                sources={p:filehash(ROOT/p) for p in ["structure.py","readable.py","study/readability.py"]})
    store(ROOT/"study"/f"structured-{group}.json", detail, meta, create)
    print(group, len(summary), "applications", dict(checks), dict(counts))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("group", choices=("assistant","autonomous"))
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
