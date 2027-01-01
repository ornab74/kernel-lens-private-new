"""One fixed x86-64 machine that joins arithmetic fragments using a small semantic index."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from struct import pack, pack_into

from backward import index
from brain import CONST, ENTRY, WORK, header
from pixels import native, require
from proof import write_new
import raster


PROGRAM = Path(__file__).with_name("proof-join")
PROBES = bytes([0, 64, 117, 192, 255])
ROWS, STRIDE = 637, 288
WIDTH = 2*(257+ROWS)
DEST = WORK+4096
PREFIX = CONST+4096
POSITIONS = PREFIX+576
CAT = POSITIONS+64
BUCKETS = CAT+ROWS*STRIDE


def constants():
    prefix = raster.scalar(())[:-1]
    require(len(prefix) == 514 and len(raster.TABLE_PREFIX) == 4096, "wrong template")
    data = bytearray(raster.TABLE_PREFIX+prefix.ljust(576, b"\0")+PROBES.ljust(64, b"\0"))
    db = index()
    require(len(db.curves) == ROWS, "unexpected vocabulary")
    for y, seq in zip(db.curves, db.code, strict=True):
        raw = native(seq)
        require(len(raw) <= 16, "oversized arithmetic")
        data.extend(y+pack("<Q", len(raw))+raw.ljust(24, b"\0"))
    require(len(data)+CONST == BUCKETS, "incorrect catalogue size")
    for u in range(256):
        groups = [[] for _ in range(256)]
        for i, curve in enumerate(db.curves):
            groups[curve[u]].append(i)
        order, bounds = [], [0]
        for ids in groups:
            order.extend(ids)
            bounds.append(len(order))
        data.extend(pack("<257H637H", *bounds, *order))
    require(len(data)+CONST == BUCKETS+WIDTH*256 < WORK, "incorrect inverse index")
    return bytes(data)


def instructions():
    """Literal encodings for an exact five-probe join. Every jump is internal."""
    code, at, references = bytearray(), {}, []

    def block(label, *items):
        require(label not in at, "duplicate label")
        at[label] = len(code)
        for part in items:
            if isinstance(part, str):
                code.extend(bytes.fromhex(part))
            elif isinstance(part, tuple):
                op, to = part
                code.extend(bytes.fromhex(op))
                references.append((len(code), to))
                code.extend(bytes(4))
            else:
                code.extend(pack("<I", part))

    block("entry", "be", WORK, "ba", 257)
    block("read", "31ff 31c0 0f05 4885c0", ("0f88", "error"), ("0f84", "start"),
          "4801c6 4829c2", ("0f85", "read"), ("e9", "error"))
    block("start", "83fa01", ("0f85", "error"), "41bc", CAT, "41bd", WORK)

    # R12 prefix, R13 target, R14 first candidate ID, R15D bucket size.
    block("prefix", "41b8", POSITIONS, "41b9", len(PROBES), "41bf", ROWS+1)
    block("probe", "410fb608 410fb6040c 69c0", WIDTH, "410fb6540d00 488db450", BUCKETS,
          "0fb70e 0fb75602 29ca", ("0f84", "next"),
          "4439fa", ("0f83", "advance"), "4189d7 4c8db448", BUCKETS+514)
    block("advance", "41ffc0 41ffc9", ("0f85", "probe"))

    # The suffix is one of 637 immutable tables. Input bytes cannot supply instructions.
    block("candidate", "410fb706 69c0", STRIDE, "4c8d98", CAT, "31c9")
    block("compare", "410fb6040c 418a0403 413a440d00", ("0f85", "different"),
          "ffc1 81f9", 256, ("0f85", "compare"), ("e9", "joined"))
    block("different", "4983c602 41ffcf", ("0f85", "candidate"))
    block("next", "4981c4", STRIDE, "4181fc", BUCKETS, ("0f85", "prefix"))

    # Unreachable in this arithmetic grammar. The 256 request bytes go only to RO data.
    block("lookup", "be", CONST, "bf", DEST, "b9", 4096, "f3a4",
          "be", WORK, "b9", 256, "f3a4 ba", 4352, ("e9", "send"))
    # Both lengths and both bodies come from the sealed two-fragment dictionary.
    block("joined", "be", PREFIX, "bf", DEST, "b9", 514, "f3a4",
          "418b8c24", 256, "498db424", 264, "f3a4",
          "418b8b", 256, "498db3", 264, "f3a4 b0c3 aa",
          "4889fa 4881ea", DEST, "48891425", DEST+96, "48891425", DEST+104)
    block("send", "be", DEST)
    block("write", "b801000000 bf01000000 0f05 4885c0", ("0f8e", "error"),
          "4801c6 4829c2", ("0f85", "write"), "31ff", ("e9", "exit"))
    block("error", "bf01000000")
    block("exit", "b83c000000 0f05")
    for start, label in references:
        pack_into("<i", code, start, at[label]-start-4)
    return bytes(code)


def build():
    data, code = constants(), instructions()
    return (header(ENTRY+len(code), len(data))+code).ljust(4096, b"\0")+data


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=PROGRAM)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    image = build()
    if args.verify:
        require(args.out.read_bytes() == image, "different join program")
    else:
        write_new(args.out, image, executable=True)
    print(args.out, len(image), sha256(image).hexdigest())
