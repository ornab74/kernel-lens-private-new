"""Amortize the TSV writer and specialize exact projections from frozen parameters."""
from argparse import ArgumentParser
from struct import unpack

from certify import new_or_same
from chain import BODY, MAX_STEPS, COLUMN, RENDER, MAX_COLUMN
from chain_writer import DICT, MODEL, ROW
from language import FILE, ROOT, require
from support import h, hashes, store
from wire import PAGE, File, terminate

HOME = ROOT/"many"
DENSE = HOME/"proof-dense"
SPARSE = HOME/"proof-many"
MAX_ROWS = 256
LIMIT = 4096*MAX_ROWS


def simplify(data):
    """Prove every nonzero slope is an adjacent unit basis vector.

    Any change to the model that invalidates these equalities must reject
    specialization. This inspects numerical parameters, never training labels.
    """
    base = DICT-PAGE
    out = bytearray(data[:base])
    report = {}
    for pos in range(base, len(data)-ROW, ROW):
        row = data[pos:pos+ROW]
        n = row[0]
        kind = row[31]
        active = 2 if kind == 3 else 0 if kind == 2 else 4
        require(0 < n <= 11 and not any(row[1+n:31]) and kind in range(4), "vocabulary")
        intercept, *slopes = [unpack("<16h", row[i:i+32]) for i in range(32, ROW, 32)]
        width = intercept[-1]
        require(1 <= width <= 15 and not any(intercept[width:-1]) and
                all(0 <= n <= 255 for n in intercept), "invalid intercept")
        # The integer predictor copies the four little-endian lanes at
        # the learned positions. The upper two input bytes of a column
        # token are forced to zero by the decimal range check.
        at = slopes[0].index(1) if active else 0
        if active:
            require(0 < at and at+4 <= width and not any(intercept[at:at+4]), "nonzero bias")
        for j, column in enumerate(slopes):
            require(all(v == int(j < active and k == at+j) for k, v in enumerate(column)),
                    "slope is not a contiguous projection")
        report[row[1:1+n].decode().rstrip()] = dict(bytes=width, input_bytes=active, offset=at)
        out += row[:12]+bytes((at, active, width, kind))+bytes(intercept[:-1])+b"\0"
    require(len(report) == 21 and data[-ROW:] == bytes(ROW), "dictionary size")
    return bytes(out)+bytes(32), report


def build(data, sparse):
    stride = 32 if sparse else ROW
    size = PAGE+len(data)
    src = (size+PAGE-1) & -PAGE
    dest = src+LIMIT+PAGE
    f = File(size, dest-src+MAX_ROWS*FILE)
    f.add("4d8da7", src, "4d89e5 4d8db7", dest, "498dac24", LIMIT+1)
    f.block("read", "4889ea 4c29ea", ("0f84", "invalid"), "31c0 31ff 4c89ee 0f05",
            "4883f8fc", ("0f84", "read"), "4885c0", ("0f88", "io_error"), ("0f84", "ready"),
            "4901c5", ("e9", "read"))
    f.block("ready", "4531db")
    # r11 counts prompts. Inference performs no syscall until the entire
    # batch succeeds. r12 scans its input, r14 addresses the current ELF.
    f.block("next", "41ffc3 4181fb", MAX_ROWS, ("0f87", "invalid"),
            "498db7", PAGE, "4c89f7 b9", FILE//8, "f348a5", "4d8d86", COLUMN,
            "4531c9 498d9f", DICT, ("e8", "match"), ("0f85", "invalid"), ("e9", "consume"))
    f.block("match", "0fb60b 488d7301 4c89e7 f3a6 c3")
    f.block("separator", "6641813c24207c", ("0f85", "invalid"), "41807c240220",
            ("0f85", "invalid"), "4983c403 498d9f", DICT)
    f.block("more", "4881c3", stride, "803b00", ("0f84", "invalid"),
            ("e8", "match"), ("0f85", "more"))
    f.block("consume", "4989fc 440fb653", bytes([15 if sparse else 31]),
            "4183fa02", ("0f84", "render"), "31c0 41803c2430", ("0f85", "digit"),
            "49ffc4 4585d2", ("0f85", "invalid"), ("e9", "predict"))
    f.block("digit", "410fb60c24 83e930 83f909", ("0f87", "invalid"), "486bc00a 4801c8",
            "89c1 4839c8", ("0f85", "invalid"), "49ffc4 41803c2420",
            ("0f85", "digit"), "4183fa03", ("0f85", "predict"), "3d", MAX_COLUMN,
            ("0f87", "invalid"), ("e9", "predict"))
    f.block("render", "41803c240a", ("0f85", "invalid"), "49ffc4 4585c9", ("0f84", "invalid"),
            "66418b87", PAGE+FILE, "66418900 4d8d86", RENDER, "31c0")
    f.block("predict")
    if sparse:
        # Copy the fitted intercept, then apply its unit-slope channels.
        f.add("660f6f4310 f3410f7f00 0fb64b0e 0fb6530c 85d2", ("0f84", "after"), "41890410")
    else:
        f.add("488d7320 660f6f06 660f6f4e10 b904000000")
        f.block("feature", "0fb6d0 c1e808 660f6ed2 f20f70d200 660f6cd2 4883c620",
                "660f6f1e 660fd5da 660ffdc3 660fd55610 660ffdca ffc9", ("0f85", "feature"))
        f.add("660f67c1 f3410f7f00 410fb6480f 41c6400f00")
    f.block("after", "85c9", ("0f84", "invalid"), "83f90f", ("0f87", "invalid"),
            "4183fa02", ("0f84", "complete"), "4183fa03", ("0f84", "first"),
            "4901c8 41ffc1 4181f9", MAX_STEPS, ("0f87", "invalid"), ("e9", "separator"))
    f.block("first", "4d8d86", BODY, ("e9", "separator"))
    f.block("complete", "4981c6", FILE, "4d39ec", ("0f82", "next"), ("0f85", "invalid"),
            "498db7", dest, "4c89f2 4829f2")
    f.block("write", "b801000000 bf01000000 0f05 4883f8fc", ("0f84", "write"),
            "4885c0", ("0f8e", "io_error"), "4801c6 4829c2", ("0f85", "write"), ("e9", "ok"))
    terminate(f)
    return f.finish(data)


def create_models(create=False):
    original = MODEL.read_bytes()
    data = original[PAGE:]
    compressed, proof = simplify(data)
    record = {"source": h(original), "projection": proof, "writers": {},
              "dependencies": hashes("many_writer.py", "chain_writer.py", "chain_training.json", "wire.py")}
    for path, weights in ((DENSE, data), (SPARSE, compressed)):
        raw = build(weights, path == SPARSE)
        new_or_same(path, raw, create, executable=True)
        record["writers"][path.name] = dict(sha256=h(raw), size=len(raw))
    store(HOME/"models.json", record, create)
    print(record["writers"])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    create_models(**vars(cli.parse_args()))
