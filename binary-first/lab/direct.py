"""Twenty literal LLM-written x86-64 arithmetic bodies with independent pixel oracles."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import zlib

from pixels import DOMAIN, require
from proof import fragment_proposal, verify_process, write_new
import raster


HERE = Path(__file__).resolve().parent

# Hexadecimal is a transcription of bits. The Python expressions on the right
# are tests. They are never translated to instructions or used to choose code.
CASES = {
    "negative": ("f6d0", lambda x: 255-x),
    "half": ("d0e8", lambda x: x//2),
    "double": ("00c019d208d0", lambda x: min(255, 2*x)),
    "pale": ("d0e8046019d208d0", lambda x: 96+x//2),
    "lower": ("2c1819d2f6d220d0", lambda x: max(0, x-24)),
    "four-bands": ("24c0", lambda x: 64*(x//64)),
    "band-tops": ("24f00c0f", lambda x: (x//16+1)*16-1),
    "threshold": ("248000c019d208d0", lambda x: 255 if x >= 128 else 0),
    "threshold-80": ("043019d208d0248000c019d208d0", lambda x: 255*int(x >= 80)),
    "threshold-160": ("2c2019d2f6d220d0248000c019d208d0", lambda x: 255*int(x >= 160)),
    "negative-mask": ("248000c019d208d0f6d0", lambda x: 255 if x < 128 else 0),
    "cap-207": ("043019d208d02c3019d2f6d220d0", lambda x: min(x, 207)),
    "floor-32": ("2c2019d2f6d220d0042019d208d0", lambda x: max(x, 32)),
    "black-point": ("2c4019d2f6d220d000c019d208d0", lambda x: min(255, max(0, 2*x-128))),
    "pale-negative": ("d0e8f6d0", lambda x: 255-x//2),
    "midtones": ("d0e8044019d208d0", lambda x: 64+x//2),
    "quarter": ("d0e8d0e8", lambda x: x//4),
    "fourfold": ("00c019d208d000c019d208d0", lambda x: min(255, 4*x)),
    "round-bands": ("040819d208d024f0", lambda x: min(240, 16*((x+8)//16))),
    "studio": ("2c2019d2f6d220d000c019d208d024fc2c0419d2f6d220d0",
               lambda x: min(248, max(0, 4*((x-32)//2)-4))),
}


def literal(name):
    text, reference = CASES[name]
    raw = bytes.fromhex(text)
    expected = bytes(map(reference, DOMAIN))
    image = fragment_proposal(raw, expected, vector=False)
    require(image[raster.SLOT+2:-1] == raw and raster.lift(image)[2] == expected,
            "literal instruction sequence changed")
    return image, expected


def check():
    sample = zlib.decompress((HERE/"results/channel.zlib").read_bytes())
    responses, count = set(), 0
    digest = sha256()
    with TemporaryDirectory() as tmp:
        for name in CASES:
            image, target = literal(name)
            responses.add(target)
            path = Path(tmp)/name
            write_new(path, image, executable=True)
            count += verify_process(path, target, sample)
            digest.update(image+target)
    require(len(responses) == len(CASES) == 20, "missing or duplicate behaviors")
    print(len(CASES), "literal bodies,", count, "pixel outputs checked,", digest.hexdigest())


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("name", choices=sorted(CASES)+["check"])
    cli.add_argument("--output", type=Path, help="write a new Linux x86-64 ELF")
    cli.add_argument("--curve", type=Path, help="write a new 256-byte response file")
    args = cli.parse_args()
    if args.name == "check":
        check()
    else:
        elf, curve = literal(args.name)
        if args.output:
            write_new(args.output, elf, executable=True)
        if args.curve:
            write_new(args.curve, curve)
        print(CASES[args.name][0], sha256(elf).hexdigest())
