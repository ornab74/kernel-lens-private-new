"""Finite native vocabulary for independent 8-bit grayscale pixel operations."""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256


DOMAIN = bytes(range(256))
STEPS = 4


def require(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class Fragment:
    name: str
    code: bytes
    response: bytes
    lane: tuple
    expression: str


def primitives():
    """Each fragment reads and replaces AL. Only DL and the flags may also change."""
    def op(name, raw, fn, lane, expression):
        return Fragment(name, bytes.fromhex(raw), bytes(map(fn, DOMAIN)), lane, expression)

    yield op("invert", "f6 d0", lambda x: 255-x, ("xor", 255), "255u - x")
    yield op("double", "00 c0 19 d2 08 d0", lambda x: min(255, 2*x),
             ("double",), "x > 127u ? 255u : x * 2u")
    yield op("half", "d0 e8", lambda x: x//2, ("half",), "x / 2u")
    for bits in range(1, 8):
        mask = 256-(1 << bits)
        yield op(f"clear{bits}", f"24 {mask:02x}", lambda x: x & mask,
                 ("and", mask), f"x & {mask}u")
    for bits in (1, 2, 4, 6):
        mask = (1 << bits)-1
        yield op(f"fill{bits}", f"0c {mask:02x}", lambda x: x | mask,
                 ("or", mask), f"x | {mask}u")
    for value in (4, 8, 16, 24, 32, 48, 64, 96):
        yield op(f"plus{value}", f"04 {value:02x} 19 d2 08 d0", lambda x: min(255, x+value),
                 ("add", value), f"x > {255-value}u ? 255u : x + {value}u")
        yield op(f"minus{value}", f"2c {value:02x} 19 d2 f6 d2 20 d0", lambda x: max(0, x-value),
                 ("sub", value), f"x < {value}u ? 0u : x - {value}u")


OPS = tuple(sorted(primitives(), key=lambda op: op.code))
BY_NAME = {op.name: i for i, op in enumerate(OPS)}
BY_BYTES = {op.code: i for i, op in enumerate(OPS)}
STOP = len(OPS)
require(len(BY_NAME) == len(BY_BYTES) == 30, "nonunique native alphabet")
require(all(not a.startswith(b) for a in BY_BYTES for b in BY_BYTES if a != b),
        "instruction dictionary is not prefix-free")


def recipe(*names):
    return tuple(BY_NAME[k] for k in names)


def valid(seq):
    require(type(seq) is tuple and len(seq) <= STEPS and
            all(type(i) is int and 0 <= i < STOP for i in seq), "unrecognized pixel program")


def native(seq):
    valid(seq)
    return b"".join(OPS[i].code for i in seq)


def parse(raw):
    """Only complete codewords in the finite catalogue are eligible for emission."""
    require(isinstance(raw, bytes) and len(raw) <= 8*STEPS, "oversized pixel body")
    result = []
    while raw:
        index = next((i for code, i in BY_BYTES.items() if raw.startswith(code)), None)
        require(index is not None, "outside the arithmetic vocabulary")
        result.append(index)
        raw = raw[len(OPS[index].code):]
    valid(tuple(result))
    return tuple(result)


def table(seq):
    valid(seq)
    result = DOMAIN
    for i in seq:
        result = result.translate(OPS[i].response)
    return result


def cost(seq):
    code = native(seq)
    return len(seq), len(code), code


def holdout(response):
    return int.from_bytes(sha256(b"proof/pixels/v1/"+response).digest(), "big") % 5 == 0


@lru_cache(maxsize=5)
def catalog(depth):
    """Merge equivalent prefixes. Extension cannot distinguish equivalent responses."""
    require(0 <= depth <= STEPS, "invalid synthesis depth")
    if not depth:
        return {DOMAIN: ()}
    previous = catalog(depth-1)
    found = previous.copy()
    for values, seq in previous.items():
        if len(seq) != depth-1:
            continue
        for i, op in enumerate(OPS):
            y = values.translate(op.response)
            proposal = (*seq, i)
            incumbent = found.get(y)
            if incumbent is None or (len(incumbent) == depth and cost(proposal) < cost(incumbent)):
                found[y] = proposal
    return found


def split():
    train, test = {}, {}
    for response, seq in catalog(STEPS).items():
        dest = test if len(seq) == STEPS and holdout(response) else train
        dest[response] = seq
    return train, test


def population():
    train, test = split()
    depth = Counter(map(len, train.values()))+Counter(map(len, test.values()))
    total = sum(STOP**d for d in range(STEPS+1))
    return {"programs": total, "functions": len(train)+len(test),
            "collisions": total-len(train)-len(test), "training": len(train), "held_out": len(test),
            "new_by_depth": [depth[d] for d in range(STEPS+1)]}
