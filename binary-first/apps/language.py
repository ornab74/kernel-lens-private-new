"""Controlled language for independent choices. No machine code or model weights."""
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WRITER = ROOT / "proof-apps"
FILE = 4608
LITERAL = 4096                  # length byte plus up to 63 data bytes
POLICY = 4160
PROMPT = 512
BLOCKS = (" in 4k blocks", " in 64k blocks")
# Two alternatives in each of five ordered slots. Punctuation is part of a slot.
LANGUAGE = {
    "find": (("print", "count"), (" matching", " nonmatching"), (" lines", " nul records"),
             (" case sensitive", " ignoring case"), BLOCKS),
    "sort": (("sort integers ascending", "sort integers descending"),
             (", keep repeats", ", unique"), (", plain", ", numbered"),
             (", reject blanks", ", skip blanks"), BLOCKS),
    "http": (("summarize http by status", "summarize http by class"),
             (" as tsv", " as csv"), (" with totals", " with ranges"),
             (", strict", ", skip malformed"), BLOCKS),
    "png": (("encode ppm as color png", "encode ppm as gray png"),
            (", original", ", inverted"), (", straight", ", mirror"),
            (", top down", ", bottom up"), BLOCKS),
    "gate": (("accept telemetry version 1", "accept telemetry version 2"),
             (", 32 bytes", ", 256 bytes"), (", level 2 or higher", ", level 5 or higher"),
             (", devices 1 to 16", ", devices 1 to 64"),
             (", events 1 to 8", ", events 1 to 32")),
}
DEFAULTS = {
    "find": ((1, 0, 0, 1, 1), b"error"),
    "sort": ((1, 1, 1, 1, 1), b""),
    "http": ((0, 1, 1, 0, 1), b""),
    "png": ((1, 0, 1, 0, 1), b""),
    "gate": ((0, 1, 1, 0, 1), b""),
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def choices(parity=None):
    for bits in product((0, 1), repeat=5):
        if parity is None or sum(bits) % 2 == parity:
            yield bits


def name(k, bits):
    return k + "-" + "".join(str(b) for b in bits)


def command(k, bits, literal=b""):
    require(bits in tuple(choices()), "invalid coordinates")
    text = "".join(p[b] for p, b in zip(LANGUAGE[k], bits, strict=True)).encode()
    if k == "find":
        require(1 <= len(literal) <= 63 and all(32 <= b <= 126 for b in literal), "bad literal")
        text += b": " + literal
    else:
        require(not literal, "unexpected literal")
    require(len(text) < PROMPT, "oversized prompt")
    return text
