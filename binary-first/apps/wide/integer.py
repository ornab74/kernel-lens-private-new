"""Training labels for a signed decimal parser and stable byte-radix sort."""
from struct import pack
from runtime import DATA, CHUNKS, PAD, image, start
from wide.scanner import lines


CAPACITY = 2**21
COUNT = DATA
VARIATION = COUNT+8
BUCKETS = DATA+64
FIRST = DATA+4096
SECOND = FIRST+8*CAPACITY


def build(bits):
    reverse, unique, rank, skip, size = bits
    chunk = CHUNKS[size]
    key = pack("<Q", (0x7fffffffffffffff if reverse else 0x8000000000000000))
    f = start(chunk, SECOND+8*CAPACITY)
    f.block("begin")
    lines(f, chunk)
    # Accept optional CR before LF and an optional single sign. Accumulate
    # the magnitude using an unsigned double-width product, then check sign.
    f.block("record", "4839f7", ("0f84", "blank"),
            "807eff0d", ("0f85", "sign"), "48ffce 4839f7", ("0f85", "sign"))
    f.block("blank", ("e9", "accepted" if skip else "invalid"))
    f.block("sign", "4531c9 803f2d", ("0f85", "plus"), "41ffc1", ("e9", "signed"))
    f.block("plus", "803f2b", ("0f85", "magnitude"))
    f.block("signed", "48ffc7 4839f7", ("0f84", "invalid"))
    f.block("magnitude", "31c0 41ba0a000000")
    f.block("parse", "0fb60f 83e930 83f909", ("0f87", "invalid"),
            "49f7e2 4885d2", ("0f85", "invalid"), "4801c8", ("0f82", "invalid"),
            "48ffc7 4839f7", ("0f82", "parse"), "4585c9", ("0f84", "positive"),
            "48ba0000000000000080 4839d0", ("0f87", "invalid"), "48f7d8", ("e9", "store"))
    f.block("positive", "4885c0", ("0f88", "invalid"))
    # A digit is constant exactly when its XOR with the first key is always zero.
    f.block("store", "498b8f", COUNT, "4881f9", CAPACITY, ("0f83", "invalid"),
            "48ba", key, "4831d0 498984cf", FIRST,
            "493387", FIRST, "490987", VARIATION, "49ff87", COUNT)
    f.block("accepted", "c3")
    # r12=source, r13=destination, r14=count, r8=byte position. Sorting
    # by the biased unsigned key handles both INT64_MIN and negative zero.
    f.block("finish", "4d8bb7", COUNT, "4d85f6", ("0f84", "done"),
            "4d8da7", FIRST, "4d8daf", SECOND, "4d8d8f", BUCKETS, "4531c0")
    f.block("pass", "4380bc07", VARIATION, "00", ("0f84", "next_pass"),
            "4c89cf 31c0 b900010000 f348ab 4b8d1404 31c9")
    f.block("histogram", "0fb604ca 49ff04c1 48ffc1 4c39f1", ("0f82", "histogram"),
            "31c9 31ff")
    f.block("prefix", "498b04c9 49893cc9 4801c7 ffc1 81f900010000", ("0f82", "prefix"),
            "31c9")
    f.block("scatter", "0fb604ca 4d8b14c1 49ff04c1 498b34cc 4b8974d500",
            "48ffc1 4c39f1", ("0f82", "scatter"),
            "4d87e5")
    f.block("next_pass", "49ffc0 4983f808", ("0f82", "pass"),
            "4531c0 4d89e1 4f8d14f4")
    # r8 is the output row number. Only consumed values are compared.
    f.block("output", PAD if unique else ("e9", "new"),
            "4d39e1", ("0f84", "new"), "498b01 493b41f8", ("0f84", "advance"))
    f.block("new", PAD if rank else ("e9", "value"), "49ffc0 4c89c0",
            ("e8", "decimal"), "b009", ("e8", "char"))
    f.block("value", "49be", key, "4d3331 4d85f6", ("0f89", "magnitude_out"),
            "b02d", ("e8", "char"), "49f7de")
    f.block("magnitude_out", "4c89f0", ("e8", "decimal"), ("e8", "nl"))
    f.block("advance", "4983c108 4d39d1", ("0f82", "output"), ("e9", "done"))
    return image(f)
