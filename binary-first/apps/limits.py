"""Test fixed resource boundaries, executable layout and ordinary write errors."""
from argparse import ArgumentParser
from pathlib import Path
from struct import unpack_from
import subprocess
from tempfile import TemporaryDirectory

import certify
from chain import EXAMPLE
import chain_eval
from language import DEFAULTS, ROOT, require
from oracles import expected
from proof import describe
from support import binary, build, check_process, h, hashes, store

MIB = 1048576


def check_layout(raw):
    require(raw[:7] == b"\x7fELF\x02\x01\x01" and unpack_from("<HH", raw, 16) == (3, 62), "not PIE")
    entry, start = unpack_from("<QQ", raw, 24)
    size, n = unpack_from("<HH", raw, 54)
    require(size == 56 and n == 4, "program table")
    rows = [unpack_from("<IIQQQQQQ", raw, start+i*size) for i in range(n)]
    require([r[:2] for r in rows] == [(1, 5), (1, 4), (1, 6), (0x6474e551, 6)], "page permissions")
    code, const, zero, stack = rows
    require(code[2:7] == (0, 0, 0, 4096, 4096) and 288 <= entry < 4096, "bad entry")
    require(const[2:5] == (4096,)*3 and const[5] == const[6] == len(raw)-4096, "constant region")
    require(zero[3] % 4096 == 0 and zero[3] >= len(raw) and zero[5] == 0 < zero[6]
            and stack[5:7] == (0, 0), "zero-fill or stack")
    return zero[6]


def contracts(k, bits):
    if k == "sort":
        # Every value is inspected. The distinct keys include signed extrema.
        unit = b"2\n-9223372036854775808\n9223372036854775807\n0\n"
        num = unit*(1 << 19)
        yield "capacity", num, (0, b"1\t9223372036854775807\n2\t2\n3\t0\n4\t-9223372036854775808\n")
        yield "one_over", num+b"1\n", (2, b"")
    elif k == "png":
        w, height = 8192, 2730
        body = b"\x1b\x87\xfa"*(w*height)
        base = b"P6\n#"
        end = b"\n8192 2730\n255\n"
        header = base+b" "*(64*MIB-len(base)-len(end)-len(body))+end
        data = header+body
        require(len(data) == 64*MIB, "wrong capacity")
        yield "capacity", data, expected("png", bits, data)
        yield "one_over", b"P6\n "+data[3:], (2, b"")
        for height in (8192, 8193):
            data = f"P6\n1 {height}\n255\n".encode()+bytes(height*3)
            yield "height_"+str(height), data, expected("png", bits, data)
    elif k == "find":
        for n in (MIB, MIB+1):
            data = b"x"*(n-5)+b"error\n"
            yield "row_"+str(n), data, (0, b"1\n") if n == MIB else (2, b"")
    elif k == "http":
        tail = b'"GET / HTTP/1.1" 200 4294967295'
        data = b"x"*(MIB-len(tail))+tail+b"\n"
        yield "row_max", data, (0, b"200,1,4294967295,4294967295,4294967295\n")
        yield "row_over", b"x"+data, (2, b"")
    else:
        require(k == "pipe", "unknown test")
        row = b"a"*(MIB-3)+b"\t64"
        yield "row_max", row, (0, b"1\t"+row+b"\n")
        yield "row_over", b"x"+row, (2, b"")


def run(tmp, k, compilers):
    bits, text = DEFAULTS[k] if k != "pipe" else ((), b"")
    if k == "png":
        bits = (0, 0, 0, 0, 1)
    raw = certify.generate(k, bits, text) if k != "pipe" else chain_eval.generate(EXAMPLE)
    info, reader = describe(raw)
    bss = check_layout(raw)
    binaries = [tmp/"direct"]
    binary(binaries[0], raw)
    for cc in compilers:
        build(cc, tmp/cc, reader.source(raw))
        binaries.append(tmp/cc)
    cases = {}
    for tag, data, truth in contracts(k, bits):
        for exe in binaries:
            check_process([exe], data, truth, (k, tag, exe.name), timeout=60)
        cases[tag] = dict(size=len(data), input=h(data), code=truth[0], bytes=len(truth[1]), reply=h(truth[1]))
    sample = next((ROOT/"examples"/k).glob("input.*")).read_bytes()
    for exe in binaries:
        with open("/dev/full", "wb", buffering=0) as full:
            proc = subprocess.run([exe], input=sample, stdout=full, stderr=subprocess.PIPE, timeout=5, env={})
            require(proc.returncode == 1 and not proc.stderr, "write error "+k)
    return dict(cases=cases, program=info, zero_fill=bss, write_failure=1)


def main(tiny=False, create=False):
    require(not create or tiny, "both compilers required for collection")
    compilers = ("gcc", "tcc") if tiny else ("gcc",)
    result = {}
    with TemporaryDirectory() as d:
        for k in ("find", "sort", "http", "pipe", "png"):
            result[k] = run(Path(d), k, compilers)
            print(k, "limits and write errors OK", flush=True)
    for writer in ("proof-apps", "proof-pipe", "many/proof-many", "many/proof-dense", "compact/proof-apps"):
        check_layout((ROOT/writer).read_bytes())
    store(ROOT/"limits.json", dict(results=result, sources=hashes("limits.py", "proof.py", "WRITERS.sha256",
                                                                 "oracles.py", "support.py")), create)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--tiny", action="store_true")
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
