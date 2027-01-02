"""Verify complete static readback, input boundaries and optional GCC/TinyCC rebuilds."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from certify import new_or_same
from chain import prompt
from evidence import keep, load
from language import ROOT, require
from support import binary, build, check_process, h, hardened, hashes, store
from .panel import DEMO, EXAMPLE, HOME, RAW, expected, predict, queries
from .reader import MODES, decode, request, source

SOURCES = ("table/verify.py", "table/reader.py", "table/aggregate.inc", "table/predictions.json",
           "table/queries.json.gz", "pipe_source.py", "source/lines.inc", "source/runtime.inc",
           "source/pipe.inc", "chain_recovery.json.gz", "chains.json.gz", "support.py")


def cases():
    q = (("plus", 0),)
    # All byte alignments, newlines on both sides of the input block
    # boundary, long fields and a final unterminated row.
    rows = [b"\x80"*(i % 67)+b"\t"+str(i % 16384).encode()+b"\t\xff\r\n"
            for i in range(32768)]
    full = b"a"*(2**20-2)+b"\t5"
    steps = (("at least", 0),)*128
    values = (0, 1, 9, 10, 99, 100, 127, 255, 256, 65535, 65536, 2**31, 2**32-1)
    digits = b"".join(f"n\t{x}\n".encode() for x in values)*12000
    for mode in MODES:
        base = 2, q, mode
        yield base, [b"", b"no-tab\n", b"x\t\n", b"z\t-1", b"x\t4294967296", b"\t4\r",
                     b"x\t"+b"0"*65536+b"23\n", b"n\t77\tq\nbad", full, full+b"\n",
                     b"a"+full+b"\n", b"a"+full, b"".join(rows)+b"\t13", digits,
                     b"x\t7\n"*45000+b"\tmissing", b"a"*65535+b"\t110\nb\t000099"]
        yield (65535, steps, mode), [b"\t"*65534+b"65535", b"\t"*65533+b"65535"]
    yield (1, q, "histogram"), [b"".join(f"{i}\n".encode() for i in reversed(range(65536)))*2,
                                 b"42\n65535\n65536\n", b"4294967295"]
    yield (1, q, "stats"), [b"4294967295\n"*500_000, b"0\n0\n0\n", b"17\n4\n8\n33\n5\n"]
    yield (1, (("below", 0),), "stats"), [b"17\n"]
    yield (1, (("below", 1),), "histogram"), [b"65536\n0\n4294967295\n"]
    yield (1, (("mod", 4294967295),)*128, "values"), [b"4294967295\n4294967294\n"]


def extra(ccs, create):
    count = comparisons = corruptions = failures = 0
    with TemporaryDirectory() as d:
        tmp = Path(d)
        for spec, inputs in cases():
            raw = predict(spec)
            require(decode(raw) == spec, "different boundary query")
            targets = [tmp/"direct"]
            binary(targets[0], raw)
            for cc in ccs:
                targets.append(tmp/cc)
                build(cc, targets[-1], source(raw))
            for exe in targets:
                require(hardened(exe), "missing worker confinement")
            for data in inputs:
                truth = expected(spec, data)
                count += 1
                for exe in targets:
                    check_process([exe], data, truth, (spec[-1], count, exe.name), timeout=60)
                    comparisons += 1
        for mode, spec in DEMO.items():
            folder = HOME/mode
            raw = predict(spec)
            require((folder/"app").read_bytes() == raw and (folder/"input.tsv").read_bytes() == EXAMPLE
                    and (folder/"prompt.txt").read_bytes() == request(raw)+b"\n", "demo")
            new_or_same(folder/"recovered.c", source(raw), create)
            for pos in (0, 64, 320, 900, 1000, 1472, 1488, 1504, 3008, 3300, 4096, 4160, 4352, 4607):
                other = bytearray(raw)
                other[pos] ^= 1
                try:
                    decode(other)
                except ValueError:
                    corruptions += 1
                else:
                    raise ValueError("changed constant accepted")
            for cc in ("direct", *ccs):
                path = tmp/cc
                if cc == "direct":
                    binary(path, raw)
                else:
                    build(cc, path, source(raw))
                check_process([path], EXAMPLE, (0, (folder/"output.tsv").read_bytes()), mode)
                with open("/dev/full", "wb", buffering=0) as full:
                    p = subprocess.run([path], input=EXAMPLE, stdout=full, stderr=subprocess.PIPE, timeout=4)
                require(p.returncode == 1 and not p.stderr, "output error")
                failures += 1
    return dict(contracts=count, comparisons=comparisons, modified_rejected=corruptions, write_errors=failures)


def replay(task):
    (i, spec, data, original), record, previous, original_id, ccs = task
    raw = predict(spec)
    code = source(raw)
    require(decode(raw) == spec and request(raw) == prompt(*spec), "different reverse projection")
    truth = expected(spec, data)
    require([i, h(prompt(*spec)), h(data), h(raw), h(truth[1])] == record, "identity changed")
    if original is not None:
        require(h(code.replace(h(raw).encode(), original_id.encode(), 1)) == previous, "different legacy C")
    with TemporaryDirectory() as tmp:
        for cc in ccs:
            path = Path(tmp)/cc
            build(cc, path, code)
            check_process([path], data, truth, (i, spec[-1], cc))
    return h(code)


def main(create=False, rebuild=False, workers=2):
    require(1 <= workers <= 6 and (not create or rebuild), "verification settings")
    ccs = ("gcc", "tcc") if rebuild else ()
    observed = extra(ccs, create)
    print("Boundary checks", observed, flush=True)
    first = load(ROOT/"chain_recovery.json.gz")
    old = load(ROOT/"chains.json.gz")
    jobs = ((q, record, first[q[0]], old[q[0]]["elf"], ccs) for q, record in
            zip(queries(), load(RAW), strict=True))
    ids = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for digest in pool.map(replay, jobs, chunksize=8):
            ids.append(digest)
            if len(ids) % 1024 == 0:
                print("Reconstructed", len(ids), flush=True)
    require(len(set(ids)) == len(ids) == 4608, "distinct sources")
    identity = keep(HOME/"recovery.json.gz", ids, create)
    record = dict(sources=hashes(*SOURCES), records=identity, programs=len(ids), **observed)
    if rebuild:
        record.update(compilers=ccs, rebuilds=len(ids)*len(ccs))
        store(HOME/"verification.json", record, create)
    else:
        import json
        saved = json.loads((HOME/"verification.json").read_text())
        for k in ("sources", "records", "programs", "contracts", "modified_rejected"):
            require(record[k] == saved[k], "saved readback differs")
    print("Reconstructed", len(ids), "C files and checked", len(ids)*len(ccs), "compiler outputs")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--rebuild", action="store_true")
    cli.add_argument("--workers", type=int, default=2)
    main(**vars(cli.parse_args()))
