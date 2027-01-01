"""Independent recognizer and C readback for the two small grayscale layouts."""

from argparse import ArgumentParser
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/"lab"))
from pixels import DOMAIN, require  # noqa: E402
import raster  # noqa: E402


FIXED = {"invert": bytes([246, 208]), "double": bytes([0, 192, 25, 210, 8, 208]),
         "halve": bytes([208, 232])}
VARIABLE = {"add": (4, bytes([25, 210, 8, 208])),
            "sub": (44, bytes([25, 210, 246, 210, 32, 208])), "and": (36, b""), "or": (12, b"")}


def scalar(op, n):
    if op in FIXED:
        require(n is None, "unexpected operand")
        return FIXED[op]
    code, ending = VARIABLE[op]
    return bytes([code, n])+ending


def vector(op, n):
    if op == "invert":
        return bytes([102, 15, 118, 201, 102, 15, 239, 193])
    if op == "double":
        return bytes([102, 15, 220, 192])
    m = 254 if op == "halve" else n
    prefix = bytes([184])+bytes([m])*4+bytes([102, 15, 110, 200, 102, 15, 112, 201, 0])
    action = {"add": 220, "sub": 216, "and": 219, "or": 235, "halve": 219}[op]
    return prefix+bytes([102, 15, action, 193])+(bytes([102, 15, 113, 208, 1]) if op=="halve" else b"")


@lru_cache(maxsize=1100)
def table(op, n):
    if op == "invert":
        return DOMAIN[::-1]
    if op == "double":
        return bytes(min(x+x, 255) for x in DOMAIN)
    if op == "halve":
        return bytes(x//2 for x in DOMAIN)
    if op == "add":
        return bytes(min(255, x+n) for x in DOMAIN)
    if op == "sub":
        return bytes(max(0, x-n) for x in DOMAIN)
    if op == "and":
        return bytes(x & n for x in DOMAIN)
    if op == "or":
        return bytes(x | n for x in DOMAIN)
    raise ValueError("unknown expression")


def curve(steps):
    values = DOMAIN
    for step in steps:
        values = values.translate(table(*step))
    return values


def construct(steps, wide):
    require(0 <= len(steps) <= 4, "incorrect operation count")
    body = b"\x89\xf8"+b"".join(scalar(*s) for s in steps)+b"\xc3"
    if wide:
        lanes = b"\xf3\x0f\x6f\x07"+b"".join(vector(*s) for s in steps)+b"\xf3\x0f\x7f\x07\xc3"
        return (raster.header(768+len(lanes))+raster.stub(True)+body).ljust(768,b"\0")+lanes
    return raster.header(512+len(body))+raster.stub()+body


def decode(elf):
    require(type(elf) is bytes and (515 <= len(elf) <= 547 or 777 <= len(elf) <= 869),
            "unknown file size")
    wide = len(elf) > 547
    point, output = 514, []
    while point < len(elf) and elf[point] != 195:
        require(len(output) < 4 and point+1 < len(elf), "incorrect body size")
        tag = elf[point]
        candidates = [(k, None) for k, raw in FIXED.items() if raw[0] == tag]
        candidates.extend((k, elf[point+1]) for k, (b, _) in VARIABLE.items() if b == tag)
        require(len(candidates) == 1, "unknown instruction")
        seq = candidates[0]
        raw = scalar(*seq)
        require(elf.startswith(raw, point), "unexpected instruction bytes")
        output.append(seq)
        point += len(raw)
    require(construct(output, wide) == elf, "noncanonical image or inconsistent implementations")
    return tuple(output), wide


def expression(op, n, wide):
    if op == "invert":
        return "~x" if wide else "255u - x"
    if op == "halve":
        return "(bytes16)(((words8)(x & SPLAT(254))) >> 1)" if wide else "x / 2u"
    if op in ("or", "and"):
        sign = "|" if op == "or" else "&"
        return f"x {sign} SPLAT({n})" if wide else f"x {sign} {n}u"
    if wide:
        fn = "psubusb128" if op == "sub" else "paddusb128"
        value = "x" if op == "double" else f"SPLAT({n})"
        return f"(bytes16)__builtin_ia32_{fn}((packed)x, (packed){value})"
    if op == "double":
        return "x > 127u ? 255u : x * 2u"
    if op == "add":
        return f"x > {255-n}u ? 255u : x + {n}u"
    return f"x < {n}u ? 0u : x - {n}u"


def source(elf):
    steps, wide = decode(elf)
    c = ["unsigned char pixel(unsigned char x)", "{"]
    c.extend("    x = "+expression(*s, False)+";" for s in steps)
    c.extend(["    return x;", "}"])
    if wide:
        c.extend(["", "/* GCC vector operations on x86-64 with SSE2. */",
                  "typedef unsigned char bytes16 __attribute__((vector_size(16)));",
                  "typedef char packed __attribute__((vector_size(16)));",
                  "typedef unsigned short words8 __attribute__((vector_size(16)));",
                  "#define SPLAT(n) ((bytes16){n,n,n,n,n,n,n,n,n,n,n,n,n,n,n,n})", "",
                  "void sixteen(unsigned char *p)", "{", "    bytes16 x;",
                  "    __builtin_memcpy(&x, p, 16);"])
        c.extend("    x = "+expression(*s, True)+";" for s in steps)
        c.extend(["    __builtin_memcpy(p, &x, 16);", "}"])
    return "\n".join(c+[""])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("program", type=Path)
    cli.add_argument("--source", type=Path)
    args = cli.parse_args()
    try:
        with args.program.open("rb") as f:
            data = f.read(870)
        steps, wide = decode(data)
        print("SSE2 and scalar" if wide else "scalar", steps)
        print("SHA-256", sha256(data).hexdigest())
        if args.source:
            with args.source.open("x", encoding="ascii") as out:
                out.write(source(data))
        else:
            print(source(data), end="")
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
