"""Emit and read back a closed Linux x86-64 stream transformation."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import pack, unpack_from
import sys

from machines import COPY, DROP, MAX_STATES, Machine, NAMES, compare, infer, require

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"lab"))
import raster  # noqa: E402


# R10D holds the state across reads. R13 and R14 are read and output offsets.
# The output never overtakes an unread input. A carry from step means DROP.
# Short writes advance the source and reduce the remaining count.
HOST = bytes.fromhex("""
  4881ec00100000 4531d2
  31ff 31c0 4889e6 ba00100000 0f05 4885c0 7850 744a
  4989c4 4531ed 4531f6
  420fb6042c e8ce000000 7207 42880434 49ffc6
  49ffc5 4d39e5 72e5 4d85f6 74c2
  4c89f2 4889e6 b801000000 bf01000000 0f05 4885c0
  7e0e 4801c6 4829c2 75e7 eba1
  31ff eb05 bf01000000 b83c000000 0f05
""")
require(len(HOST) == 121 and raster.SLOT-raster.ENTRY == 256, "changed offsets")
CHECK, SET, SKIP = bytes.fromhex("4183fa"), bytes.fromhex("41ba"), bytes.fromhex("f9c3")
KEEP = bytes.fromhex("f8c3")


def transition(last, state, action):
    require(0 <= last <= 255 and 0 <= state < MAX_STATES and DROP <= action <= COPY, "unsupported rule")
    finish = SKIP if action == DROP else KEEP if action == COPY else bytes((0xb0, action))+KEEP
    out = SET+pack("<I", state)+finish
    # Compare AL with the last inclusive value in this range. Skip the action if above.
    return bytes((0x3c, last, 0x77, len(out)))+out


def emit(machine):
    require(isinstance(machine, Machine), "expected a finite byte machine")
    groups = [b"".join(transition(*rule) for rule in row) for row in machine.intervals()]
    dispatch = bytearray()
    target = 10*len(groups)+len(SKIP)
    for i, group in enumerate(groups):
        dispatch.extend(CHECK+bytes([i, 0x0f, 0x84])+pack("<i", target-len(dispatch)-10))
        target += len(group)
    code = bytes(dispatch)+SKIP+b"".join(groups)
    require(len(code) <= 4096-raster.SLOT and len(code) == target, "state table exceeds code budget")
    return raster.header(raster.SLOT+len(code))+HOST.ljust(256, b"\0")+code


def decode(raw):
    """Accept only the exact canonical file, including every jump and constant."""
    require(type(raw) is bytes and raster.SLOT < len(raw) <= 4096, "unexpected image size")
    code = raw[raster.SLOT:]
    pos, destinations = 0, []
    while code.startswith(CHECK, pos):
        require(len(destinations) < MAX_STATES and pos+10 <= len(code), "dispatch bounds")
        require(code[pos+3:pos+6] == bytes([len(destinations), 0x0f, 0x84]), "dispatch shape")
        destinations.append(pos+10+unpack_from("<i", code, pos+6)[0])
        pos += 10
    require(destinations and code.startswith(SKIP, pos), "missing dispatch")
    pos += len(SKIP)
    rows = []
    for start in destinations:
        require(pos == start, "incorrect state destination")
        row = []
        while len(row) < 256:
            require(pos+12 <= len(code) and code[pos] == 0x3c and code[pos+2] == 0x77 and
                    code.startswith(SET, pos+4), "invalid rule")
            high, count = code[pos+1], code[pos+3]
            require(len(row) <= high and count in (8, 10) and pos+4+count <= len(code), "rule bounds")
            state = unpack_from("<I", code, pos+6)[0]
            end = pos+4+count
            tail = code[pos+10:end]
            if tail in (SKIP, KEEP):
                value = DROP if tail == SKIP else COPY
            else:
                require(len(tail) == 4 and tail[0] == 0xb0 and tail[2:] == KEEP, "invalid literal")
                value = tail[1]
            row.extend((state, x if value == COPY else value) for x in range(len(row), high+1))
            pos = end
        rows.append(tuple(row))
    machine = Machine(tuple(rows))
    require(pos == len(code) and emit(machine) == raw, "unrecognized executable")
    return machine


def source(raw):
    lines = ["/* Start at state 0. Return -1 to suppress an output byte. */",
             "int step(unsigned *state, unsigned char byte)", "{", "    switch (*state) {"]
    for i, row in enumerate(decode(raw).intervals()):
        lines.append(f"    case {i}:")
        for high, state, value in row:
            out = "byte" if value == COPY else str(value)
            if high < 255:
                lines.append(f"        if (byte <= {high}) {{ *state = {state}; return {out}; }}")
            else:
                lines.append(f"        *state = {state}; return {out};")
    return "\n".join(lines+["    default: return -1;", "    }", "}", ""])


def sealed(name):
    candidate, record = infer(name)
    raw = emit(candidate)
    recreated = decode(raw)
    require(recreated == candidate and compare(recreated.step, candidate.step)[0] is None,
            "failed round trip")
    return raw, record


def save(path, raw, executable=False):
    with path.open("xb") as dst:
        dst.write(raw)
        if executable:
            os.fchmod(dst.fileno(), 0o755)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--learn", choices=NAMES)
    mode.add_argument("--inspect", type=Path)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--source", type=Path)
    args = cli.parse_args()
    try:
        if args.inspect:
            require(not args.output, "inspection cannot output executable code")
            with args.inspect.open("rb") as file:
                blob = file.read(4097)
            machine = decode(blob)
            doc = {"states": len(machine.rows), "machine_sha256": machine.checksum()}
        else:
            blob, doc = sealed(args.learn)
        if args.output:
            save(args.output, blob, True)
        if args.source:
            save(args.source, source(blob).encode())
        print(json.dumps({**doc, "file_bytes": len(blob), "file_sha256": sha256(blob).hexdigest()}, indent=2))
    except (ValueError, OSError) as error:
        raise SystemExit(f"Invalid transformation. {error}")
