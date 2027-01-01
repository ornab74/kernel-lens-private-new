"""Independent executable specification of the numeric TSV prompt language."""
import operator
from oracles import records

UINT32 = (1 << 32)-1
UINT64 = (1 << 64)-1
FILTER = {"equals": operator.eq, "exclude": operator.ne, "at least": operator.ge,
          "at most": operator.le, "below": operator.lt, "above": operator.gt}
TRANSFORM = {"plus": operator.add, "minus": operator.sub, "times": operator.mul,
             "divide": operator.floordiv, "mod": operator.mod, "mask": operator.and_,
             "or": operator.or_, "xor": operator.xor, "floor": max, "cap": min}


def oracle(spec, raw):
    column, ops, output = spec
    visits = [0]*(len(ops)+1)
    result, total = bytearray(), 0

    def invalid():
        return (2, bytes(result[:len(result)//65536*65536])), visits

    for line in records(raw):
        if len(line) > 1048576:
            return invalid()
        line = line.removesuffix(b"\r")
        parts = line.split(b"\t", column)
        if len(parts) < column:
            return invalid()
        part = parts[column-1]
        digits = part.lstrip(b"0")
        if not part.isdigit() or len(digits) > 10 or (x := int(digits or b"0")) > UINT32:
            return invalid()
        for i, (op, n) in enumerate(ops):
            visits[i] += 1
            if op in FILTER:
                if not FILTER[op](x, n):
                    break
            else:
                x = TRANSFORM[op](x, n) & UINT32
        else:
            visits[-1] += 1
            if output in ("sum", "count"):
                total += x if output == "sum" else 1
                if total > UINT64:
                    return invalid()
            else:
                result += str(x).encode()+(b"\t"+line if output == "annotate" else b"")+b"\n"
    if output in ("sum", "count"):
        result += str(total).encode()+b"\n"
    return (0, bytes(result)), visits
