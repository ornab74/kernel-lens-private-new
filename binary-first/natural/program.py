"""Strict operand grammar for the model's native actions. Contains no application generator."""
from dataclasses import dataclass
import json
import re

from shared import OPS, Reject, check


class Refusal(Reject):
    pass


BINARY = {"add", "sub", "mul", "min", "max", "and", "or", "xor"}
BRANCH = {"je", "jne", "jlt", "jle", "jgt", "jge"}
SIG = {**{op: "dvv" for op in BINARY | {"div", "mod", "cat", "cmp", "char", "fields"}},
       **{op: "dv" for op in "set byte len lower trim int isint str".split()},
       **{op: "d" for op in ("size", "line", "token")},
       **{op: "dvvv" for op in ("slice", "part", "find")},
       **{op: "v" for op in ("print", "put", "emit")},
       **{op: "vvl" for op in BRANCH}, "jump": "l", "load": "dav", "store": "avv",
       "stop": "", "invalid": "", "nl": ""}
IDENT = re.compile(r"[A-Za-z_][A-Za-z_0-9]{0,62}\Z", re.ASCII)
NUMBER = re.compile(r"-?[0-9]{1,20}\Z", re.ASCII)
TOKEN = re.compile(r'"(?:[^"\\\n]|\\.)*"|[^ \t"\n]+')


@dataclass(frozen=True)
class Action:
    op: str
    args: tuple


@dataclass(frozen=True)
class Plan:
    code: tuple
    strings: tuple


def validate(plan):
    check(0 < len(plan.code) <= OPS and plan.code[-1].op in ("stop", "invalid"), "expected final stop or invalid")
    strings = plan.strings
    check(strings and strings[0] == b"" and len(set(strings)) == len(strings) and
          all(len(s) <= 4096 for s in strings) and sum(len(s)+4 for s in strings) <= 60000, "literal pool")
    assigned, used, literal, tables = set(), set(), set(), set()
    for action in plan.code:
        op = action.op
        check(op in SIG, "unknown operation")
        sig = SIG[op]
        check(len(sig) == len(action.args), "wrong number of arguments")
        for char, (k, n) in zip(sig, action.args, strict=True):
            check(type(n) is int, "operand value")
            if char == "v":
                check(k in ("v", "n", "s"), "value operand")
            else:
                check(char == k, "operand kind")
            if k in ("d", "v"):
                check(0 <= n < 256, "variable limit")
                (assigned if k == "d" else used).add(n)
            elif k == "l":
                check(0 <= n < len(plan.code), "bad destination")
            elif k == "s":
                check(0 <= n < len(strings), "string id")
                literal.add(n)
            elif k == "a":
                check(0 <= n < 16, "array limit")
                tables.add(n)
            else:
                check(-(1 << 63) <= n < (1 << 63), "integer outside int64")
    check(used <= assigned, "a variable is read but never assigned")
    check(assigned == set(range(len(assigned))) and tables == set(range(len(tables))), "noncanonical indices")
    check(literal | {0} == set(range(len(strings))), "unreferenced literal")
    return plan


def tokens(line):
    result, pos = [], 0
    for match in TOKEN.finditer(line):
        check((match.start() == 0 or match.start() > pos) and not line[pos:match.start()].strip(" \t"),
              "separate operands with spaces")
        result.append(match.group())
        pos = match.end()
    check(pos == len(line) and result, "malformed operand or unclosed string")
    return result


def parse(answer):
    check(isinstance(answer, str) and len(answer.encode()) <= 48000, "response length")
    lines = [s.strip() for s in answer.split("\n") if s.strip()]
    if len(lines) == 1 and lines[0] in ("UNSUPPORTED", "CLARIFY"):
        raise Refusal(lines[0])
    check(len(lines) >= 3 and lines[0] == "PROGRAM" and lines[-1] == "END",
          "expected just PROGRAM, native actions and END")
    labels, variables, tables, strings = {}, {}, {}, {b"": 0}
    pending, writes, reads = [], set(), set()
    for number, line in enumerate(lines[1:-1], 2):
        try:
            if line.endswith(":"):
                name = line[:-1]
                check(IDENT.fullmatch(name) and name not in labels, "bad or repeated label")
                labels[name] = len(pending)
                continue
            op, *args = tokens(line)
            check(op in SIG, "unknown action "+op[:30])
            check(len(args) == len(SIG[op]), f"{op} requires {len(SIG[op])} arguments")
            fields = []
            for ch, word in zip(SIG[op], args, strict=True):
                if ch == "v" and word.startswith('"'):
                    raw = json.loads(word).encode("utf-8")
                    fields.append(("s", strings.setdefault(raw, len(strings))))
                elif ch == "v" and NUMBER.fullmatch(word):
                    fields.append(("n", int(word)))
                else:
                    check(IDENT.fullmatch(word), "expected simple name, found "+word[:32])
                    if ch == "l":
                        fields.append(("l", word))
                    elif ch == "a":
                        fields.append(("a", tables.setdefault(word, len(tables))))
                    else:
                        (writes if ch == "d" else reads).add(word)
                        fields.append((ch, variables.setdefault(word, len(variables))))
            pending.append((op, fields))
            check(len(pending) <= OPS, "too many actions")
        except ValueError as exc:
            raise Reject(f"line {number}: {exc}") from exc
    check(reads <= writes, "unassigned variables "+", ".join(sorted(reads-writes)[:5]))
    code = []
    for op, fields in pending:
        for key, word in fields:
            if key == "l":
                check(word in labels, "missing label "+str(word))
        code.append(Action(op, tuple((k, labels[x] if k == "l" else x) for k, x in fields)))
    return validate(Plan(tuple(code), tuple(strings)))


def display(plan):
    """Show exactly what was decoded. Original names and comments are absent."""
    targets = {x for a in plan.code for k, x in a.args if k == "l"}

    def value(kind, n):
        if kind == "s":
            return json.dumps(plan.strings[n].decode("utf-8"))
        return {"l": "L", "d": "v", "a": "A", "v": "v", "n": ""}[kind]+str(n)

    lines = ["PROGRAM"]
    for i, action in enumerate(plan.code):
        if i in targets:
            lines.append(f"L{i}:")
        lines.append(" ".join([action.op, *(value(k, x) for k, x in action.args)]))
    return "\n".join(lines+["END", ""])
