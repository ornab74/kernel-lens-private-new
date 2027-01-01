"""Static certification of the exact set accepted by a ten-instruction classic BPF filter."""
from hashlib import sha256
from pathlib import Path
from struct import iter_unpack

COLUMNS = ("VERSION_TWO", "WIDE", "HIGH", "MANY_DEVICES", "MORE_EVENTS")


def certify(raw):
    if len(raw) != 80:
        raise ValueError("policy length")
    rows = list(iter_unpack("<HBBI", raw))
    length, lo, hi, mask = (rows[i][3] for i in (1, 3, 4, 7))
    # The only accepted path is the fallthrough to row 8. Every failed
    # check goes directly to row 9. Require all operand and jump fields.
    if rows != [
        (128, 0, 0, 0), (21, 0, 7, length),
        (32, 0, 0, 0), (53, 0, 5, lo), (37, 4, 0, hi),
        (32, 0, 0, 4), (20, 0, 0, 65792), (69, 1, 0, mask),
        (6, 0, 0, 4294967295), (6, 0, 0, 0),
    ]:
        raise ValueError("policy flow")
    if length not in (32, 256) or hi not in (0x544b0107, 0x544b0207) or hi-lo not in (2, 5):
        raise ValueError("unrecognized first-word interval")
    # Independently enumerate all integers in each (short) allowed interval.
    version = (hi >> 8) & 255
    first = {int.from_bytes(b"TK"+bytes([version, severity]), "big")
             for severity in range(5 if hi-lo == 2 else 2, 8)}
    if first != set(range(lo, hi+1)):
        raise ValueError("incorrect first word")
    # Subtraction mod 2^32 is a bijection. Every unmasked bit is free,
    # so EXACTLY 2^(32-popcount(mask)) preimages pass the second test.
    # For each possible schema of that size check inclusion of every
    # contract value. Inclusion and equal cardinality imply set equality,
    # even for input words that borrow between adjacent fields.
    count = 1 << (32-mask.bit_count())
    matches = []
    for d in (16, 64):
        for e in (8, 32):
            if d*e != count:
                continue
            ok = all(not (((int.from_bytes(device.to_bytes(2, "big")+bytes([event, 0]), "big")
                            - 65792) & 0xffffffff) & mask)
                     for device in range(1, d+1) for event in range(1, e+1))
            if ok:
                matches.append((d, e))
    if len(matches) != 1:
        raise ValueError("unrecognized accepted set")
    devices, events = matches[0]
    bits = (version-1, int(length == 256), int(hi-lo == 2), int(devices == 64), int(events == 32))
    return dict(zip(COLUMNS, bits)), len(first)*count


def decode(raw):
    fields, _ = certify(raw)
    return "gate", fields, b""


def source(raw):
    values, _ = certify(raw)
    lines = [f"/* Recovered from {sha256(raw).hexdigest()}. */"]
    lines += [f"#define {k} {v}" for k, v in values.items()]
    body = (Path(__file__).resolve().parent/"source/gate.inc").read_text().strip()
    entries = ",\n".join("    {0x%02x, %d, %d, 0x%08xu}" % r for r in iter_unpack("<HBBI", raw))
    lines.append(body.replace("/* ADMISSION PROGRAM */", entries))
    return ("\n".join(lines)+"\n").encode()
