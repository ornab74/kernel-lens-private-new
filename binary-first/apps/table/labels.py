"""Native training examples for TSV stream reductions. This module is absent at inference."""
from struct import pack
from chain import (BODY, COLUMN, RENDER, MAX_COLUMN, MAX_STEPS, END, OUTPUTS, operation)
from language import require
from runtime import BIG, DATA, image, start
from wide.scanner import lines

MODES = (*OUTPUTS, "stats", "histogram")
HELPERS = 3008
BUCKET = DATA+64
DIGITS = 4096+256
require(BODY+11*MAX_STEPS+16 <= HELPERS, "last vector emission could reach helpers")


def workers(f):
    # Newline is in xmm0, tab in xmm2. r9d is restored from the learned
    # column definition for each record. r10d holds the terminal action.
    f.block("begin", ("e8", "render"), "b809090909 660f6ed0 660f70d200")
    lines(f, BIG)
    f.block("record", "4839fe", ("0f84", "invalid"), "807eff0d", ("0f85", "select"), "48ffce")
    f.block("select", ("e8", "column"), "4889fa")
    f.block("field", "41ffc9", ("0f84", "number"))
    # Load a full vector only when rdx + 16 <= rsi. Advance to one past
    # the lowest tab. The short tail never inspects another row.
    f.block("seek", "488d4a10 4839f1", ("0f87", "short_seek"),
            "f30f6f0a 660f74ca 660fd7c1 85c0", ("0f85", "found_tab"),
            "4889ca", ("e9", "seek"))
    f.block("found_tab", "0fbcc0 488d540201", ("e9", "field"))
    f.block("short_seek", "4839f2", ("0f83", "invalid"), "48ffc2 807aff09",
            ("0f85", "short_seek"), ("e9", "field"))
    f.block("number", "4989d0 31c0")
    f.block("parse", "4839f2", ("0f83", "end_field"), "0fb60a 83f909", ("0f84", "end_field"),
            "83e930 83f909", ("0f87", "invalid"),
            # Accumulate in 64 bits, reject the first result above UINT32_MAX.
            "488d0480 488d0441 89c1 4839c8", ("0f85", "invalid"), "48ffc2", ("e9", "parse"))
    f.block("end_field", "4c39c2", ("0f84", "invalid"), ("e8", "apply"),
            ("0f82", "next"), "4183fa02", ("0f82", "display"), ("0f85", "other"), "b801000000")
    f.block("other", "4183fa04", ("0f83", "reduce"), "490187", DATA, ("0f82", "invalid"))
    f.block("next", "c3")
    f.block("display", "4989f8 4989f1", ("e8", "decimal32"), "4585d2", ("0f84", "next"),
            "4c89c6 4c89ca 4829f2", ("e8", "append"), ("e9", "nl"))
    f.block("finish", "4183fa02", ("0f82", "done"), "4183fa04", ("0f83", "report"),
            "498b87", DATA, ("e8", "decimal"), ("e8", "nl"), ("e9", "done"))


def decimal32(f):
    # Print 0..2^32-1 two digits at a time. For unsigned x,
    # floor(x * ceil(2^37 / 100) / 2^37) = floor(x / 100).
    # The increase is < 0.28/32 = 0.00875. The greatest fractional
    # part of x / 100 is 0.99. The product fits in signed 64 bits.
    # Append the separator in the same operation (10 - mode).
    f.block("decimal32", "4883ec20 488d74240f b20a 4428d2 8816",
            "660fefdb f30f7f5c2410", "83f864", ("0f82", "head"))
    f.block("pairs", "89c2 4869c01f85eb51 48c1e825 6bc864 29ca 410fb78c57", DIGITS,
            "4883ee02 66890e 83f864", ("0f83", "pairs"))
    f.block("head", "83f80a", ("0f82", "single_digit"),
            "410fb78c47", DIGITS, "4883ee02 66890e", ("e9", "emit_digits"))
    f.block("single_digit", "0430 48ffce 8806")
    # The 16-byte transfer only touches the private output buffer. The
    # cursor advances by the actual 2..11 bytes. The uncommitted suffix
    # is zeroed and never passed to write. Handle full buffers normally.
    f.block("emit_digits", "488d542410 4829f2 488d4d10 4839d9", ("0f83", "split_digits"),
            "f30f6f1e f30f7f5d00 4801d5", ("e9", "printed"))
    f.block("split_digits", ("e8", "append"))
    f.block("printed", "4883c420 c3")


def reductions(f):
    # r15-relative 64-bit count, sum, two unsigned 32-bit extrema.
    f.block("reduce", "4183fa04", ("0f85", "bin"),
            "498387", DATA, "01", ("0f82", "invalid"), "490187", DATA+8, ("0f82", "invalid"),
            "4983bf", DATA, "01", ("0f84", "minimum"),
            "413b87", DATA+16, ("0f83", "maximum"))
    f.block("minimum", "418987", DATA+16)
    f.block("maximum", "413b87", DATA+20, ("0f86", "next"), "418987", DATA+20, "c3")
    f.block("bin", "3dffff0000", ("0f87", "invalid"), "498384c7", BUCKET, "01",
            ("0f82", "invalid"), "c3")
    f.block("report", "4183fa04", ("0f85", "buckets"))
    for address in (DATA, DATA+8):
        f.add("498b87", address, ("e8", "decimal"), "b009", ("e8", "char"))
    f.add("4983bf", DATA, "00", ("0f84", "no_rows"), "418b87", DATA+16,
          ("e8", "decimal"), "b009", ("e8", "char"), "418b87", DATA+20, ("e8", "decimal"),
          ("e9", "end_line"))
    f.block("no_rows", "b02d", ("e8", "char"), "b009", ("e8", "char"), "b02d", ("e8", "char"))
    f.block("end_line", ("e8", "nl"), ("e9", "done"))
    # Iterate in ascending order and omit empty buckets.
    f.block("buckets", "4531e4")
    f.block("bucket", "4f8b84e7", BUCKET, "4d85c0", ("0f84", "increment"),
            "4489e0", ("e8", "decimal"), "b009", ("e8", "char"),
            "4c89c0", ("e8", "decimal"), ("e8", "nl"))
    f.block("increment", "41ffc4 4181fc00000100", ("0f82", "bucket"), ("e9", "done"))


def runtime():
    f = start(BIG, BUCKET+8*65536)
    workers(f)
    for spot, key in ((COLUMN, "column"), (RENDER, "render"), (BODY, "apply")):
        require(spot >= len(f.raw), "runtime prefix length")
        f.add(bytes(spot-len(f.raw)))
        f.block(key)
    f.add(bytes(HELPERS-len(f.raw)))
    decimal32(f)
    reductions(f)
    return image(f, b"".join(f"{n:02d}".encode() for n in range(100)))


RUNTIME = runtime()


def label(column, steps, output):
    require(1 <= column <= MAX_COLUMN and 1 <= len(steps) <= MAX_STEPS, "column or steps")
    program = b"".join(operation(*s) for s in steps)+END
    require(BODY+len(program) < HELPERS, "program vs tables")
    raw = bytearray(RUNTIME)
    raw[COLUMN:COLUMN+7] = b"\x41\xb9"+pack("<I", column)+b"\xc3"
    raw[RENDER:RENDER+7] = b"\x41\xba"+pack("<I", MODES.index(output))+b"\xc3"
    raw[BODY:BODY+len(program)] = program
    return bytes(raw)
