"""Fuse the learned text and vector selectors. Accept only uniform copies or constants."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import sys
import tarfile


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"lanes"))
import lanes  # noqa: E402
from lanes import WORDS, LAB, require  # noqa: E402
sys.path.insert(0, str(WORDS))
import fit  # noqa: E402


MAX_LINES = 256
MEMBER = 512+1024
TRAILER = bytes(1024)
MAX_INPUT = MAX_LINES*(fit.LIMIT+1)
WRITER = HERE/"proof-batch"


@dataclass(frozen=True)
class Body:
    fixed: bytes
    copies: tuple[int, ...]

    def render(self, operand):
        require(bool(self.copies) == (operand is not None), "missing or unexpected number")
        if operand is None:
            return self.fixed
        require(type(operand) is int and 1 <= operand <= 255, "bad number")
        out = bytearray(self.fixed)
        for i in self.copies:
            out[i] = operand
        return bytes(out)


def collapse(selectors):
    """Selectors and output bits are little-endian inside each byte here."""
    require(0 < len(selectors) <= 192 and len(selectors)%8 == 0, "bad bit count")
    fixed, copies = bytearray(), []
    for i in range(0,len(selectors),8):
        column = selectors[i:i+8]
        if tuple(column) == tuple(range(8)):
            copies.append(i//8)
            fixed.append(0)
        else:
            require(set(column) <= {8,9}, "requires a partial byte projection")
            fixed.append(sum(int(k == 8) << b for b,k in enumerate(column)))
    return Body(bytes(fixed), tuple(copies))


def fuse(field):
    scalar = collapse(field.selectors[:8*field.size])
    require(scalar.fixed[0] in lanes.train(), "unknown arithmetic family")
    vector = lanes.train()[scalar.fixed[0]]
    slots = () if vector.varying is None else (vector.varying,)
    require(scalar.fixed == vector.pattern and scalar.copies == slots and field.numeric == bool(slots),
            "incompatible operand or pattern")
    inputs = list(range(10))
    if slots:
        p = 8*slots[0]
        inputs[:8] = field.selectors[p:p+8]
    # The second map uses the opposite bit order within each octet.
    bits = [inputs[vector.bits[i ^ 7]] for i in range(len(vector.bits))]
    packed = collapse(bits)
    require(not slots and not packed.copies or
            slots and len(packed.copies) == 4 and
            packed.copies == tuple(range(packed.copies[0], packed.copies[0]+4)),
            "packed copies must form one word")
    return scalar, packed


@lru_cache(maxsize=1)
def model():
    original = fit.train()
    result = {k:fuse(field) if field else None for k,field in original.items()}
    require(len(result) == 32 and sum(bool(x) for x in result.values()) == 15, "vocabulary")
    for name, field in original.items():
        if field is None:
            continue
        scalar, packed = result[name]
        for n in range(1, 256) if field.numeric else (None,):
            word = field.predict(n)
            require(word == scalar.render(n) and lanes.split(word) == [(word, packed.render(n))],
                    "composition differs from original models")
    return result


def image(request):
    """Independent reference for the fused table. Make scalar and packed arithmetic together."""
    terms = model()
    tail, wide = bytearray(), bytearray()
    field, number, count = None, None, 0
    for token in fit.tokenize(request)+["then"]:
        if token == "then":
            require(count < 4 and field is not None, "invalid clause")
            tail.extend(field[0].render(number))
            wide.extend(field[1].render(number))
            field, number, count = None, None, count+1
        elif token.isdigit():
            require(number is None and not token.startswith("0"), "invalid operand")
            number = int(token)
        else:
            require(token in terms, "unknown word")
            if terms[token]:
                require(field is None, "excess operation")
                field = terms[token]
    scalar = b"\x89\xf8"+tail+b"\xc3"
    vector = lanes.LOAD+wide+lanes.STORE
    return ((fit.raster.header(768+len(vector))+fit.raster.stub(True)+scalar).ljust(768,b"\0")
            +vector)


def member(i, elf):
    require(1 <= i <= MAX_LINES and 777 <= len(elf) <= 869, "bad archive member")
    item = tarfile.TarInfo(f"filter-{i:03}")
    item.mode = 0o700
    item.size = len(elf)
    return item.tobuf(format=tarfile.USTAR_FORMAT)+elf.ljust(1024,b"\0")


def archive(data):
    require(type(data) is bytes and 0 < len(data) <= MAX_INPUT, "bad request length")
    rows = data.removesuffix(b"\n").split(b"\n")
    require(1 <= len(rows) <= MAX_LINES, "bad batch size")
    return b"".join(member(i,image(row)) for i,row in enumerate(rows,1))+TRAILER
