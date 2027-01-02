"""Check the assistant track in phases, publishing the direct observations before C."""
from argparse import ArgumentParser
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from check import build, generated, run
from machine import evaluate
from reader import decode, describe
from recover import recover
from shared import ROOT, check, encode, filehash, record, save, sha
from .fixtures import cases
from .tasks import TASKS


def contracts(name):
    entries = json.loads((ROOT/"study/cases.json").read_bytes())[name]
    seen = set()
    for label, data, expected in cases(name):
        check(entries[label] == dict(input=sha(data), size=len(data), expected=sha(expected[1]),
                                     length=len(expected[1]), status=expected[0]), "changed data "+label)
        check(label not in seen, "duplicate case")
        seen.add(label)
        yield label, data, expected
    check(seen == set(entries), "missing cases")


def receipt(result):
    status, data = result
    return [status, len(data), sha(data)]


def test(name, phase, create):
    prompt = TASKS[name]
    dest = Path("examples")/name
    path = ROOT/"study/assisted"/(name+".ops")
    frozen = json.loads((ROOT/"study/assisted/initial.json").read_bytes())[name]
    results = {}
    with TemporaryDirectory() as d:
        tmp = Path(d)
        if phase == "native":
            plan, raw = generated(path.read_text())
            check(dict(ops=filehash(path), prompt=sha(prompt.encode()), **describe(raw)) == frozen,
                  "program changed "+name)
            save(tmp/"direct", raw, True)
            methods = ["direct"]
            results["image"] = sha(raw)
        else:
            check((ROOT/"study/native.json").exists(), "check native files first")
            raw = (ROOT/dest/"app").read_bytes()
            check(sha(raw) == frozen["sha256"], "unexpected native image")
            source = recover(raw)
            results["source"] = sha(source)
            methods = ["gcc", "tcc"]
            for cc in methods:
                build(cc, source, tmp/cc)
        rows = {}
        for label, data, expected in contracts(name):
            by_method = {}
            for key in methods:
                result = run(tmp/key, data, timeout=10)
                check(result == expected, (name, key, label, receipt(result), receipt(expected)))
                by_method[key] = receipt(result)
            if phase == "native" and label != "workload":
                result = evaluate(plan, data)
                check(result == expected, (name, label, "evaluator", receipt(result), receipt(expected)))
                by_method["reference"] = receipt(result)
            rows[label] = by_method
            if label == "visible-0":
                example = data, expected[1]
        if phase == "native":
            for key, data in (("request.txt", (prompt+"\n").encode()), ("app", raw),
                              ("input", example[0]), ("expected", example[1])):
                record(dest/key, data, create)
            exe = ROOT/dest/"app"
            if create:
                exe.chmod(0o700)
            check(exe.stat().st_mode & 0o100 and decode(exe.read_bytes()) == plan, "native example")
        else:
            record(dest/"recovered.c", source, create)
    results.update(tests=len(rows), observations=rows)
    return results


def main(phase, create=False):
    data = {"cases": filehash(ROOT/"study/cases.json"), "frozen": filehash(ROOT/"study/assisted/initial.json")}
    complete = {}
    for name in TASKS:
        row = test(name, phase, create)
        print(phase, name, row["tests"], flush=True)
        complete[name] = row
    raw = encode(complete)
    path = ROOT/"study"/(phase+".json.gz")
    if create and not path.exists():
        save(path, gzip.compress(raw, mtime=0))
    check(gzip.decompress(path.read_bytes()) == raw, "different observations")
    data.update(rows=sum(x["tests"] for x in complete.values()), evidence=sha(raw),
                status={name: {key: value for key, value in x.items() if key != "observations"}
                        for name,x in complete.items()})
    record("study/"+phase+".json", encode(data), create)
    print("Checked", data["rows"], phase, "contracts")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=["native","rebuild"])
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
