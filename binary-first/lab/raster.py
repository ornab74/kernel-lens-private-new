"""Linux x86-64 grayscale filters. Only closed scalar and SSE2 operations are accepted."""

from struct import pack

from pixels import DOMAIN, OPS, native, parse, require, table


BASE, ENTRY, SLOT, SIMD, MASKS, DATA = 0x400000, 256, 512, 768, 1024, 4096

# A hand-encoded System V host loop. A private 4 KiB stack buffer accepts raw
# bytes from stdin. R12 holds the read count, R13 the current position and
# R14 the whole-vector limit. A short write resumes where the last write ended.
# The only Linux calls here are read, write and exit. Errors yield status 1.
SCALAR = bytes.fromhex("""
  4881ec00100000
  31ff 31c0 4889e6 ba00100000 0f05 4885c0 743f 7841
  4989c4 4531ed
  420fb63c2c e8d4000000 4288042c 49ffc5 4d39e5 72ea
  4c89e2 4889e6
  b801000000 bf01000000 0f05 4885c0 7e0e 4801c6 4829c2 75e7 ebae
  31ff eb05 bf01000000 b83c000000 0f05
""")
VECTOR = bytes.fromhex("""
  4881ec00100000
  31ff 31c0 4889e6 ba00100000 0f05 4885c0 745f 7861
  4989c4 4531ed 4d89e6 4983e6f0 7417
  4a8d3c2c e8cc010000 4983c510 4d39f5 72ee 4d39e5 7416
  420fb63c2c e8b4000000 4288042c 49ffc5 4d39e5 72ea
  4c89e2 4889e6
  b801000000 bf01000000 0f05 4885c0 7e0e 4801c6 4829c2 75e7 eb8e
  31ff eb05 bf01000000 b83c000000 0f05
""")
# The table form reads a byte at the zero-extended pixel index on a separate
# read-only, non-executable page. Users supply only the 256 data bytes.
LOOKUP = bytes.fromhex("0fb6043d00104000 c3")
require((len(SCALAR), len(VECTOR)) == (105, 137), "changed entry offsets")


def header(n, ro=0):
    require(ENTRY < n <= DATA and 0 <= ro <= 8192, "invalid segment size")
    ph = [(1, 5, 0, BASE, n, DATA)]
    if ro:
        ph.append((1, 4, DATA, BASE+DATA, ro, DATA))
    ph.append((0x6474e551, 6, 0, 0, 0, 16))
    h = pack("<16sHHIQQQIHHHHHH", b"\x7fELF\x02\x01\x01", 2, 62, 1, BASE+ENTRY, 64, 0,
             0, 64, 56, len(ph), 0, 0, 0)
    records = b"".join(pack("<IIQQQQQQ", tag, perm, offset, address, address, size, size, align)
                       for tag, perm, offset, address, size, align in ph)
    return (h+records).ljust(ENTRY, b"\0")


def stub(vector=False):
    return (VECTOR if vector else SCALAR).ljust(SLOT-ENTRY, b"\0")


def scalar(seq):
    code = b"\x89\xf8"+native(seq)+b"\xc3"
    return header(SLOT+len(code))+stub()+code


def lookup(values):
    require(type(values) is bytes and len(values) == 256, "need exactly 256 pixel outputs")
    return TABLE_PREFIX+values


TABLE_PREFIX = (header(SLOT+len(LOOKUP), 256)+stub()+LOOKUP).ljust(DATA, b"\0")


def vector(seq):
    """Sixteen pixels per step. A scalar tail handles every nonmultiple of 16."""
    scalar_body = b"\x89\xf8"+native(seq)+b"\xc3"
    lanes = bytearray.fromhex("f30f6f07")  # Unaligned 16-byte load.
    pool = {}

    def mask(op, byte):
        location = pool.setdefault(byte, MASKS+len(pool)*16)
        code = {"and": 0xdb, "or": 0xeb, "xor": 0xef, "add": 0xdc, "sub": 0xd8}[op]
        lanes.extend(bytes((0x66, 0x0f, code, 0x05))+pack("<i", location-SIMD-len(lanes)-8))

    for i in seq:
        kind, *args = OPS[i].lane
        if kind == "double":
            lanes.extend(bytes.fromhex("660fdcc0"))
        elif kind == "half":
            # Clear the low bit of each byte before a word shift to prevent lane spill.
            mask("and", 254)
            lanes.extend(bytes.fromhex("660f71d001"))
        else:
            mask(kind, args[0])
    lanes.extend(bytes.fromhex("f30f7f07 c3"))
    constants = b"".join(bytes([byte])*16 for byte in pool)
    n = MASKS+len(constants)
    image = (header(n)+stub(True)+scalar_body).ljust(SIMD, b"\0")+lanes
    return image.ljust(MASKS, b"\0")+constants


def lift(image):
    """Return the recognized backend, native instruction tokens and full pixel response."""
    require(type(image) is bytes and len(image) <= DATA+256, "unrecognized image size")
    if image.startswith(TABLE_PREFIX):
        values = image[DATA:]
        require(lookup(values) == image, "noncanonical lookup")
        return "lookup", None, values
    stop = image.index(0xc3, SLOT+2, SLOT+35)
    seq = parse(image[SLOT+2:stop])
    for backend in (scalar, vector):
        if backend(seq) == image:
            return backend.__name__, seq, table(seq)
    raise ValueError("Image does not match the pixel vocabulary")


def c_source(image):
    """Lift only fully recognized programs into readable freestanding C."""
    _, seq, values = lift(image)
    lines = ["unsigned char pixel(unsigned char x)", "{"]
    if seq is None:
        lines.append("    static const unsigned char curve[256] = {")
        lines.extend("        "+", ".join(map(str, values[i:i+16]))+"," for i in range(0, 256, 16))
        lines.extend(["    };", "    return curve[x];"])
    else:
        lines.extend("    x = "+OPS[i].expression+";" for i in seq)
        lines.append("    return x;")
    return "\n".join(lines+["}", ""])
