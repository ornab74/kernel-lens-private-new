"""Independent executable contracts for the four Linux workers. No code generator."""
from binascii import crc32
import re
from struct import pack
from zlib import adler32


LIMIT = 1048576


class Bad(ValueError):
    pass


def records(raw, delim=b"\n"):
    if raw:
        rows = raw.split(delim)
        if rows[-1] == b"":
            rows.pop()
        yield from rows


def find(raw, bits, literal):
    count, invert, zero, fold, large = bits
    sep = b"\0" if zero else b"\n"
    pattern = literal.lower() if fold else literal
    n, output = 0, bytearray()
    for line in records(raw, sep):
        if len(line) > LIMIT:
            block = 65536 if large else 4096
            return 2, bytes(output[:len(output)//block*block])
        if (pattern in (line.lower() if fold else line)) != bool(invert):
            n += 1
            if not count:
                output.extend(line)
                output.extend(sep)
    return 0, f"{n}\n".encode() if count else bytes(output)


def digits(value):
    m = value.lstrip(b"0")
    if len(m) > 20:
        raise Bad
    return int(m or b"0")


def sort(raw, bits):
    reverse, unique, rank, skip, _ = bits
    numbers = []
    for row in records(raw):
        field = row.removesuffix(b"\r")
        if len(row) > LIMIT:
            raise Bad
        if not field and skip:
            continue
        if not re.fullmatch(rb"[+-]?[0-9]+", field):
            raise Bad
        value = digits(field.lstrip(b"+-")) * (-1 if field.startswith(b"-") else 1)
        if not -(1 << 63) <= value < (1 << 63):
            raise Bad
        numbers.append(value)
    if len(numbers) > 2097152:
        raise Bad
    keys = sorted(set(numbers) if unique else numbers, reverse=bool(reverse))
    return "".join((f"{i}\t" if rank else "")+f"{x}\n" for i, x in enumerate(keys, 1)).encode()


ACCESS = re.compile(rb'[^"]*"(?:[^"\\]|\\.)*" ([1-5][0-9]{2}) (-|[0-9]+)(?: .*)?', re.S)


def http(raw, bits):
    grouped, csv, ranges, tolerant, _ = bits
    groups = {}
    for row in records(raw):
        if len(row) > LIMIT:
            raise Bad
        m = ACCESS.fullmatch(row.removesuffix(b"\r"))
        try:
            if not m:
                raise Bad
            status, n = m.groups()
            value = 0 if n == b"-" else digits(n)
            if value > 0xffffffff:
                raise Bad
        except Bad:
            if tolerant:
                continue
            raise
        which = int(status[:1] if grouped else status)
        groups.setdefault(which, []).append(value)
    sep, out = ("," if csv else "\t"), []
    for k in sorted(groups):
        values = groups[k]
        total = sum(values)
        if total >= 1 << 64:
            raise Bad
        fields = [k, len(values), total]
        if ranges:
            fields.extend((min(values), max(values)))
        out.append(sep.join(map(str, fields))+"\n")
    return "".join(out).encode()


def png(raw, bits):
    import numpy as np
    gray, negative, mirror, flip, _ = bits
    space = rb'\s(?:\s|#[^\n]*\n)*'
    field = rb'([0-9]+)'
    m = re.match(rb'P6'+(space+field)*3+rb'\s', raw)
    if not m or len(raw) > 64*1024*1024:
        raise Bad
    w, h, mval = map(digits, m.groups())
    if not (1 <= w <= 8192 and 1 <= h <= 8192 and mval == 255 and len(raw)-m.end() == 3*w*h):
        raise Bad
    a = np.frombuffer(raw, dtype=np.uint8, offset=m.end()).reshape(h, w, 3)
    if flip:
        a = a[::-1]
    if mirror:
        a = a[:, ::-1]
    if negative:
        a = 255-a
    if gray:
        a = ((a.astype(np.int32) @ np.array([77, 150, 29]) + 128) // 256).astype(np.uint8)

    def chunk(t, b):
        return pack(">I", len(b)) + t+b + pack(">I", crc32(t+b))

    body = bytearray(b"\x78\x01")
    checksum = 1
    for y, row in enumerate(a):
        line = b"\0"+row.tobytes()
        checksum = adler32(line, checksum)
        body.extend(pack("<BHH", y == h-1, len(line), 65535-len(line))+line)
    body.extend(pack(">I", checksum))
    ihdr = pack(">IIBBBBB", w, h, 8, 0 if gray else 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", bytes(body)) + chunk(b"IEND", b"")


def expected(key, bits, raw, literal=b""):
    if key == "find":
        return find(raw, bits, literal)
    try:
        return 0, {"sort": sort, "http": http, "png": png}[key](raw, bits)
    except Bad:
        return 2, b""
