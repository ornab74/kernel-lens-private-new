"""Build a read-only arithmetic checker for Proof's numbered grayscale archives.

This file deliberately imports no writer, model, interpreter or code generator.
It defines one fixed Linux x86-64 program and an independent acceptance grammar.
"""

from argparse import ArgumentParser
from hashlib import sha256
import os
from pathlib import Path
from struct import pack


HERE = Path(__file__).resolve().parent
CHECK = HERE/"proof-check"
ITEM, COUNT = 1536, 256
MAX = (256+ITEM)*COUNT+1024
BASE, ENTRY, DATA, INPUT = 0x400000, 512, 0x401000, 0x800000
FRAME = INPUT+MAX+64
CURVE = FRAME+ITEM
NAMES = DATA+ITEM+256
LENGTHS = NAMES+COUNT*8
SUMS = LENGTHS+(869-777+1)*8
CLAMP = SUMS+56*8
FIXED = CLAMP+768
ROWS = FIXED+768
LEVELS = bytes(range(256))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def frame():
    # File header, fixed stream loop and initial load instructions. Both sizes
    # at offsets 96 and 104 are filled only after decoding every operation.
    image = bytearray(1024)
    image[:64] = bytes.fromhex("""
        7f454c46020101000000000000000000 02003e00010000000001400000000000
        40000000000000000000000000000000 00000000400038000200000000000000
    """)
    image[64:128] = bytes.fromhex("""
        01000000050000000000000000000000 00004000000000000000400000000000
        00000000000000000000000000000000 001000000000000051e5746406000000
    """)
    image[168] = 16
    image[256:393] = bytes.fromhex("""
        4881ec0010000031ff31c04889e6ba001000000f054885c0745f78614989c445
        31ed4d89e64983e6f074174a8d3c2ce8cc0100004983c5104d39f572ee4d39e5
        7416420fb63c2ce8b40000004288042c49ffc54d39e572ea4c89e24889e6b801
        000000bf010000000f054885c07e0e4801c64829c275e7eb8e31ffeb05bf0100
        0000b83c0000000f05
    """)
    image[512:514] = bytes.fromhex("89f8")
    image[768:772] = bytes.fromhex("f30f6f07")
    header = bytearray(512)
    header[:10] = b"filter-000"
    header[100:107] = b"0000700"
    for index, width in ((108,7), (116,7), (124,11), (136,11)):
        header[index:index+width] = b"0"*width
    header[148:157] = b"        0"
    header[257:265] = b"ustar\x0000"
    require(len(image) == 1024 and len(header) == 512, "incorrect member")
    return bytes(header+image)


def rules():
    # The one variable operation shared by every packed word is an immediate
    # copied four times. There is no learned vocabulary in this recognizer.
    def splat(k):
        return "b8"+("%02x" % k)*4+"660f6ec8660f70c900"

    yield "f6d0", "660f76c9660fefc1", FIXED
    yield "00c019d208d0", "660fdcc0", FIXED+256
    yield "d0e8", splat(254)+"660fdbc1660f71d001", FIXED+512
    for n in range(1,256):
        yield "04%02x19d208d0" % n, splat(n)+"660fdcc1", CLAMP+255+n
    for n in range(1,256):
        yield "2c%02x19d2f6d220d0" % n, splat(n)+"660fd8c1", CLAMP+255-n


def constants():
    proto = frame()
    buf = bytearray(proto+LEVELS)
    # The header checksum is separable into a constant, a name digit sum
    # and a length digit sum. The count and size bounds cap the delta at 55.
    def entry(text):
        return pack("<4sI", text.encode("ascii"), sum(map(int, text)))

    require(DATA+len(buf) == NAMES, "name offset")
    for i in range(1,257):
        buf += entry(f"{i:03}")
    require(DATA+len(buf) == LENGTHS, "length offset")
    for n in range(777,870):
        buf += entry(f"{n:04o}")
    require(DATA+len(buf) == SUMS, "checksum offset")
    for extra in range(56):
        buf += f"{sum(proto[:512])+extra:06o}\0 ".encode("ascii")
    # A single clamped ramp represents all 510 add/subtract curves.
    require(DATA+len(buf) == CLAMP, "ramp offset")
    buf += bytes(255)+LEVELS+b"\xff"*257
    require(DATA+len(buf) == FIXED, "fixed maps")
    buf += LEVELS[::-1]+LEVELS[::2]+b"\xff"*128+bytes(x >> 1 for x in LEVELS)
    require(DATA+len(buf) == ROWS, "rule offset")
    for scalar,packed,curve in rules():
        a,b = bytes.fromhex(scalar), bytes.fromhex(packed)
        require(len(a) <= 8 and len(b) <= 23 and CLAMP <= curve <= ROWS-256, "bad rule")
        buf += pack("<BB2x8s24sI24x", len(a),len(b),a,b,curve)
    require(DATA+len(buf) == ROWS+513*64 < INPUT, "rule count")
    return bytes(buf)


def instructions():
    data, labels, refs = bytearray(), {}, []

    def group(label,*items):
        require(label not in labels, "duplicate group")
        labels[label] = len(data)
        for item in items:
            if type(item) is int:
                data.extend(pack("<I",item))
            elif type(item) is str:
                data.extend(bytes.fromhex(item))
            else:
                op, destination = item
                data.extend(bytes.fromhex(op))
                refs.append((len(data),destination))
                data.extend(bytes(4))

    # The only system calls are read(0, ...) and exit. Reject oversize input
    # before decoding. Derive the count from the exact length, not the header.
    group("entry", "be",INPUT,"ba",MAX+1)
    group("read", "31c0 31ff 0f05 4885c0",("0f88","io"),("0f84","length"),
          "01c6 29c2",("0f85","read"),("e9","no"))
    group("length", "89f0 2d",INPUT+1024,("0f82","no"),"31d2 b9",ITEM+256,
          "f7f1 85d2",("0f85","no"),"85c0",("0f84","no"),"3d",COUNT,("0f87","no"))
    # R12 = input curve, R13 = archive record, R14D = total, R15D = index.
    group("open", "4189c6 4531ff 41bc",INPUT,"c1e008 05",INPUT,"4189c5")
    group("next", "be",DATA,"bf",FRAME,"b9",(ITEM+256)//8,"f348a5",
          "bd",1026,"41b8",1284,"4531c9")

    # EBP and R8D track scalar and packed offsets within one member.
    # Read only a tag and an optional argument here. The final bytewise
    # comparison also checks every other byte of both instruction sequences.
    group("op", "410fb6542d00 80fac3",("0f84","finish"),"41ffc1 4183f904",("0f87","no"),
          "31c0 80faf6",("0f84","rule"),"ffc0 84d2",("0f84","rule"),
          "ffc0 80fad0",("0f84","rule"),"80fa04",("0f84","number"),
          "80fa2c",("0f85","no"),"05",255)
    group("number", "410fb6542d01 85d2",("0f84","no"),"01d0")
    # Row indices 0..2, 3..257 and 258..512. All addresses here are
    # bounded by these indices and the four-operation limit.
    group("rule", "c1e006 8d98",ROWS,
          "0fb60b 488d7304 8dbd",FRAME,"f3a4 89fd 81ed",FRAME,
          "0fb64b01 488d730c 418db8",FRAME,"f3a4 4189f8 4181e8",FRAME)
    # Compose all 256 brightness values. CL wraps exactly once per rule.
    group("apply", "8b7324","31c9")
    group("pixel", "0fb681",CURVE,"8a0406 8881",CURVE,"fec1",("0f85","pixel"),("e9","op"))

    group("finish", "4585c9",("0f84","no"),"c685",FRAME,"c3",
          "41c780",FRAME,"f30f7f07 41c680",FRAME+4,"c3 4489c0 2d",512-5,
          "890425",FRAME+608,"890425",FRAME+616,"2d",777)
    # Fill the final four octal digits and all three numeric name digits.
    group("header", "8b0cc5",LENGTHS,"890c25",FRAME+131,"8b14c5",LENGTHS+4,
          "428b0cfd",NAMES,"890c25",FRAME+7,"420314fd",NAMES+4,
          "488b04d5",SUMS,"48890425",FRAME+148)
    group("compare", "4c89ee bf",FRAME,"b9",ITEM//8,"f348a7",("0f85","no"),
          "4989f5 4c89e6 b9",32,"f348a7",("0f85","no"),"4989f4 41ffc7 4539f7",("0f82","next"))
    # Require both 512-byte end markers to be entirely zero.
    group("trailer", "4c89ef 31c0 b9",128,"f348af",("0f85","no"),"31ff",("e9","exit"))
    group("io", "bf01000000",("e9","exit"))
    group("no", "bf02000000")
    group("exit", "b83c000000 0f05")
    for i,destination in refs:
        data[i:i+4] = pack("<i",labels[destination]-i-4)
    return bytes(data)


def build():
    code, raw = instructions(), constants()
    n = ENTRY+len(code)
    require(n < 4096, "checker text overflow")
    segments = ((1,5,0,BASE,n,n,4096), (1,4,4096,DATA,len(raw),len(raw),4096),
                (1,6,0,INPUT,0,CURVE+256-INPUT,4096), (0x6474e551,6,0,0,0,0,16))
    file_header = pack("<16sHHIQQQIHHHHHH", b"\x7fELF\x02\x01\x01", 2,62,1,BASE+ENTRY,
                       64,0,0,64,56,4,0,0,0)
    records = b"".join(pack("<IIQQQQQQ",k,f,o,a,a,s,m,z) for k,f,o,a,s,m,z in segments)
    return ((file_header+records).ljust(ENTRY,b"\0")+code).ljust(4096,b"\0")+raw


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--save", type=Path)
    args = cli.parse_args()
    image = build()
    if args.save:
        with args.save.open("xb") as f:
            f.write(image)
            os.fchmod(f.fileno(),0o755)
    else:
        require(CHECK.read_bytes() == image, "native checker changed")
    print(len(image),len(instructions()),sha256(image).hexdigest())
