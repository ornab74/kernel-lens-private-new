"""Recognize only a complete, canonical grayscale ELF and recover its arithmetic."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

from fit import image, require


def body(name, number=None):
    """An independently supplied positive control. This is outside the learned writer."""
    if name in ("add", "subtract"):
        require(type(number) is int and 1 <= number <= 255, "invalid operand")
        if name == "add":
            return bytes([4, number, 25, 210, 8, 208])
        return bytes([44, number, 25, 210, 246, 210, 32, 208])
    require(number is None, "unexpected operand")
    return {"invert": b"\xf6\xd0", "double": b"\x00\xc0\x19\xd2\x08\xd0",
            "halve": b"\xd0\xe8"}[name]


def decode(data):
    require(type(data) is bytes and 517 <= len(data) <= 547, "unexpected length")
    tags = {4: "add", 44: "subtract", 246: "invert", 0: "double", 208: "halve"}
    result = []
    pos = 514
    while pos < len(data)-1:
        op = tags.get(data[pos])
        require(op and len(result) < 4, "unknown or excess arithmetic")
        n = data[pos+1] if op in ("add", "subtract") else None
        raw = body(op, n)
        require(data.startswith(raw, pos), "noncanonical arithmetic")
        result.append((op, n))
        pos += len(raw)
    require(image(b"".join(body(*step) for step in result)) == data, "changed executable")
    return tuple(result)


def source(data):
    lines = ["unsigned char pixel(unsigned char x)", "{"]
    for op, n in decode(data):
        if op == "add":
            expression = f"x > {255-n}u ? 255u : x + {n}u"
        elif op == "subtract":
            expression = f"x < {n}u ? 0u : x - {n}u"
        else:
            expression = {"double": "x >= 128u ? 255u : x * 2u",
                          "halve": "x / 2u", "invert": "255u - x"}[op]
        lines.append("    x = "+expression+";")
    return "\n".join(lines+["    return x;", "}", ""])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("program", type=Path)
    cli.add_argument("--source", type=Path, help="write the pixel function to a new file")
    args = cli.parse_args()
    try:
        with args.program.open("rb") as file:
            data = file.read(548)
        steps = decode(data)
        print(" then ".join(op if n is None else f"{op} {n}" for op, n in steps))
        print("program", sha256(data).hexdigest())
        print("body", data[514:-1].hex(" "))
        if args.source:
            with args.source.open("x", encoding="ascii") as out:
                out.write(source(data))
        else:
            print(source(data), end="")
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
