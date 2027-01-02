"""Run the frozen table writer and independent arithmetic checks before lifting its code."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from certify import new_or_same
from chain import prompt
from chain_cases import invalid, panel
from chain_truth import oracle
from evidence import keep, load
from language import ROOT, require
from limits import check_layout
from support import binary, check_process, h, hardened, hashes, store
from .labels import label
from .train import HOME, MODEL, samples

RAW = HOME/"queries.json.gz"
EXAMPLE = b"a\t0\nb\t63\nc\t64\nd\t128\ne\t64\nf\t198\n"
DEMO = {mode: (2, (("at least", 64), ("divide", 64)), mode) for mode in ("stats", "histogram")}
SOURCES = ("table/panel.py", "table/training.json", "table/proof-table", "chains.json.gz",
           "chain_cases.py", "chain_truth.py", "limits.py", "support.py", "evidence.py")


def expected(spec, data):
    col, steps, mode = spec
    if mode not in DEMO:
        return oracle(spec, data)[0]
    code, out = oracle((col, steps, "values"), data)[0]
    if code:
        return code, b""
    keys = [int(z) for z in out.splitlines()]
    if mode == "histogram":
        if any(x > 65535 for x in keys):
            return 2, b""
        freq = Counter(keys)
        return 0, b"".join(f"{x}\t{freq[x]}\n".encode() for x in sorted(freq))
    total = sum(keys)
    if total > 2**64-1:
        return 2, b""
    ext = f"{min(keys)}\t{max(keys)}" if keys else "-\t-"
    return 0, f"{len(keys)}\t{total}\t{ext}\n".encode()


def queries():
    for item, prior in zip(panel(), load(ROOT/"chains.json.gz"), strict=True):
        i, group, spec, data = item
        require(prior["id"] == i and prior["prompt"] == h(prompt(*spec)) and
                prior["input"] == h(data), "different original query")
        yield i, spec, data, prior["output"]
        # One of each 16 original cases. Cycle the offset to balance lengths.
        if i % 16 == (i//16) % 16:
            col, steps, _ = spec
            yield i, (col, steps, "stats"), data, None
            safe = steps[:127]+(("mask", 65535),)
            yield i, (col, safe, "histogram"), data, None


def predict(spec, ending=b"\n"):
    text = prompt(*spec)+ending
    raw = subprocess.check_output([MODEL], input=text, timeout=4, env={})
    require(raw == label(*spec), "unexpected prediction")
    return raw


def main(create=False):
    train = json.loads((HOME/"training.json").read_bytes())
    examples = list(samples())
    require([h(predict(s)) for s in examples] == train["files"], "training files")
    seen = {x for _, ((_, x),), _ in examples}
    columns = {col for col, _, _ in examples}
    checks = []
    counts, nonempty = Counter(), Counter()
    with TemporaryDirectory() as temp:
        worker = Path(temp)/"program"
        for j, (i, spec, data, digest) in enumerate(queries()):
            col, steps, mode = spec
            require(col not in columns and all(x not in seen for _, x in steps), "training overlap")
            code = predict(spec, (b"\n", b"", b"\r\n")[j % 3])
            check_layout(code)
            truth = expected(spec, data)
            require(truth[0] == 0 and (digest is None or h(truth[1]) == digest), "reference output")
            binary(worker, code)
            check_process([worker], data, truth, (i, mode))
            checks.append([i, h(prompt(*spec)), h(data), h(code), h(truth[1])])
            counts[mode] += 1
            if mode in DEMO:
                nonempty[mode] += bool(truth[1]) and truth[1] != b"0\t0\t-\t-\n"
        for mode, spec in DEMO.items():
            folder = HOME/mode
            raw = predict(spec)
            binary(worker, raw)
            answer = expected(spec, EXAMPLE)
            require(hardened(worker), "policy missing")
            check_process([worker], EXAMPLE, answer, mode)
            new_or_same(folder/"prompt.txt", prompt(*spec)+b"\n", create)
            new_or_same(folder/"app", raw, create, executable=True)
            new_or_same(folder/"input.tsv", EXAMPLE, create)
            new_or_same(folder/"output.tsv", answer[1], create)
        bad = [*invalid(), b"column 2 | plus 0 | stats 1", b"column 1 | sum | stats",
               b"column 2 | plus 1 | hist", b"column 2 | plus 1 | histogram | stats"]
        for request in bad:
            check_process([MODEL], request, (2, b""), "invalid request")
    require(len(checks) == len({row[3] for row in checks}) == 4608, "application count")
    doc = dict(sources=hashes(*SOURCES), training=len(examples), counts=dict(counts),
               nonempty=dict(nonempty), rejected=len(bad), records=keep(RAW, checks, create))
    store(HOME/"predictions.json", doc, create)
    print(len(checks), "programs matched", dict(counts), dict(nonempty), len(bad), "rejected requests")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
