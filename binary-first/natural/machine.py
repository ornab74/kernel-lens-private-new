"""Independent small-step evaluator for ordinary, bounded test cases."""
import re
from shared import check
from program import validate

LIMIT = 1 << 63
SPACE = b" \t\n\v\f\r"


def wrap(n):
    return (n+LIMIT) % (LIMIT*2)-LIMIT


class Invalid(Exception):
    pass


def evaluate(plan, data, budget=2_000_000):
    """Return (status, output). Exhausting evaluator resources raises, never passes."""
    validate(plan)
    check(len(data) <= 16*1024**2, "input too big for reference")
    words = list(plan.strings)
    interned = {s: i for i, s in enumerate(words)}
    ram = [0]*256
    tables = [{} for _ in range(16)]
    size = sum(map(len, words))
    cursor, pc = 0, 0
    out = bytearray()

    def ident(b):
        nonlocal size
        if b not in interned:
            size += len(b)
            check(size <= 80*1024**2 and len(words) < 2**21, "reference string limit")
            interned[b] = len(words)
            words.append(b)
        return interned[b]

    def text(x):
        if not 0 <= x < len(words):
            raise Invalid
        return words[x]

    def number(s):
        if not re.fullmatch(rb"[+-]?[0-9]+", s):
            return None
        plain = s.lstrip(b"+-").lstrip(b"0")
        if len(plain) > 19:
            return None
        n = int(plain or b"0") * (-1 if s.startswith(b"-") else 1)
        return n if -LIMIT <= n < LIMIT else None

    try:
        for _ in range(budget):
            action = plan.code[pc]
            op = action.op
            pc += 1
            args = [ram[x] if k == "v" else x for k, x in action.args]
            dest = args.pop(0) if action.args and action.args[0][0] == "d" else None
            x, y, z = (args+[0, 0, 0])[:3]
            if op == "stop":
                return 0, bytes(out)
            if op == "invalid":
                raise Invalid
            if op == "jump":
                pc = x
                continue
            if op.startswith("j"):
                if {"je": x == y, "jne": x != y, "jlt": x < y, "jle": x <= y,
                    "jgt": x > y, "jge": x >= y}[op]:
                    pc = z
                continue
            if op in ("load", "store"):
                if not 0 <= y < 2097152:
                    raise Invalid
                if op == "store":
                    tables[x][y] = z
                    continue
                result = tables[x].get(y, 0)
            elif op in ("set", "add", "sub", "mul", "or", "xor", "and", "min", "max"):
                result = {"set": x, "add": x+y, "sub": x-y, "mul": x*y, "or": x|y,
                          "xor": x^y, "and": x&y, "min": min(x,y), "max": max(x,y)}[op]
            elif op in ("div", "mod"):
                if not y:
                    raise Invalid
                q = abs(x)//abs(y)*(-1 if (x < 0) != (y < 0) else 1)
                result = q if op == "div" else x-y*q
            elif op == "size":
                result = len(data)
            elif op == "byte":
                result = data[x] if 0 <= x < len(data) else -1
            elif op == "line":
                if cursor == len(data):
                    result = -1
                else:
                    n = data.find(b"\n", cursor)
                    if n < 0:
                        n = len(data)
                    result = ident(data[cursor:n].removesuffix(b"\r"))
                    cursor = min(len(data), n+1)
            elif op == "token":
                while cursor < len(data) and data[cursor] in SPACE:
                    cursor += 1
                start = cursor
                while cursor < len(data) and data[cursor] not in SPACE:
                    cursor += 1
                result = ident(data[start:cursor]) if start < cursor else -1
            elif op in ("int", "isint"):
                n = number(text(x))
                if op == "int" and n is None:
                    raise Invalid
                result = int(n is not None) if op == "isint" else n
            elif op == "len":
                result = len(text(x))
            elif op == "char":
                s = text(x)
                result = s[y] if 0 <= y < len(s) else -1
            elif op == "cmp":
                result = (text(x) > text(y))-(text(x) < text(y))
            elif op in ("part", "fields"):
                s, sep = text(x), text(y)
                if len(sep) > 1:
                    raise Invalid
                check(len(s) <= 2**20, "reference split limit")
                parts = s.split(sep or None)
                result = len(parts) if op == "fields" else ident(parts[z]) if 0 <= z < len(parts) else -1
            elif op == "str":
                result = ident(str(x).encode())
            elif op == "cat":
                result = ident(text(x)+text(y))
            elif op == "lower":
                result = ident(text(x).lower())
            elif op == "trim":
                result = ident(text(x).strip(SPACE))
            elif op == "find":
                if z < 0:
                    raise Invalid
                result = text(x).find(text(y), z)
            elif op == "slice":
                if y < 0 or z < 0:
                    raise Invalid
                result = ident(text(x)[y:y+z])
            elif op in ("put", "emit", "nl", "print"):
                if op == "put" and not 0 <= x <= 255:
                    raise Invalid
                out.extend(bytes([x]) if op == "put" else b"\n" if op == "nl" else text(x)
                           if op == "emit" else str(x).encode())
                check(len(out) <= 32*1024**2, "reference output limit")
                continue
            else:
                raise ValueError("unimplemented action "+op)
            ram[dest] = wrap(result)
    except Invalid:
        return 2, bytes(out[:len(out)//65536*65536])
    raise ValueError("reference step budget expired")
