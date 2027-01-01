"""Identify one-byte input fields and vector output bits from paired arithmetic examples."""

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
LAB = HERE.parent/"lab"
WORDS = HERE.parent/"words"
sys.path.insert(0, str(LAB))
from pixels import require  # noqa: E402
import raster  # noqa: E402


PAIRS, WRITER = HERE/"pairs.txt", HERE/"proof-lanes"
LOAD = bytes.fromhex("f30f6f07")
STORE = bytes.fromhex("f30f7f07 c3")
MAX = 515+4*8


@dataclass(frozen=True)
class Projection:
    key: str
    pattern: bytes
    varying: int | None
    bits: bytes

    @property
    def mask(self):
        return bytes(0 if i == self.varying else 255 for i in range(len(self.pattern)))

    def transform(self, word):
        require(len(word) == len(self.pattern) and
                all(a == b or i == self.varying for i, (a, b) in enumerate(zip(word, self.pattern))),
                "incorrect scalar body")
        x = 256 | (0 if self.varying is None else word[self.varying])
        out = bytearray(len(self.bits)//8)
        for i, k in enumerate(self.bits):
            out[i//8] |= ((x >> k) & 1) << (7-i%8)
        return bytes(out)


def examples():
    for line in PAIRS.read_text("ascii").splitlines():
        family, source, target = line.split()
        yield family, bytes.fromhex(source), bytes.fromhex(target)


def fit(family, observations):
    x0, y0 = observations[0]
    require(1 <= len(x0) <= 8 and 1 <= len(y0) <= 24 and
            all(len(x) == len(x0) and len(y) == len(y0) for x, y in observations), "size ambiguity")
    fields = [j for j in range(len(x0)) if len({x[j] for x, y in observations}) > 1]
    require(len(fields) <= 1 and 0 not in fields, "unsupported input variation")
    slot = fields[0] if fields else None
    xs = [(0 if slot is None else x[slot]) | 256 for x, y in observations]
    axes = (8, 9) if slot is None else range(10)
    signatures = {tuple((x >> k) & 1 for x in xs): k for k in axes}
    require(len(signatures) == len(axes), "probes do not identify all bit columns")
    picks = bytearray()
    for i in range(len(y0)):
        for b in reversed(range(8)):
            observed = tuple((y[i] >> b) & 1 for x, y in observations)
            require(observed in signatures, "output lies outside the bit hypothesis")
            picks.append(signatures[observed])
    pattern = bytes(0 if i == slot else x for i, x in enumerate(x0))
    row = Projection(family, pattern, slot, bytes(picks))
    require(all(row.transform(x) == y for x, y in observations), "lost example")
    return row


@lru_cache(maxsize=1)
def train():
    grouped = defaultdict(list)
    for family, source, target in examples():
        grouped[family].append((source, target))
    rules = [fit(k, group) for k, group in grouped.items()]
    index = {row.pattern[0]: row for row in rules}
    require(len(index) == len(rules) == 7 and sum(map(len, grouped.values())) == 19, "changed grammar")
    return index


def split(body):
    require(type(body) is bytes and len(body) <= 32, "malformed scalar body")
    rules = train()
    fragments, position = [], 0
    while position < len(body):
        require(len(fragments) < 4 and body[position] in rules, "excess or unknown scalar word")
        row = rules[body[position]]
        word = body[position:position+len(row.pattern)]
        fragments.append((word, row.transform(word)))
        position += len(word)
    return fragments


def scalar(body):
    split(body)
    return raster.header(515+len(body))+raster.stub()+b"\x89\xf8"+body+b"\xc3"


def vector(source):
    require(type(source) is bytes and 515 <= len(source) <= MAX, "unexpected size")
    body = source[514:-1]
    require(scalar(body) == source, "requires canonical grayscale filter")
    simd = LOAD+b"".join(y for _, y in split(body))+STORE
    start = raster.header(768+len(simd))+raster.stub(True)+source[512:]
    return start.ljust(768,b"\0")+simd
