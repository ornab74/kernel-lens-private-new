"""Literal Linux x86-64 file layout for the teachers and the fixed predictor.

Only the trainer and tests import this module. The shipped writer contains
numerical inference, prompt recognition and output, with no instruction builder.
"""
from struct import pack
from language import require


ENTRY = 320
PAGE = 4096


def u32(n):
    return pack("<I", n)


def header(size, bss):
    """Static position-independent ELF. RX code, R data, RW zero fill, NX stack."""
    mem = (size + PAGE - 1) & -PAGE
    require(size > PAGE and bss > 0, "empty load region")
    layout = [
        (1, 5, 0, 0, PAGE, PAGE, PAGE),
        (1, 4, PAGE, PAGE, size-PAGE, size-PAGE, PAGE),
        (1, 6, 0, mem, 0, bss, PAGE),
        (0x6474e551, 6, 0, 0, 0, 0, 16),
    ]
    lead = pack("<16sHHIQQQIHHHHHH", b"\x7fELF\x02\x01\x01", 3, 62, 1,
                ENTRY, 64, 0, 0, 64, 56, len(layout), 0, 0, 0)
    table = b"".join(pack("<IIQQQQQQ", kind, flags, off, va, va, n, m, align)
                     for kind, flags, off, va, n, m, align in layout)
    return (lead+table).ljust(ENTRY, b"\0")


class File:
    """Fill explicit byte positions. The only fixups are internal rel32 distances."""
    def __init__(self, size, bss):
        self.raw = bytearray(header(size, bss))
        self.positions = {"base": 0}
        self.fixups = []
        self.block("entry", ("4c8d3d", "base"))  # preserve the file base in r15

    def block(self, name, *parts):
        require(name not in self.positions, "duplicate position "+name)
        self.positions[name] = len(self.raw)
        self.add(*parts)

    def add(self, *parts):
        for x in parts:
            if isinstance(x, tuple):
                lead, symbol = x
                self.add(lead)
                self.fixups.append((len(self.raw), symbol))
                self.raw += bytes(4)
            elif isinstance(x, int):
                self.raw += u32(x)
            else:
                self.raw += bytes.fromhex(x) if isinstance(x, str) else x

    def finish(self, data):
        require(len(self.raw) <= PAGE, "code exceeds one page")
        for start, name in self.fixups:
            self.raw[start:start+4] = pack("<i", self.positions[name]-start-4)
        return bytes(self.raw).ljust(PAGE, b"\0") + data


def terminate(f):
    f.block("io_error", "bf01000000", ("e9", "exit"))
    f.block("invalid", "bf02000000", ("e9", "exit"))
    f.block("unavailable", "bf03000000", ("e9", "exit"))
    f.block("ok", "31ff")
    f.block("exit", "b83c000000 0f05 0f0b")
