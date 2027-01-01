"""Reproduce and execute the same 4,096 ELF files through both native batch writers."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from chain import MAX_STEPS, label, prompt
from chain_cases import COUNT, invalid, panel
from chain_eval import RAW
from chain_truth import oracle
from evidence import load
from language import FILE, require
from many_writer import HOME, MAX_ROWS, SPARSE, DENSE
from pipe_source import decode
from support import binary, check_process, h, hashes, store


def batch(items):
    return b"".join(prompt(*s)+b"\n" for s in items)


def unsafe_requests():
    good = b"column 1 | plus 0 | values\n"
    for bad in invalid():
        # Two newline-separated prompts are invalid only for the single
        # writer. This exact input is a positive batch regression below.
        if bad == b"column 1 | plus 1 | values\ncolumn 1 | plus 1 | values":
            continue
        yield good+bad+b"\n"+good
    yield from (b"", b"\n", good[:-1], good*257, good*255+good[:-1], good+b"\t",
                good.replace(b"\n", b"\r\n"), good*256+b"\n", b" "*(2**20+4),
                b"column 1 | "+(MAX_STEPS+1)*b"times 0 | "+b"count\n")


def validate(model):
    cases = list(panel())
    old = load(RAW)
    require(len(cases) == len(old) == COUNT, "panel")
    checks = Counter()
    seen = set()
    with TemporaryDirectory() as folder:
        out = Path(folder)/"worker"
        for b in range(0, COUNT, MAX_ROWS):
            tasks = cases[b:b+MAX_ROWS]
            requests = batch([c[2] for c in tasks])
            images = subprocess.check_output([model], input=requests, timeout=8, env={})
            require(len(images) == MAX_ROWS*FILE, "incomplete output")
            checks["batches"] += 1
            for j, (i, _, spec, data) in enumerate(tasks):
                raw = images[j*FILE:(j+1)*FILE]
                row = old[i]
                require(h(raw) == row["elf"] and decode(raw) == spec, "different batch program")
                seen.add(h(raw))
                binary(out, raw)
                truth, _ = oracle(spec, data)
                require(h(truth[1]) == row["output"], "different reference")
                check_process([out], data, truth, (model.name, i))
                checks["executed"] += 1
    require(len(seen) == COUNT, "repeated ELF")
    repeated = [(1, (("plus", n),), "values") for n in (0, 1, 1, 0)]
    check_process([model], batch(repeated), (0, b"".join(label(*q) for q in repeated)), "repetitions")
    checks["duplicate_requests"] = len(repeated)
    for request in unsafe_requests():
        check_process([model], request, (2, b""), "invalid prompt in batch")
        checks["rejected_batches"] += 1
    return dict(checks)


def main(create=False):
    checks = {writer.name: validate(writer) for writer in (DENSE, SPARSE)}
    print(checks)
    store(HOME/"validation.json", dict(checks=checks, sources=hashes(
        "many/models.json", "many_validate.py", "many_writer.py", "many/proof-dense", "many/proof-many",
        "pipe_source.py", "chains.json.gz", "chain_cases.py", "chain_truth.py")), create)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
