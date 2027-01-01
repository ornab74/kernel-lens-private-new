"""Training labels for a streaming, 63-bit Shift-And literal matcher."""
from runtime import CHUNKS, DATA, PAD, image, start
from wide.scanner import lines
from language import LITERAL


MATCH = DATA+2048
COUNT = MATCH+8


def build(bits):
    count, inverse, zero, fold, size = bits
    chunk, delimiter = CHUNKS[size], 0 if zero else 10
    f = start(chunk, DATA+4096)
    # For every position i, set bit i in the map for that input byte.
    f.block("begin", "410fb697", LITERAL, "85d2", ("0f84", "invalid"),
            "83fa3f", ("0f87", "invalid"), "31c9")
    f.block("learn", "410fb6840f", LITERAL+1, "490fab8cc7", DATA,
            PAD if fold else ("e9", "next"),
            # If ASCII alphabetic, also set i on the opposite case.
            "89c6 83ce20 83ee61 83fe19", ("0f87", "next"),
            "83f020 490fab8cc7", DATA)
    f.block("next", "ffc1 39d1", ("0f82", "learn"), "ffc9 b801000000 48d3e0 498987", MATCH)
    lines(f, chunk, delimiter)
    # r9 walks the line. r8 is the set of matched prefixes.
    f.block("record", "4989f9 4531c0 498b97", MATCH, "4531db")
    f.block("step", "4939f1", ("0f83", "choose"),
            "410fb601 49ffc1 4f8d440001 4d2384c7", DATA,
            "4985d0", ("0f84", "step"), "41ffc3")
    f.block("choose", "4585db", ("0f85" if inverse else "0f84", "return"),
            ("e9", "increment") if count else PAD,
            "4889f2 4829fa 4889fe", ("e8", "append"), "b0", bytes([delimiter]), ("e9", "char"))
    f.block("increment", "49ff87", COUNT, ("0f84", "invalid"))
    f.block("return", "c3")
    f.block("finish", PAD if count else ("e9", "done"),
            "498b87", COUNT, ("e8", "decimal"), ("e8", "nl"), ("e9", "done"))
    return image(f)
