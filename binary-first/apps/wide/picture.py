"""Standalone P6 to PNG file. Stored DEFLATE blocks, Adler-32 and PNG chunk CRCs."""
from runtime import IN, BIG, MIB, CHUNKS, PAD, image, start


LIMIT = IN + 64*MIB
CRC = LIMIT + BIG
PNG = CRC + 8192
EXTRA = 4096 + 256


def build(bits):
    gray, negative, mirror, flip, size = bits
    chunk = CHUNKS[size]
    f = start(chunk, PNG + 64*MIB + 2*BIG)
    # Accumulate in a bounded area so the last scanline can be emitted first.
    # Reserve one extra read beyond LIMIT, even for malformed input.
    f.block("begin", "4d8da7", IN, "4d89e5 4d8db7", LIMIT)
    f.block("read", "4c89ee ba", chunk, ("e8", "input"), "4885c0", ("0f84", "parse"),
            "4901c5 4d39f5", ("0f87", "invalid"), ("e9", "read"))
    f.block("parse", "4c89e8 4c29e0 4883f80b", ("0f82", "invalid"),
            "6641813c245036", ("0f85", "invalid"), "4983c402",
            ("e8", "space"), ("e8", "natural"), "4189c0", ("e8", "natural"), "4189c1",
            ("e8", "natural"), "3dff000000", ("0f85", "invalid"),
            # r8 width, r9 height, r10 source stride, r11 stored row size.
            "478d1440 4489d0 410fafc1 4c89ea 4c29e2 4839d0", ("0f85", "invalid"),
            PAD if not flip else ("e9", "flip_start"), ("e9", "first"))
    f.block("flip_start", "4901c4 4d29d4")
    f.block("first", "4589c3" if gray else "4589d3", "41ffc3 4d8db7", PNG,
            "4c89f7 498db7", EXTRA, "b92b000000 f3a4",
            "4489c0 0fc8 41894610 4489c8 0fc8 41894614 4589cd")
    # Stored blocks each fit 65535 bytes because width is bounded by 8192.
    f.block("row", "4183fd01 0f9407 6644895f01 4489d8 66f7d0 66894703 c6470500",
            "4883c706 4c89e6", PAD if mirror else ("e9", "left"),
            "4c01d6 4883ee03")
    f.block("left", "4489c1")
    mask = bytes([255 if negative else 0])
    f.block("pixel", "0fb606 0fb65601 440fb64e02 34", mask, "80f2", mask, "4180f1", mask,
            ("e9", "gray") if gray else PAD,
            "8807 885701 44884f02 4883c703", ("e9", "next"))
    f.block("gray", "6bc04d 69d296000000 456bc91d 01d0 4401c8 0580000000 c1e808 aa")
    f.block("next", "4883c6", bytes([253 if mirror else 3]), "ffc9", ("0f85", "pixel"),
            "4d29d4" if flip else "4d01d4", "41ffcd", ("0f85", "row"))
    # Accumulate the two Adler sums at 64-bit precision for one row.
    # A row is at most 24577 bytes. The unreduced second sum is < 2^37.
    f.add("458b6e14 410fcd 498d762b b801000000 31d2 41b9f1ff0000")
    f.block("adler_row", "4883c605 4489d9")
    f.block("eight", "83f908", ("0f82", "adler_tail"))
    for j in range(8):
        f.add("440fb646", bytes([j]), "4401c0 4801c2")
    f.add("4883c608 83e908", ("e9", "eight"))
    f.block("adler_tail", "85c9", ("0f84", "reduce"))
    f.block("adler", "440fb606 48ffc6 4401c0 4801c2 ffc9", ("0f85", "adler"))
    f.block("reduce", "4989d0 31d2 49f7f1 4189d2 4c89c0 31d2 49f7f1 4489d0",
            "41ffcd", ("0f85", "adler_row"),
            "c1e210 09d0 0fc8 ab 4889f8 4c29f0 83e829 0fc8 41894621")
    # Derive the next seven CRC tables by advancing the base table one
    # byte at a time. Each interval in the table is exactly 1024 bytes.
    f.add("4d8d87", CRC, "31c9")
    f.block("table", "89c8 ba08000000")
    f.block("shift", "d1e8", ("0f83", "shifted"), "352083b8ed")
    f.block("shifted", "ffca", ("0f85", "shift"), "41890488 ffc1 81f900010000",
            ("0f82", "table"), "31c9 4d8d88", 1024)
    f.block("tables", "418b0488 0fb6d0 c1e808 41330490 41890489 ffc1 81f9", 7*256,
            ("0f82", "tables"), "498d760c 498d561d", ("e8", "crc"),
            "498d7625 4889fa", ("e8", "crc"), "4883c704 498db7", EXTRA+43,
            "b90c000000 f3a4 4889fa 4c29f2 4c89f6", ("e8", "append"), ("e9", "done"))
    f.block("crc", "b8ffffffff")
    f.block("wide", "488d4e08 4839d1", ("0f87", "tail_crc"), "3306 448b4e04 4531db")
    for j in range(4):
        f.add("0fb6c8 450fb6d1 c1e808 41c1e908", "45339c88", (7-j)*1024,
              "47339c90", (3-j)*1024)
    f.add("4489d8 4883c608", ("e9", "wide"))
    f.block("tail_crc", "4839d6", ("0f84", "final_crc"))
    f.block("update", "0fb60e 30c1 c1e808 41330488 48ffc6 4839d6", ("0f82", "update"))
    f.block("final_crc", "f7d0 0fc8 8902 c3")
    # Header lexer. Exactly one whitespace byte separates maxval and raster.
    f.block("natural", "4d39ec", ("0f83", "invalid"), "418a1424 80fa23",
            ("0f84", "comment"), "80fa20", ("0f84", "skip"),
            "80fa09", ("0f82", "number"), "80fa0d", ("0f87", "number"))
    f.block("skip", "49ffc4", ("e9", "natural"))
    f.block("comment", "49ffc4 4d39ec", ("0f83", "invalid"), "41803c240a",
            ("0f85", "comment"), ("e9", "skip"))
    f.block("number", "31c0")
    f.block("digit_loop", "410fb61424 83ea30 83fa09", ("0f87", "number_end"),
            "6bc00a 01d0 3d00200000", ("0f87", "invalid"), "49ffc4 4d39ec",
            ("0f83", "invalid"), ("e9", "digit_loop"))
    f.block("number_end", "85c0", ("0f84", "invalid"))
    f.block("space", "418a1424 80fa20", ("0f84", "white"), "80ea09 80fa04", ("0f87", "invalid"))
    f.block("white", "49ffc4 c3")
    prefix = (b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + bytes(8) + bytes((8, 0 if gray else 2))
              + bytes(11) + b"IDAT\x78\x01")
    return image(f, prefix + bytes.fromhex("0000000049454e44ae426082"))
