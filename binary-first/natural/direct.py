"""Learned byte intervals for complete actions. No instruction selector or ISA table."""
from functools import lru_cache
import json

from elf import services, wrap
from program import validate
from shared import ENTRY, LIB, ROOT, check, filehash


class Response:
    """Predict length and bytes. Group learned bit coefficients into small lookup tables."""

    def __init__(self, weights):
        intercept = weights[0]
        self.size = intercept[0]
        self.bias = bytes(intercept[1:])
        check(len(self.bias) == self.size <= 64, "bad fitted interval width")
        check(all(len(row) == self.size+1 and not row[0] for row in weights[1:]), "bad interval coefficients")
        columns = []
        for bit in range(0, len(weights)-1, 8):
            part = weights[bit+1:bit+9]
            for column in range(1, self.size+1):
                if any(row[column] for row in part):
                    lookup = tuple(sum(row[column] for i, row in enumerate(part) if (1 << i) & value)
                                   for value in range(1 << len(part)))
                    columns.append((column-1, bit, len(lookup)-1, lookup))
        self.columns = tuple(columns)

    def predict(self, value):
        if not self.columns:
            return self.bias
        buf = bytearray(self.bias)
        for pos, bit, mask, data in self.columns:
            buf[pos] += data[(value >> bit) & mask]
        return bytes(buf)


class Model:
    """Shared operand factors plus action-specific residuals. No whole-program examples."""

    def __init__(self, weights):
        self.entry = bytes(weights["entry"])
        self.left = {key: Response(w) for key, w in weights["left"].items()}
        self.right = {key: Response(w) for key, w in weights["right"].items()}
        self.args = [{key: Response(w) for key, w in column.items()} for column in weights["arguments"]]
        self.dest = Response(weights["destination"])

    def factors(self, action):
        operands, saved, label = [], b"", None
        for kind, value in action.args:
            if kind == "l":
                label = value
            elif kind == "d":
                saved = self.dest.predict(16+value)
            else:
                # Both table and string handles are small nonnegative IDs.
                unit = self.args[len(operands)]["s" if kind == "a" else kind]
                operands.append(unit.predict(16+value if kind == "v" else value))
        return self.left[action.op], b"".join(operands), self.right[action.op], saved, label

    def isolated(self, action, guard, relative):
        l, args, r, saved, _ = self.factors(action)
        return l.predict(guard)+args+r.predict(relative)+saved

    def text(self, plan, services):
        addresses, work = [], []
        pc = ENTRY+len(self.entry)
        for a in validate(plan).code:
            addresses.append(pc)
            left, args, right, dest, label = self.factors(a)
            pc += left.size
            first = left.predict(LIB+services["limit"]-pc)
            pc += len(args)+right.size
            work.append((first+args, right, pc, dest, a.op, label))
            pc += len(dest)
        check(pc <= LIB, "program too large")
        buf = bytearray(self.entry)
        for start, right, after, dest, name, label in work:
            buf.extend(start)
            if right.columns:
                target = addresses[label] if label is not None else LIB+services[name]
                delta = target-after
                check(-(1 << 31) <= delta < (1 << 31), "relative reference")
            else:
                delta = 0
            buf.extend(right.predict(delta))
            buf.extend(dest)
        check(len(buf) == pc-ENTRY, "predicted size changed")
        return bytes(buf)


@lru_cache(maxsize=1)
def model():
    data = json.loads((ROOT/"intervals.json").read_bytes())
    check(data["abi"] == filehash(ROOT/"lib/abi.json"), "model ABI mismatch")
    return Model(data)


def image(plan):
    _, abi = services()
    return wrap(plan, model().text(plan, abi["addresses"]))
