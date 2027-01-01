"""Streaming row boundaries for the second training set. SSE2 is baseline x86-64."""
from runtime import IN, LINE


def lines(f, chunk, delim=10):
    # xmm0 is the delimiter vector. No record processor uses it.
    f.block("stream", "b8", bytes([delim])*4, "660f6ec0 660f70c000", "4d8db7", IN, "4d89f5")
    # If a long row already begins at the base there is no move to do.
    f.block("refill", "4c89e9 4c29f1 4881f9", LINE, ("0f87", "invalid"),
            "4c89f6 4d8db7", IN, "498d3c0e 4c39f6", ("0f84", "aligned"), "4c89f7 f3a4")
    f.block("aligned", "4989fc 4889fe ba", chunk, ("e8", "input"),
            "4d89e5 4885c0", ("0f84", "tail"), "4901c5")
    f.block("scan", "4c89e7")
    f.block("window", "4c89e9 4829f9 4883f910", ("0f82", "short"),
            "f30f6f0f 660f74c8 660fd7c1 85c0", ("0f85", "match"), "4883c710", ("e9", "window"))
    f.block("match", "0fbcc0 488d7c0701", ("e9", "dispatch"))
    f.block("short", "4885c9", ("0f84", "refill"), "b0", bytes([delim]), "f2ae", ("0f85", "refill"))
    f.block("dispatch", "4989fc 488d77ff 4c89f7 4889f0 4829f8 483d", LINE,
            ("0f87", "invalid"), ("e8", "record"), "4d89e6", ("e9", "scan"))
    f.block("tail", "4d39ee", ("0f84", "finish"), "4c89f7 4c89ee", ("e8", "record"),
            ("e9", "finish"))
