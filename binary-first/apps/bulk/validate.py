"""Match every checked batch program to the single-request experiment, including its C."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from chain import prompt
from evidence import load
from language import FILE, ROOT, require
from many_validate import unsafe_requests
from support import binary, check_process, h, hardened, hashes, store
from table.panel import DEMO, RAW, expected, queries
from table.reader import source
from .write import HOME, LIMIT, WRITER, infer, output, readback

SOURCES = ("bulk/train.py", "bulk/proof-batch", "bulk/model.json", "bulk/write.py", "bulk/validate.py",
           "table/panel.py", "table/reader.py", "table/queries.json.gz", "table/recovery.json.gz",
           "many_validate.py", "support.py", "proof.py")


def records():
    return list(zip(queries(), load(RAW), load(ROOT/"table/recovery.json.gz"), strict=True))


def refusal(f, *args):
    try:
        f(*args)
    except ValueError:
        return
    raise ValueError("missing refusal")


def main(create=False):
    require(hardened(WRITER), "no additional filter before prompt read")
    cases = records()
    checks = Counter()
    seen = set()
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        app = tmp/"worker"
        for offset in range(0, len(cases), 256):
            rows = cases[offset:offset+256]
            payload = b"".join(prompt(*spec)+b"\n" for (_, spec, _, _), _, _ in rows)
            programs = readback(payload, infer(payload))
            checks["batches"] += 1
            for (item, row, c_hash), (_, raw) in zip(rows, programs, strict=True):
                i, spec, data, _ = item
                truth = expected(spec, data)
                require(row == [i, h(prompt(*spec)), h(data), h(raw), h(truth[1])], "file or result changed")
                require(h(source(raw)) == c_hash, "source changed")
                seen.add(h(raw))
                binary(app, raw)
                check_process([app], data, truth, spec)
                checks["executed"] += 1
                checks["sources"] += 1
        require(len(seen) == checks["executed"] == 4608 and checks["batches"] == 18, "panel size")
        prompts = [prompt(*spec)+b"\n" for spec in DEMO.values()]
        data = b"".join(prompts)*2
        raw = infer(data)
        require(raw == b"".join(infer(p) for p in prompts)*2, "repeat requests")
        for wrong in (raw[:FILE], raw+b"\0", raw[FILE:]+raw[:FILE], raw[:-1]+b"\x01",
                      raw[:-FILE]+bytes(FILE), raw[:-FILE]+b"\0"+raw[1:FILE]):
            refusal(output, data, wrong, tmp/"refused", True)
            require(not (tmp/"refused").exists(), "partial directory")
            checks["output_refusals"] += 1
        refusal(infer, b" "*(LIMIT+1))
        for invalid in unsafe_requests():
            check_process([WRITER], invalid, (2, b""), "invalid batch")
            checks["rejected_batches"] += 1
        for count in (1, 16, 255, 256):
            data = prompts[0]*count
            raw = infer(data)
            root = tmp/str(count)
            require(output(data, raw, root, sources=True) == count, "export")
            index = json.loads((root/"manifest.json").read_bytes())
            require(len(index) == count and len(list(root.iterdir())) == count*2+1, "manifest count")
            for n, row in enumerate(index):
                prog = root/row["file"]
                blob = raw[n*FILE:(n+1)*FILE]
                code = source(blob)
                require(prog.read_bytes() == blob and prog.with_suffix(".c").read_bytes() == code and
                        row["sha256"] == h(blob) and row["source_sha256"] == h(code) and
                        prog.stat().st_mode & 0o777 == 0o700, "exported bytes")
                checks["exports"] += 1
            try:
                output(data, raw, root)
            except FileExistsError:
                checks["existing_refusals"] += 1
            else:
                raise ValueError("overwrote existing directory")
    print(dict(checks), flush=True)
    store(HOME/"validation.json", dict(sources=hashes(*SOURCES), checks=dict(checks),
                                      filter_before_input=True), create)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
