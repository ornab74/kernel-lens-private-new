"""Static readback for the six table modes. No training code, prompts or execution."""
from hashlib import sha256
from pathlib import Path
from struct import unpack_from

from pipe_source import operation, statement

HERE = Path(__file__).resolve().parent
SOURCES = HERE.parent/"source"
MODES = ("values", "annotate", "count", "sum", "stats", "histogram")
BASE = "3b1fa1a92c8e54bccb6071ae79cfc875a279f3760dc909e8be0a73c1a35e5929"


def decode(raw):
    if len(raw) != 4608:
        raise ValueError("incorrect table image size")
    fixed = bytearray(raw)
    for offset, op in ((1472, 185), (1488, 186)):
        if raw[offset:offset+2] != bytes([65, op]) or raw[offset+6] != 195:
            raise ValueError("unrecognized table stub")
        fixed[offset:offset+7] = bytes(7)
    col, mode = (unpack_from("<I", raw, p)[0] for p in (1474, 1490))
    if not 1 <= col <= 65535 or mode >= len(MODES):
        raise ValueError("unknown table operation")
    pc, steps = 1536, []
    while raw[pc:pc+2] != b"\xf8\xc3":
        if len(steps) >= 128:
            raise ValueError("too many operations")
        step, pc = operation(raw, pc)
        steps.append(step)
    fixed[1536:pc+2] = bytes(pc+2-1536)
    if not steps or sha256(fixed).hexdigest() != BASE:
        raise ValueError("unknown table runtime, policy or metadata")
    return col, tuple(steps), MODES[mode]


def request(raw):
    col, steps, mode = decode(raw)
    return " | ".join([f"column {col}", *(f"{op} {n}" for op, n in steps), mode]).encode()


def source(raw):
    col, steps, mode = decode(raw)
    parts = [f"/* Recovered from {sha256(raw).hexdigest()}. */", "#define LARGE_IO 1",
             f"#define COLUMN {col}", f"#define OUTPUT {mode.upper()}"]
    paths = [SOURCES/"runtime.inc", SOURCES/"lines.inc",
             HERE/"aggregate.inc" if mode in MODES[4:] else SOURCES/"pipe.inc"]
    parts += [p.read_text().strip() for p in paths]
    body = "\n".join(parts)+"\n"
    return body.replace("/* RECOVERED OPERATIONS */", "\n    ".join(statement(*s) for s in steps)).encode()
