"""Decode *only* known native structures. This reader needs no model or sample registry."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import iter_unpack


HERE = Path(__file__).resolve().parent
ROOTS = {
    "find": "85a9ace709a85bebd19ca07045a9da46906ee7711b3fef32df6021caf5b1936f",
    "sort": "abe26cf9192b87cab264a3b03969f65d15f0ee1c932f0ebb682fc1cff93a9c75",
    "http": "27a4527134ccc8fadc6678be2eb77d14c351ee9b9341adff709c15fbed35993d",
    "png": "1d0161899ba44211ce36359b4ca04c3d2835b6cd5cb826447fe1ffc510c3a3e2",
    "gate": "6841e6c852d9dcf64f6f3ceca7e9ab4c1f94e231741d761d316b7186355b059a",
}
NOP = "9090909090"
# Each group changes a logical choice. Repeated sites must agree. The
# entire file after normalization, including padding, is compared
# against the neutral form of that family by the full-content check below.
def io_blocks(at):
    return [(430, "1000", "0001"), (at, "1000", "0001")]


RULES = {
    "find": {
        "COUNT": [(1056, NOP, "e915000000"), (1096, "e9f2fdffff", NOP)],
        "INVERT": [(1051, "84", "85")],
        "NUL": [(915, "0a", "00"), (1076, "0a", "00")],
        "FOLD": [(763, "e91d000000", NOP)],
        "LARGE_IO": io_blocks(876),
    },
    "sort": {
        "DESCENDING": [(i, "0000000000000080", "ffffffffffffff7f") for i in (1084, 1332)],
        "UNIQUE": [(1280, "e916000000", NOP)],
        "NUMBERED": [(1307, "e912000000", NOP)],
        "SKIP_BLANK": [(916, "28feffff", "be000000")],
        "LARGE_IO": io_blocks(770),
    },
    "http": {
        "GROUP_CLASSES": [(1088, "e909000000", NOP)],
        "CSV": [(1277, "09", "2c")],
        "RANGES": [(1338, "e91c000000", NOP)],
        "SKIP_BAD": [(1272, "c4fc", "faff")],
        "LARGE_IO": io_blocks(770),
    },
    "png": {
        "GRAY": [(888, "d3", "c3"), (1006, NOP, "e912000000"), (4377, "02", "00")],
        "INVERT": [(p, "00", "ff") for p in (998, 1001, 1005)],
        "MIRROR": [(970, "e907000000", NOP), (1059, "03", "fd")],
        "FLIP": [(870, NOP, "e905000000"), (1069, "01", "29")],
        "LARGE_IO": io_blocks(740),
    },
    "gate": {
        "VERSION_TWO": [(44, "01", "02")],
        "WIDE": [(12, "2000", "0001")],
        "HIGH": [(60, "02", "05")],
        "MANY_DEVICES": [(92, "10", "40")],
        "MORE_EVENTS": [(116, "08", "20")],
    },
}


def decode(raw):
    if len(raw) not in (4608, 152):
        raise ValueError("not a supported file size")
    for kind, rules in RULES.items():
        if (kind == "gate") != (len(raw) == 152):
            continue
        data, literal, values = bytearray(raw), b"", {}
        if kind == "find":
            n = data[4096]
            literal = data[4097:4097+n]
            if not 1 <= n <= 63 or any(b < 32 or b > 126 for b in literal):
                continue
            data[4096:4097+n] = bytes(1+n)
        for option, fields in rules.items():
            decoded = set()
            for pos, a, b in fields:
                variants = (bytes.fromhex(a), bytes.fromhex(b))
                region = slice(pos, pos+len(variants[0]))
                if data[region] not in variants:
                    break
                decoded.add(variants.index(data[region]))
                data[region] = variants[0]
            else:
                if len(decoded) == 1:
                    values[option] = decoded.pop()
                    continue
            break
        if len(values) == len(rules) and sha256(data).hexdigest() == ROOTS[kind]:
            return kind, values, bytes(literal)
    raise ValueError("unrecognized implementation, inconsistent operands or changed padding")


def source(raw):
    kind, values, text = decode(raw)
    pieces = ["/* Recovered from " + sha256(raw).hexdigest() + ". */"]
    pieces += [f"#define {k} {v}" for k, v in values.items()]
    if text:
        pieces.append("static const unsigned char needle[] = {" + ", ".join(map(str, text)) + "};")
    files = [] if kind == "gate" else ["runtime"]
    if kind in ("find", "sort", "http"):
        files.append("lines")
    files.append(kind)
    pieces += [(HERE/"source"/(part+".inc")).read_text().strip() for part in files]
    body = "\n".join(pieces)+"\n"
    if kind == "gate":
        program = ",\n".join("    {0x%02x, %d, %d, 0x%08xu}" % row
                              for row in iter_unpack("<HBBI", raw))
        body = body.replace("/* ADMISSION PROGRAM */", program)
    return body.encode()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("--source", type=Path, help="write a new, self-contained C file")
    args = cli.parse_args()
    with args.file.open("rb") as f:
        raw = f.read(4609)
    try:
        kind, options, text = decode(raw)
    except ValueError as exc:
        cli.error(str(exc))
    if args.source:
        with args.source.open("xb") as f:
            f.write(source(raw))
    print(json.dumps({"kind": kind, "options": options, "literal": text.decode("ascii"),
                      "sha256": sha256(raw).hexdigest()}, indent=2))


if __name__ == "__main__":
    main()
