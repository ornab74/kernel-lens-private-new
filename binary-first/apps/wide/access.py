"""Extract the quoted-request, status and byte projection of ordinary access logs."""
from runtime import CHUNKS, DATA, PAD, image, start
from wide.scanner import lines


def build(bits):
    grouped, csv, ranges, tolerant, size = bits
    chunk = CHUNKS[size]
    f = start(chunk, DATA+600*32)
    f.block("begin")
    lines(f, chunk)
    # Strip a terminal carriage return, then find the quoted request. A
    # backslash quotes exactly one byte inside the request. Ignore the prefix.
    f.block("record", "4839f7", ("0f83", "bad"), "807eff0d", ("0f85", "quote"), "48ffce")
    f.block("quote", "4889f1 4829f9", ("0f84", "bad"), "b022 f2ae", ("0f85", "bad"))
    f.block("request", "4839f7", ("0f83", "bad"), "8a07 48ffc7 3c22",
            ("0f84", "status"), "3c5c", ("0f85", "request"),
            "48ffc7", ("e9", "request"))
    # Require a space, a three digit status, another space and a size.
    f.block("status", "4889f1 4829f9 4883f906", ("0f82", "bad"),
            "803f20", ("0f85", "bad"), "807f0420", ("0f85", "bad"), "31c0")
    for i in (1, 2, 3):
        f.add("0fb657", bytes([i]), "83ea30 83fa09", ("0f87", "bad"), "6bc00a 01d0")
    f.add("3d64000000", ("0f82", "bad"), "3d57020000", ("0f87", "bad"),
          PAD if grouped else ("e9", "index"), "31d2 b964000000 f7f1")
    f.block("index", "48c1e005 4d8d8407", DATA, "4883c705 31c0 803f2d",
            ("0f85", "size"), "48ffc7", ("e9", "suffix"))
    # Each record length fits uint32, so multiplying the prior value by
    # ten in a 64-bit register cannot wrap. Require at least one digit.
    f.block("size", "41b9ffffffff")
    f.block("parse", "0fb617 83ea30 83fa09", ("0f87", "bad"), "486bc00a 4801d0",
            "4c39c8", ("0f87", "bad"), "48ffc7 4839f7", ("0f84", "accumulate"),
            "803f20", ("0f85", "parse"))
    f.block("suffix", "4839f7", ("0f84", "accumulate"), "803f20", ("0f85", "bad"))
    f.block("accumulate", "49ff00", ("0f84", "invalid"), "49014008", ("0f82", "invalid"),
            "49833801", ("0f84", "minimum"), "493b4010", ("0f83", "maximum"))
    f.block("minimum", "49894010")
    f.block("maximum", "493b4018", ("0f86", "saved"), "49894018")
    f.block("saved", "c3")
    f.block("bad", ("e9", "saved" if tolerant else "invalid"))
    f.block("sep", "b0", bytes([44 if csv else 9]), ("e9", "char"))
    # Scan the same compact array for both groupings. Only active buckets print.
    f.block("finish", "4531c0 4d8d8f", DATA)
    f.block("row", "49833900", ("0f84", "advance"), "4c89c0", ("e8", "decimal"),
            ("e8", "sep"), "498b01", ("e8", "decimal"), ("e8", "sep"),
            "498b4108", ("e8", "decimal"), PAD if ranges else ("e9", "last"),
            ("e8", "sep"), "498b4110", ("e8", "decimal"),
            ("e8", "sep"), "498b4118", ("e8", "decimal"))
    f.block("last", ("e8", "nl"))
    f.block("advance", "49ffc0 4983c120 4181f858020000", ("0f82", "row"), ("e9", "done"))
    return image(f)
