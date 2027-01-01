"""Recover the supported scalar dataflow and C source from a complete TSV ELF.

No training logic, predictor, prompts, sidecars or native execution are needed.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from


BASE = "893b690231f92ba3b782646786d2337dc33baf2ccce92a1aa2b50d73b4c5e216"
HERE = Path(__file__).resolve().parent
MODES = ("values", "annotate", "count", "sum")
SIMPLE = {0x05: "plus", 0x2d: "minus", 0x25: "mask", 0x0d: "or", 0x35: "xor"}
BRANCH = {0x72: "below", 0x73: "at least", 0x74: "equals", 0x75: "exclude",
          0x76: "at most", 0x77: "above"}


def operation(raw, p):
    op = raw[p]
    if op == 0x69 and raw[p+1] == 0xc0:
        return ("times", unpack_from("<I", raw, p+2)[0]), p+6
    n = unpack_from("<I", raw, p+1)[0]
    if op in SIMPLE:
        return (SIMPLE[op], n), p+5
    if op == 0x3d and raw[p+5] in BRANCH and raw[p+6:p+9] == b"\x02\xf9\xc3":
        return (BRANCH[raw[p+5]], n), p+9
    if op == 0xb9:
        tail = raw[p+5:p+10]
        if tail == bytes.fromhex("39c80f42c1"):
            return ("floor", n), p+10
        if tail == bytes.fromhex("39c80f47c1"):
            return ("cap", n), p+10
        if tail[:4] == bytes.fromhex("31d2f7f1") and n:
            mod = raw[p+9:p+11] == b"\x89\xd0"
            return ("mod" if mod else "divide", n), p+(11 if mod else 9)
    raise ValueError("unrecognized step at byte "+str(p))


def decode(raw):
    if len(raw) != 4608:
        raise ValueError("wrong image size")
    fixed = bytearray(raw)

    def immediate(offset, register):
        if fixed[offset:offset+2] != bytes([0x41, 0xb8+register]) or fixed[offset+6] != 0xc3:
            raise ValueError("missing register definition")
        n = unpack_from("<I", fixed, offset+2)[0]
        fixed[offset:offset+7] = bytes(7)
        return n

    column = immediate(1472, 1)
    mode = immediate(1488, 2)
    if not (1 <= column <= 65535 and mode < 4):
        raise ValueError("unsupported column or mode")
    steps = []
    pc = 1536
    while raw[pc:pc+2] != b"\xf8\xc3":
        if len(steps) == 128:
            raise ValueError("too many steps")
        item, pc = operation(raw, pc)
        steps.append(item)
    fixed[1536:pc+2] = bytes(pc+2-1536)
    if not steps or sha256(fixed).hexdigest() != BASE:
        raise ValueError("empty sequence or changed runtime, metadata or padding")
    return column, tuple(steps), MODES[mode]


def statement(op, n):
    arithmetic = {"plus": "+", "minus": "-", "times": "*", "divide": "/",
                  "mod": "%", "or": "|", "xor": "^", "mask": "&"}
    tests = {"below": ">=", "above": "<=", "equals": "!=", "exclude": "==",
             "at least": "<", "at most": ">"}
    if op in arithmetic:
        return f"x {arithmetic[op]}= {n}u;"
    if op in tests:
        return f"if (compare(x, {n}u) {tests[op]} 0) return 0;"
    if op not in ("floor", "cap"):
        raise ValueError("operation")
    direction = "<" if op == "floor" else ">"
    return f"if (compare(x, {n}u) {direction} 0) x = {n}u;"


def source(raw):
    column, steps, mode = decode(raw)
    blocks = [f"/* Recovered from {sha256(raw).hexdigest()}. */", "#define LARGE_IO 1",
              f"#define COLUMN {column}", f"#define OUTPUT {mode.upper()}"]
    blocks.extend((HERE/"source"/(part+".inc")).read_text().strip()
                  for part in ("runtime", "lines", "pipe"))
    body = "\n".join(blocks)+"\n"
    return body.replace("/* RECOVERED OPERATIONS */", "\n    ".join(statement(*s) for s in steps)).encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("image", type=Path)
    cli.add_argument("--source", type=Path)
    args = cli.parse_args()
    with args.image.open("rb") as f:
        program = f.read(4609)
    try:
        col, steps, mode = decode(program)
    except ValueError as exc:
        cli.error(str(exc))
    if args.source:
        with args.source.open("xb") as f:
            f.write(source(program))
    print(json.dumps(dict(column=col, operations=steps, output=mode), indent=2))
