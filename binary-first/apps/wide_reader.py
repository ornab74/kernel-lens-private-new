"""Decode the second native runtime independently of the writers and the training set."""
from hashlib import sha256
from pathlib import Path
from struct import unpack_from

from language import command
import packed_reader
from pipe_source import MODES, operation, statement
from readback import RULES as FIRST, NOP, io_blocks

SOURCE = Path(__file__).resolve().parent/"source"
BASE = dict(find="edcd670b3fc06364e5c0c3ef5025fe3eaca1f10e4bd707ff77d911e450432f7c",
            sort="38bd1d1bd413b8b696016bf6bd292a25d513b470ac6a46e89ad8c02eefd4080f",
            http="a3f8283681423c0a310f53a1bf615f2258b98bced577c162bc1275b7cb12ef73",
            png="bc8c00731acccc6c75b40803d30f6509e210281ac799bd9baa28eceef87b0aed",
            pipe="d7bf5e61fb0fe6548785e144697a3736693c2863d4a969cf26d28c4c512d8c5b")

# Each logical option may appear in multiple instruction operands.
RULES = {
    "find": {
        "COUNT": [(1138, NOP, "e915000000"), (1178, "e9a0fdffff", NOP)],
        "INVERT": [(1133, "84", "85")],
        "NUL": [(825, "0a0a0a0a", "00000000"), (997, "0a", "00"), (1158, "0a", "00")],
        "FOLD": [(763, "e91d000000", NOP)],
        "LARGE_IO": io_blocks(903),
    },
    "sort": {
        "DESCENDING": [(i, "0000000000000080", "ffffffffffffff7f") for i in (1166, 1443)],
        "UNIQUE": [(1391, "e916000000", NOP)],
        "NUMBERED": [(1418, "e912000000", NOP)],
        "SKIP_BLANK": [(998, "d6fdffff", "cc000000")],
        "LARGE_IO": io_blocks(797),
    },
    "http": {
        "GROUP_CLASSES": [(1170, "e909000000", NOP)],
        "CSV": [(1359, "09", "2c")],
        "RANGES": [(1420, "e91c000000", NOP)],
        "SKIP_BAD": [(1354, "72fc", "faff")],
        "LARGE_IO": io_blocks(797),
    },
    "png": FIRST["png"],
}


def fixed(raw, k):
    data, values, text = bytearray(raw), {}, b""
    if k == "find":
        n = raw[4096]
        text = bytes(raw[4097:4097+n])
        if not 1 <= n <= 63 or not all(32 <= b <= 126 for b in text):
            return None
        data[4096:4097+n] = bytes(n+1)
    for name, parts in RULES[k].items():
        for pos, a, b in parts:
            pair = (bytes.fromhex(a), bytes.fromhex(b))
            slot = slice(pos, pos+len(pair[0]))
            if data[slot] not in pair:
                return None
            choice = pair.index(data[slot])
            if choice != values.setdefault(name, choice):
                return None
            data[slot] = pair[0]
    if sha256(data).hexdigest() == BASE[k]:
        return k, values, text
    return None


def decode(raw):
    if len(raw) == 80:
        return packed_reader.decode(raw)
    if len(raw) != 4608:
        raise ValueError("unknown file size")
    for k in RULES:
        result = fixed(raw, k)
        if result:
            return result
    data = bytearray(raw)
    column = unpack_from("<I", data, 1474)[0]
    mode = unpack_from("<I", data, 1490)[0]
    if not (1 <= column <= 65535 and mode < 4):
        raise ValueError("unrecognized file")
    for offset, register in ((1472, 0xb9), (1488, 0xba)):
        if data[offset:offset+2] != bytes([65, register]) or data[offset+6] != 195:
            raise ValueError("missing stub")
        data[offset:offset+7] = bytes(7)
    pc, steps = 1536, []
    while data[pc:pc+2] != b"\xf8\xc3":
        if len(steps) >= 128:
            raise ValueError("unsupported sequence")
        step, pc = operation(data, pc)
        steps.append(step)
    data[1536:pc+2] = bytes(pc+2-1536)
    if not steps or sha256(data).hexdigest() != BASE["pipe"]:
        raise ValueError("unrecognized sequence runtime")
    return "pipe", (column, tuple(steps), MODES[mode]), b""


def request(raw):
    key, values, text = decode(raw)
    if key == "pipe":
        col, ops, out = values
        return " | ".join([f"column {col}", *(f"{w} {n}" for w, n in ops), out]).encode()
    return command(key, tuple(values.values()), text)


def source(raw):
    k, settings, text = decode(raw)
    if k == "gate":
        return packed_reader.source(raw)
    lines = [f"/* Recovered from {sha256(raw).hexdigest()}. */"]
    if k == "pipe":
        col, steps, out = settings
        lines += ["#define LARGE_IO 1", f"#define COLUMN {col}", f"#define OUTPUT {out.upper()}"]
    else:
        lines += [f"#define {name} {n}" for name, n in settings.items()]
        if text:
            lines.append("static const unsigned char needle[] = {" + ", ".join(map(str, text)) + "};")
    for part in (["runtime", "lines", k] if k != "png" else ["runtime", k]):
        lines.append((SOURCE/(part+".inc")).read_text().strip())
    body = "\n".join(lines)+"\n"
    if k == "pipe":
        body = body.replace("/* RECOVERED OPERATIONS */", "\n    ".join(statement(*s) for s in steps))
    return body.encode()
