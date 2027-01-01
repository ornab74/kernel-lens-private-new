"""Lay out a single fixed x86-64 Linux neural grayscale writer from literal machine bytes."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from struct import pack, pack_into

import numpy as np

import bits
import causal
from pixels import DOMAIN, OPS, require
from proof import write_new
import raster


BASE, ENTRY, CONST, WORK = 0x400000, 512, 0x401000, 0x800000
CURRENT, TARGET, GRID = WORK, WORK+0x100, WORK+0x400
FEATURES, HIDDEN, CODE, BASELINE = [WORK+n for n in (0x1000, 0x3000, 0x4000, 0x5000)]
OUTPUT = WORK+0x7000
SLOTS = raster.SLOT+2
WIDTH = 544
PROGRAM = Path(__file__).with_name("proof-brain")


def constants():
    (encoder, layer), metadata = causal.load()
    require(metadata["code"] == causal.provenance() and causal.WIDTH == WIDTH, "changed model")
    w, b, v, c = encoder
    mean, scale, dense, carry, bias, out, final = layer
    region, index = bytearray(), {}

    def add(key, raw):
        region.extend(bytes((-len(region)) % 64))
        index[key] = CONST+len(region)
        region.extend(raw)

    f32 = lambda x: x.astype("<f4").tobytes()
    f64 = lambda x: x.astype("<f8").tobytes()
    values = np.arange(256, dtype=np.float32)
    delta = np.arange(-255, 256, dtype=np.float32)
    add("levels", f64((values-127.5)/127.5))
    add("steps", f64(np.sign(delta)*np.sqrt(abs(delta))*.5))
    add("numbers", pack("<dddddd", 0., 1., 4., -1., .0000005, 1.))
    add("current", DOMAIN)
    add("prefix", raster.scalar(())[:-1])
    words = bytearray()
    for i, op in enumerate(OPS):
        words.extend(bits.WORDS[i]+pack("<Q", len(op.code))+op.response)
    add("words", words)
    add("first", f32(w)+f32(b))
    add("second", f32(v)+f32(c))
    add("mean", f64(mean))
    add("scale", f64(scale))
    add("base", f32(dense)+f32(bias))
    add("out", f32(out.T))
    add("final", f64(final))
    add("carry", f32(carry))
    require(len(words) == 30*272 and len(region)+CONST < WORK and
            len(raster.scalar(())[:-1]) == SLOTS == 514, "inconsistent constants")
    return bytes(region), index


def header(size, data_size):
    require(ENTRY < size < 4096, "entry exceeds its read-only code page")
    regions = [
        (1, 5, 0, BASE, size, size, 4096),
        (1, 4, 4096, CONST, data_size, data_size, 4096),
        (1, 6, 0, WORK, 0, 0x8000, 4096),
        (0x6474e551, 6, 0, 0, 0, 0, 16),
    ]
    file_header = pack("<16sHHIQQQIHHHHHH", b"\x7fELF\x02\x01\x01", 2, 62, 1, BASE+ENTRY, 64, 0,
                       0, 64, 56, len(regions), 0, 0, 0)
    table = b"".join(pack("<IIQQQQQQ", tag, flags, offset, va, va, n, total, align)
                     for tag, flags, offset, va, n, total, align in regions)
    return (file_header+table).ljust(ENTRY, b"\0")


def machine(ro):
    """Fixed numerical graph. Only positions and addresses depend on the layout."""
    code, locations, jumps = bytearray(), {}, []

    def block(label, *chunks):
        require(label not in locations, "repeated position")
        locations[label] = len(code)
        for raw in chunks:
            if isinstance(raw, tuple):
                opcode, destination = raw
                code.extend(bytes.fromhex(opcode))
                jumps.append((len(code), destination))
                code.extend(bytes(4))
            elif isinstance(raw, str):
                code.extend(bytes.fromhex(raw))
            else:
                code.extend(pack("<I", raw))

    # One 256-byte request followed by EOF. The spare byte distinguishes an oversize request.
    block("start", "be", TARGET, "ba", 257)
    block("read", "31c0 31ff 0f05 4885c0", ("0f88", "error"), ("0f84", "eof"),
          "4801c6 4829c2", ("0f85", "read"), ("e9", "error"))
    block("eof", "83fa01", ("0f85", "error"),
          "be", ro["current"], "bf", CURRENT, "b9", 256, "f3a4",
          "be", ro["prefix"], "bf", OUTPUT, "b9", SLOTS, "f3a4",
          "41bd", OUTPUT+SLOTS, "4531e4")

    # R12D holds the step number, R13 points to the next output byte.
    # Construct a grid indexed by current intensity. -1 means unobserved.
    block("next", "bf", GRID, "b9", 256, "b8ffffffff f3ab 31c9")
    block("map", "0fb681", CURRENT, "0fb691", TARGET, "8b3485", GRID,
          "83feff", ("0f84", "place"), "39d6", ("0f85", "reject"))
    block("place", "891485", GRID, "ffc1 81f900010000", ("0f85", "map"), "31c9")
    block("first-known", "8b148d", GRID, "83faff", ("0f85", "begin"),
          "ffc1", ("e9", "first-known"))
    block("begin", "31c9")
    block("fill", "8b048d", GRID, "31f6 83f8ff 400f95c6 0f44c2",
          "f20f1004f5", ro["numbers"], "f20f1104cd", FEATURES+4096,
          "f20f1004c5", ro["levels"], "f20f1104cd", FEATURES,
          "89c6 29d6 81c6ff000000 89c2",
          "f20f1004f5", ro["steps"], "f20f1104cd", FEATURES+2048,
          "ffc1 81f900010000", ("0f85", "fill"),
          "660fefc0 660f290425", FEATURES+6144, "660f290425", FEATURES+6160,
          "f20f100425", ro["numbers"]+16, "f2420f1104e5", FEATURES+6144)

    # Input, weights with appended bias, output, row count, number of output pairs.
    block("encode", "bf", FEATURES, "be", ro["first"], "ba", HIDDEN, "b9", 772,
          "41b8", 112, ("e8", "dense"), ("e8", "relu"),
          "bf", HIDDEN, "be", ro["second"], "ba", CODE, "b9", 224,
          "41b8", 80, ("e8", "dense"), ("e8", "relu"), "31c9")
    block("standardize", "660f2881", CODE, "660f5c81", ro["mean"],
          "660f5e81", ro["scale"], "660f2981", CODE,
          "83c110 81f9", 160*8, ("0f85", "standardize"),
          "bf", CODE, "be", ro["base"], "ba", BASELINE, "b9", 160,
          "41b8", WIDTH//2, ("e8", "dense"))

    # For each bit accumulate two dot products, add bias, then update only the
    # masked future activations. R14 holds the generated bits. No vocabulary reads.
    block("decode", "be", ro["out"], "bf", ro["carry"], "4531f6 4531ff 660fefdb")
    block("bit", "31c9 660fefc0")
    block("dot", "660f2889", BASELINE, "660f5fcb 0f5a16 660f59ca 660f58c1",
          "4883c608 83c110 81f9", WIDTH*8, ("0f85", "dot"),
          "660f28c8 660f15c9 f20f58c1 f2420f5804fd", ro["final"],
          "31c0 660f2f0425", ro["numbers"]+32, "0f97c0",
          "4d01f6 4909c6 660fefc9 85c0", ("0f84", "negative"),
          "f20f100c25", ro["numbers"]+8, ("e9", "feedback"))
    block("negative", "f20f100c25", ro["numbers"]+24)
    block("feedback", "660f14c9 31c9")
    block("carry", "0f5a07 660f59c1 660f5881", BASELINE, "660f2981", BASELINE,
          "4883c708 83c110 81f9", WIDTH*8, ("0f85", "carry"),
          "41ffc7 4183ff40", ("0f85", "bit"),
          "490fce 4d85f6", ("0f84", "verify"), "be", ro["words"], "b9", 30)

    # Reject any unknown pattern. Copy exactly the predicted bits. Advance
    # the intermediate function using the approved word's independent table.
    block("match", "4c3936", ("0f84", "accept"), "4881c6", 272, "ffc9",
          ("0f85", "match"), ("e9", "reject"))
    block("accept", "4d897500 4c036e08 31c9")
    block("advance", "0fb681", CURRENT, "8a440610 8881", CURRENT,
          "ffc1 81f900010000", ("0f85", "advance"),
          "41ffc4 4183fc04", ("0f85", "next"))
    block("verify", "be", TARGET, "bf", CURRENT, "b9", 256, "f3a6", ("0f85", "reject"),
          "41c64500c3 498d5501 4881ea", OUTPUT,
          "48891425", OUTPUT+96, "48891425", OUTPUT+104, "be", OUTPUT)
    block("write", "b801000000 bf01000000 0f05 4885c0", ("0f8e", "error"),
          "4801c6 4829c2", ("0f85", "write"), "31ff", ("e9", "exit"))
    block("reject", "bf02000000", ("e9", "exit"))
    block("error", "bf01000000")
    block("exit", "b83c000000 0f05")

    # Densely connected layers. All destinations and their lengths are fixed.
    # Weights are adjacent float32 pairs, activations and sums use float64.
    block("dense", "660fefc0 4989d1 4489c0")
    block("clear", "66410f2901 4983c110 ffc8", ("0f85", "clear"))
    block("row", "f20f1007 660f14c0 4883c708 4989d1 4489c0")
    block("accumulate", "0f5a0e 660f59c8 66410f5809 66410f2909",
          "4883c608 4983c110 ffc8", ("0f85", "accumulate"),
          "ffc9", ("0f85", "row"), "4989d1 4489c0")
    block("bias", "0f5a06 66410f5801 66410f2901 4883c608 4983c110 ffc8",
          ("0f85", "bias"), "c3")
    block("relu", "660fefc9 4489c0")
    block("clip", "660f2802 660f5fc1 660f2902 4883c210 ffc8", ("0f85", "clip"), "c3")
    for offset, destination in jumps:
        pack_into("<i", code, offset, locations[destination]-offset-4)
    return bytes(code)


def build():
    data, locations = constants()
    code = machine(locations)
    return (header(ENTRY+len(code), len(data))+code).ljust(4096, b"\0")+data


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=PROGRAM)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    image = build()
    if args.verify:
        require(args.out.read_bytes() == image, "different native model")
    else:
        write_new(args.out, image, executable=True)
    print(args.out, len(image), sha256(image).hexdigest())
