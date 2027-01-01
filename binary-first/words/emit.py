"""Build the fixed, standalone text-to-ELF experiment from literal x86-64 bytes."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, pack_into

import fit
from fit import HERE, LIMIT, TRAINING, WRITER, require, raster
from brain import BASE, CONST, ENTRY, WORK, header
from proof import write_new


TOKEN, DEST = WORK+1024, WORK+4096
TABLE, STRIDE = CONST+576, 82
CHECKSUM = "3270eb07b59fee74101c2409f730e294e904c2267f9009938051c2eee7e787ab"


def constants(model):
    prefix = raster.scalar(())[:-1]
    require(len(prefix) == 514, "changed stream front end")
    result = bytearray(prefix.ljust(TABLE-CONST, b"\0"))
    for key, field in model.items():
        row = key.encode("ascii").ljust(16, b"\0")
        if field:
            row += bytes([field.size, field.numeric])+field.selectors
        else:
            row += bytes(66)
        require(len(row) == STRIDE, "incorrect predictor size")
        result.extend(row)
    return bytes(result)


def instructions(limit):
    """No dynamic dispatch. Predict each bit from the selected row of coefficients."""
    code, at, patches = bytearray(), {}, []

    def block(name, *parts):
        require(name not in at, "repeated block")
        at[name] = len(code)
        for part in parts:
            if isinstance(part, tuple):
                prefix, target = part
                code.extend(bytes.fromhex(prefix))
                patches.append((len(code), target))
                code.extend(bytes(4))
            elif isinstance(part, str):
                code.extend(bytes.fromhex(part))
            else:
                code.extend(pack("<I", part))

    # Read a bounded prompt to EOF and copy the constant prefix into non-executable data.
    block("start", "be", WORK, "ba", LIMIT+1)
    block("read", "31ff 31c0 0f05 4885c0", ("0f88", "error"), ("0f84", "eof"),
          "4801c6 4829c2", ("0f85", "read"), ("e9", "reject"))
    # R12 input cursor, R13 end, R14 output cursor, R15D number of completed clauses.
    block("eof", "4989f5 41bc", WORK, "be", CONST, "bf", DEST, "b9", 514,
          "f3a4 4989fe 4531ff")
    # R8D operand (zero indicates none), R9 selected predictor row or zero.
    block("begin", "4531c0 4531c9")
    block("next", "4d39ec", ("0f83", "last"), "31c0 31c9 48890425", TOKEN,
          "48890425", TOKEN+8)
    block("scan", "4d39ec", ("0f83", "word"), "410fb60424 49ffc4",
          "3c20", ("0f84", "word"), "3c0a", ("0f84", "word"),
          "3c09", ("0f84", "word"), "3c0d", ("0f84", "word"),
          "3c30", ("0f82", "reject"), "3c39", ("0f86", "letter"),
          "0c20 3c61", ("0f82", "reject"), "3c7a", ("0f87", "reject"))
    block("letter", "83f90f", ("0f83", "reject"), "8881", TOKEN, "ffc1", ("e9", "scan"))
    block("word", "85c9", ("0f84", "next"), "488b0425", TOKEN, "488b1425", TOKEN+8,
          "3c39", ("0f87", "lookup"), "3c31", ("0f82", "reject"),
          "4585c0", ("0f85", "reject"), "be", TOKEN)
    block("digit", "0fb606 ffc6 85c0", ("0f84", "next"), "83e830 83f809", ("0f87", "reject"),
          "456bc00a 4101c0 4181f8", 255, ("0f87", "reject"), ("e9", "digit"))
    # Compare the entire zero-padded word, then look it up among learned rows.
    block("lookup", "483d7468656e", ("0f85", "first"), "4885d2", ("0f85", "first"),
          "31db", ("e9", "clause"))
    block("first", "bf", TABLE)
    block("search", "483907", ("0f85", "advance"), "48395708", ("0f85", "advance"),
          "807f1000", ("0f84", "next"), "4d85c9", ("0f85", "reject"),
          "4989f9", ("e9", "next"))
    block("advance", "4883c7", bytes([STRIDE]).hex(), "81ff", limit,
          ("0f82", "search"), ("e9", "reject"))
    block("last", "bb01000000")
    block("clause", "4d85c9", ("0f84", "reject"), "41ffc7 4183ff04", ("0f87", "reject"),
          "4585c0 0f95c0 413a4111", ("0f85", "reject"),
          "4181c8", 256, "b9", 64, "4531d2")
    # Select bit 0..9 with BT. ADC appends that bit to the low end of R10.
    # High bits first. One little-endian store preserves native byte order.
    block("bit", "ffc9 410fb6540912 410fa3d0 4d11d2 85c9", ("0f85", "bit"),
          "4d8916 410fb64110 4901c6 85db", ("0f84", "begin"))
    # Set the return, replace the two ELF segment lengths, write only the used bytes.
    block("emit", "41c606c3 49ffc6 be", DEST, "4c89f2 4829f2 48895660 48895668")
    block("write", "bf01000000 b801000000 0f05 4885c0", ("0f8e", "error"),
          "4801c6 4829c2", ("0f85", "write"), "31ff", ("e9", "exit"))
    block("reject", "bf02000000", ("e9", "exit"))
    block("error", "bf01000000")
    block("exit", "b83c000000 0f05")
    for offset, name in patches:
        pack_into("<i", code, offset, at[name]-offset-4)
    return bytes(code)


def build():
    require(sha256(TRAINING.read_bytes()).hexdigest() == CHECKSUM, "unexpected training data")
    model = fit.train()
    data = constants(model)
    raw = instructions(CONST+len(data))
    require(ENTRY+len(raw) < 4096 and CONST+len(data) < WORK and CONST-BASE == 4096, "layout")
    image = (header(ENTRY+len(raw), len(data))+raw).ljust(4096, b"\0")+data
    record = {"training_sha256": CHECKSUM, "program_sha256": sha256(image).hexdigest(),
              "program_bytes": len(image), "native_instructions_bytes": len(raw),
              "examples": len(list(fit.examples())), "probes": list(fit.PROBES),
              "selectors": {"0..7": "argument bit in little-endian order", "8": "one", "9": "zero"},
              "coefficients": {word: {"bytes": row.size, "numeric": row.numeric,
                                       "bits": "".join(map(str, row.selectors))}
                               for word, row in model.items() if row},
              "context": [word for word, row in model.items() if row is None]}
    return image, record


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--save", type=Path, help="new output directory for both files")
    args = cli.parse_args()
    elf, metadata = build()
    serial = (json.dumps(metadata, indent=2)+"\n").encode()
    if args.save:
        args.save.mkdir()
        write_new(args.save/WRITER.name, elf, executable=True)
        write_new(args.save/"model.json", serial)
    else:
        require(WRITER.read_bytes() == elf and (HERE/"model.json").read_bytes() == serial,
                "changed published model")
    print(len(elf), metadata["native_instructions_bytes"], metadata["program_sha256"])
