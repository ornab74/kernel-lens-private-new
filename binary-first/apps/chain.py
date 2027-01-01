"""Human-authored supervision for numeric TSV queries. Used only for training and tests."""
from struct import pack
from language import require
from runtime import BIG, DATA, image, lines, start

COLUMN = 1472
RENDER = 1488
BODY = 1536
END = b"\xf8\xc3"                      # clear carry and return a value
MAX_STEPS = 128
MAX_COLUMN = 65535
OUTPUTS = ("values", "annotate", "count", "sum")
CONDITIONS = {"equals": 0x74, "exclude": 0x75, "at least": 0x73,
              "at most": 0x76, "below": 0x72, "above": 0x77}
OPERATIONS = ("plus", "minus", "times", "divide", "mod", "mask", "or", "xor",
              "floor", "cap", *CONDITIONS)
POSITIVE = ("column", "divide", "mod")
MAX = (1 << 32)-1


def operation(word, value):
    """Each training operation consumes and returns EAX. Carry signals rejection."""
    require(word in OPERATIONS and int(word in POSITIVE) <= value <= MAX, "operand")
    n = pack("<I", value)
    if word in CONDITIONS:
        # Conditional branch over one two-byte early return.
        return b"\x3d" + n + bytes((CONDITIONS[word], 2, 249, 195))
    return {
        "plus": b"\x05" + n,
        "minus": b"\x2d" + n,
        "times": b"\x69\xc0" + n,
        "divide": b"\xb9" + n + b"\x31\xd2\xf7\xf1",
        "mod": b"\xb9" + n + b"\x31\xd2\xf7\xf1\x89\xd0",
        "mask": b"\x25" + n,
        "or": b"\x0d" + n,
        "xor": b"\x35" + n,
        "floor": b"\xb9" + n + b"\x39\xc8\x0f\x42\xc1",
        "cap": b"\xb9" + n + b"\x39\xc8\x0f\x47\xc1",
    }[word]


def runtime():
    f = start(BIG, DATA+64)
    f.block("begin", ("e8", "render"))
    lines(f, BIG)
    # On entry RDI is the line start, RSI its end. Strip one CR.
    f.block("record", "4839fe", ("0f84", "invalid"), "807eff0d", ("0f85", "select"),
            "48ffce")
    f.block("select", ("e8", "column"), "4889fa")
    f.block("field", "41ffc9", ("0f84", "number"))
    f.block("seek", "4839f2", ("0f83", "invalid"), "48ffc2 807aff09",
            ("0f85", "seek"), ("e9", "field"))
    # Only the selected column must be decimal. The wider intermediate
    # stays below 10 * 2^32 until a rejected overflow.
    f.block("number", "4989d0 31c0")
    f.block("parse", "4839f2", ("0f83", "end_field"), "0fb60a 83f909",
            ("0f84", "end_field"), "83e930 83f909", ("0f87", "invalid"),
            "486bc00a 4801c8 89c1 4839c8", ("0f85", "invalid"), "48ffc2", ("e9", "parse"))
    f.block("end_field", "4c39c2", ("0f84", "invalid"),
            ("e8", "apply"), ("0f82", "next"), "4183fa02", ("0f82", "display"),
            ("0f85", "sum"), "b801000000")
    f.block("sum", "490187", DATA, ("0f82", "invalid"))
    f.block("next", "c3")
    f.block("display", "4989f8 4989f1", ("e8", "decimal"), "4585d2", ("0f84", "nl"),
            "b009", ("e8", "char"), "4c89c6 4c89ca 4829f2", ("e8", "append"), ("e9", "nl"))
    f.block("finish", "4183fa02", ("0f82", "done"), "498b87", DATA,
            ("e8", "decimal"), ("e8", "nl"), ("e9", "done"))
    for spot, key in ((COLUMN, "column"), (RENDER, "render"), (BODY, "apply")):
        require(spot >= len(f.raw), "prefix length")
        f.add(bytes(spot-len(f.raw)))
        f.block(key)
    return image(f)


RUNTIME = runtime()


def label(column, steps, output):
    require(1 <= column <= MAX_COLUMN and 1 <= len(steps) <= MAX_STEPS, "step count or column")
    program = b"".join(operation(*stage) for stage in steps)+END
    require(BODY+len(program) < 4096, "machine code length")
    raw = bytearray(RUNTIME)
    raw[COLUMN:COLUMN+7] = b"\x41\xb9"+pack("<I", column)+b"\xc3"
    raw[RENDER:RENDER+7] = b"\x41\xba"+pack("<I", OUTPUTS.index(output))+b"\xc3"
    raw[BODY:BODY+len(program)] = program
    return bytes(raw)


def prompt(column, steps, output):
    return " | ".join([f"column {column}", *(f"{w} {n}" for w, n in steps), output]).encode()


EXAMPLE = (2, (("at least", 64), ("plus", 63), ("divide", 64)), "annotate")
