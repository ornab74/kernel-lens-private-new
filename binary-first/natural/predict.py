"""Frozen, bit-feature linear predictors for instruction lengths and all bytes.

No assembler, application examples, machine-code literals or encoder in this module.
The ABI passes arguments in three integer registers and returns one integer.
"""
from functools import lru_cache
import json

from shared import ROOT, check


# Each group shares one set of responses to the numeric argument across
# its instruction types. For a slot, bits 0..2 of the byte offset are zero.
FAMILIES = {
    "single": (("base", "copy", "add", "sub", "mul", "and", "or", "xor",
                "compare", "min", "max", "tick"), 0, 0),
    "slot": (("read0", "read1", "read2", "save"), 3, 12),
    "number": (("const0", "const1", "const2"), 0, 64),
    "small": (("id0", "id1", "id2"), 0, 32),
    "fuels": (("budget",), 0, 32),
    "location": (("pool",), 0, 32),
    "relative": (("jump", "call"), 0, 32),
    "conditional": (("je", "jne", "jlt", "jle", "jgt", "jge", "exhausted"), 0, 32),
}
INDEX = {kind: (family, i) for family, (kinds, _, _) in FAMILIES.items()
         for i, kind in enumerate(kinds)}


def features(kind, value):
    name, choice = INDEX[kind]
    kinds, start, end = FAMILIES[name]
    return [int(choice == i) for i in range(len(kinds))]+[(value >> j) & 1 for j in range(start, end)]


class Predictor:
    """Evaluate the learned affine response, grouping independent bit additions."""

    def __init__(self, weights):
        self.fixed, self.tables, self.widths = {}, {}, {}
        for group, (kinds, first, last) in FAMILIES.items():
            block = weights[group]
            check(len(block) == len(kinds)+last-first and all(len(r) == 16 for r in block), "weights")
            basis = block[len(kinds):]
            # A length is itself learned. Check that toggling data bits cannot
            # change it. Cache every combination of each independent 8-bit slice.
            check(all(r[0] == 0 for r in basis), "operand-dependent instruction size")
            lookup = []
            for bit in range(0, len(basis), 8):
                rows = basis[bit:bit+8]
                columns = []
                for j in range(1, 16):
                    if any(row[j] for row in rows):
                        table = [sum(row[j] for k, row in enumerate(rows) if (x >> k) & 1)
                                 for x in range(1 << len(rows))]
                        columns.append((j-1, table))
                lookup.append((first+bit, (1 << len(rows))-1, columns))
            for k, row in zip(kinds, block[:len(kinds)], strict=True):
                check(1 <= row[0] <= 15 and not any(row[row[0]+1:]), "instruction width")
                self.widths[k] = row[0]
                self.fixed[k] = bytes(row[1:row[0]+1])
                self.tables[k] = tuple(lookup)

    def word(self, kind, value=0):
        fixed, add = self.fixed[kind], self.tables[kind]
        if not add:
            check(value == 0, "unexpected operand")
            return fixed
        a = bytearray(fixed)
        for shift, mask, columns in add:
            x = (value >> shift) & mask
            for i, table in columns:
                a[i] += table[x]
        return bytes(a)


@lru_cache(maxsize=1)
def predictor():
    return Predictor(json.loads((ROOT/"weights.json").read_bytes()))
