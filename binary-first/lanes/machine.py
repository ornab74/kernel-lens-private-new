"""Package the fitted byte projections and a bounded Linux x86-64 reader in one ELF."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, pack_into

import lanes
from lanes import HERE, PAIRS, WRITER, require
from brain import CONST, ENTRY, WORK, header
from proof import write_new


OUTPUT = WORK+4096
VECTOR = CONST+576
TABLE = VECTOR+832
STRIDE = 224
REFERENCE = "9870afa33af42a98008a991966a6692cf2d4791077133f21d58649be3309b46f"


def constants():
    require(sha256(PAIRS.read_bytes()).hexdigest() == REFERENCE, "unexpected examples")
    scalar = lanes.scalar(b"")
    vector = lanes.vector(scalar)
    region = bytearray(scalar[:514].ljust(576, b"\0")+vector[:772].ljust(832, b"\0"))
    require(CONST+len(region) == TABLE and len(vector) == 777 and len(scalar) == 515, "wrong layout")
    for row in lanes.train().values():
        tag = bytes([row.pattern[0], len(row.pattern), len(row.bits)//8, row.varying or 0])
        head = tag+row.pattern.ljust(8,b"\0")+row.mask.ljust(8,b"\0")
        require(len(head) == 20 and len(row.bits) <= 192 and max(row.bits) <= 9, "unsupported rule")
        region.extend((head+row.bits).ljust(STRIDE,b"\0"))
    require(len(region)+CONST == TABLE+7*STRIDE < WORK, "bad table size")
    return bytes(region)


def instructions():
    blob, locations, offsets = bytearray(), {}, []

    def block(name, *parts):
        require(name not in locations, "repeated label")
        locations[name] = len(blob)
        for part in parts:
            if isinstance(part, str):
                blob.extend(bytes.fromhex(part))
            elif isinstance(part, tuple):
                instruction, destination = part
                blob.extend(bytes.fromhex(instruction))
                offsets.append((len(blob), destination))
                blob.extend(bytes(4))
            else:
                blob.extend(pack("<I", part))

    # Read at most one byte beyond the largest possible filter. EOF is mandatory.
    block("start", "be", WORK, "ba", lanes.MAX+1)
    block("read", "31c0 31ff 0f05 4885c0", ("0f88","error"), ("0f84","size"),
          "4801c6 4829c2", ("0f85","read"), ("e9","refuse"))
    block("size", "4989f5 4981ed", WORK, "4981fd", 515, ("0f82","refuse"),
          "4c392c25", WORK+96, ("0f85","refuse"), "4c392c25", WORK+104, ("0f85","refuse"))
    # Check bytes 0..95 and 112..513 exactly. Only the two checked size fields differ.
    block("check", "be", WORK, "bf", CONST, "b9", 96, "f3a6", ("0f85","refuse"),
          "4883c610 4883c710 b9", 402, "f3a6", ("0f85","refuse"),
          "4981c5", WORK-1, "41807d00c3", ("0f85","refuse"))
    # R12 is the scalar cursor, R13 points at its final return, R14 the SIMD cursor.
    block("init", "4989f4 be", VECTOR, "bf", OUTPUT, "b9", 772, "f3a4 4989fe 4531ff")
    block("next", "4d39ec", ("0f84","done"), "41ffc7 4183ff04", ("0f87","refuse"),
          "410fb60c24 bf", TABLE)
    block("lookup", "380f", ("0f84","candidate"), "4881c7", STRIDE,
          "4881ff", TABLE+7*STRIDE, ("0f82","lookup"), ("e9","refuse"))
    # Native comparison against a masked constant, followed by exact length validation.
    # Bytes after EOF in the fixed read area are zero. They cannot extend a fragment.
    block("candidate", "498b0424 48334704 4823470c", ("0f85","refuse"),
          "0fb64703 450fb60404 4181c8", 256, "0fb64701 4901c4 4d39ec", ("0f87","refuse"),
          "0fb64f02 488d7714")
    # Every eight selectors predict one byte. No table of whole test programs is used.
    block("octet", "31c0 41b9", 8)
    block("bit", "0fb616 410fa3d0 11c0 48ffc6 41ffc9", ("0f85","bit"),
          "418806 49ffc6 ffc9", ("0f85","octet"), ("e9","next"))
    # Only the fully recognized scalar tail survives. The whole-vector body is new.
    block("done", "4489e9 81e9", WORK+513, "be", WORK+514, "bf", OUTPUT+514,
          "f3a4 41c706f30f7f07 41c64604c3 4983c605 be", OUTPUT,
          "4c89f2 4829f2 48895660 48895668")
    block("write", "bf01000000 b801000000 0f05 4885c0", ("0f8e","error"),
          "4801c6 4829c2", ("0f85","write"), "31ff", ("e9","exit"))
    block("refuse", "bf02000000", ("e9","exit"))
    block("error", "bf01000000")
    block("exit", "b83c000000 0f05")
    for i, label in offsets:
        pack_into("<i", blob, i, locations[label]-i-4)
    return bytes(blob)


def build():
    data, raw = constants(), instructions()
    require(len(raw)+ENTRY < 4096, "code page overflow")
    return (header(ENTRY+len(raw), len(data))+raw).ljust(4096, b"\0")+data


def record(elf):
    return {"examples_sha256": REFERENCE, "writer_sha256": sha256(elf).hexdigest(),
            "writer_bytes": len(elf), "native_code_bytes": len(instructions()),
            "selectors_msb_first": {"0..7": "input bit, low bit first", "8": "one", "9": "zero"},
            "projections": {r.key: {"scalar": r.pattern.hex(), "mask": r.mask.hex(),
                                    "varying_byte": r.varying,
                                    "vector_bytes": len(r.bits)//8,
                                    "selectors": "".join(str(k) for k in r.bits)}
                            for r in lanes.train().values()}}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="new folder for the writer and fitted parameters")
    args = cli.parse_args()
    elf = build()
    parameters = (json.dumps(record(elf), indent=2)+"\n").encode()
    if args.out:
        args.out.mkdir()
        write_new(args.out/WRITER.name, elf, executable=True)
        write_new(args.out/"model.json", parameters)
    else:
        require(WRITER.read_bytes() == elf and (HERE/"model.json").read_bytes() == parameters,
                "different fitted writer")
    print(len(elf), len(instructions()), sha256(elf).hexdigest())
