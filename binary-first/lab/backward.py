"""Exact completion with intermediate response constraints and counterexamples."""

from functools import lru_cache

from pixels import OPS, STOP, catalog, cost, require, table


def members(bits):
    while bits:
        low = bits & -bits
        yield low.bit_length()-1
        bits ^= low


def changes(values):
    return (i for i in range(1, 256) if values[i] != values[i-1])


class Index:
    """A dictionary of prefixes and suffixes. No composition longer than two is indexed."""

    def __init__(self):
        self.curves = sorted(catalog(2), key=lambda y: cost(catalog(2)[y]))
        self.code = [catalog(2)[y] for y in self.curves]
        self.all = (1 << len(self.code))-1
        self.varies = [0]*256
        self.produces = [0]*256
        self.preimage = [[0]*256 for _ in range(256)]
        for i, curve in enumerate(self.curves):
            bit = 1 << i
            for x in changes(curve):
                self.varies[x] |= bit
            for x, y in enumerate(curve):
                self.produces[y] |= bit
                self.preimage[x][y] |= bit

    def solve(self, target, scores=None):
        require(isinstance(target, bytes) and len(target) == 256, "expected one 256-value curve")
        prefixes, suffixes = self.all, self.all
        for x in changes(target):
            prefixes &= self.varies[x]
        for y in set(target):
            suffixes &= self.produces[y]
        order = list(members(prefixes))
        if scores is not None:
            value = [dict(enumerate(head.tolist())) for head in scores[:2]]

            def priority(i):
                a, b = (self.code[i]+(STOP, STOP))[:2]
                return -(value[0][a]+value[1][b])
            order.sort(key=priority)
        visits = attempts = 0
        for i in order:
            visits += 1
            prefix = self.curves[i]
            remaining = suffixes
            while remaining:
                j = (remaining & -remaining).bit_length()-1
                attempts += 1
                obs = prefix.translate(self.curves[j])
                if obs == target:
                    program = self.code[i]+self.code[j]
                    require(table(program) == target, "invalid completion")
                    return program, visits, attempts
                witness = next(x for x in range(256) if target[x] != obs[x])
                remaining &= self.preimage[prefix[witness]][target[witness]]
        return None, visits, attempts


@lru_cache(maxsize=1)
def index():
    return Index()


def substitute(seq, response):
    """Search the one-instruction neighborhood without assuming the changed position."""
    if table(seq) == response:
        return seq
    for k in range(len(seq)):
        for i in range(len(OPS)):
            attempt = (*seq[:k], i, *seq[k+1:])
            if table(attempt) == response:
                return attempt
    return None
