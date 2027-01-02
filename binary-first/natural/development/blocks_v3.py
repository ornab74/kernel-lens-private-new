"""Resolve structured branch destinations in a model response. No Python code execution."""
import re

from program import Refusal, parse
from shared import OPS, check

INVERT = {"==": "jne", "!=": "je", ">=": "jlt", "<=": "jgt", "<": "jge", ">": "jle"}
ALU = {"+": "add", "-": "sub", "*": "mul", "/": "div", "%": "mod", "&": "and", "|": "or", "^": "xor"}
RETURNS = {"token": 0, "line": 0, "size": 0, "int": 1, "isint": 1, "str": 1, "byte": 1, "len": 1,
           "lower": 1, "trim": 1, "min": 2, "max": 2, "fields": 2, "char": 2, "cmp": 2, "cat": 2,
           "part": 3, "find": 3, "slice": 3}
OUTPUT = {"print": 1, "put": 1, "emit": 1, "nl": 0}
LEXER = re.compile(r'"(?:[^"\\\n]|\\.)*"|[A-Za-z_][A-Za-z_0-9]*|-?\d+|==|!=|<=|>=|[+\-*/%&|^<>{}(),=\[\]]', re.ASCII)


def split(line):
    parts, pos = [], 0
    for m in LEXER.finditer(line):
        check(not line[pos:m.start()].strip(), "unknown symbol")
        parts.append(m.group())
        pos = m.end()
    check(parts and not line[pos:].strip(), "bad action")
    return parts


def call(tokens, choices):
    op = tokens[0]
    check(op in choices and len(tokens) >= 3 and tokens[1] == "(" and tokens[-1] == ")", "unknown operation")
    args = tokens[2:-1]
    check(len(args) == max(0, 2*choices[op]-1) and all(a == "," for a in args[1::2]),
          f"expected {choices[op]} arguments for {op}")
    return [op]+args[::2]


def ordinary(t):
    if t[0] in ("invalid", "stop") and len(t) == 1:
        return t
    if len(t) >= 3 and t[1] == "=":
        dst, rhs = t[0], t[2:]
        if len(rhs) == 1:
            return ["set", dst, rhs[0]]
        if len(rhs) == 3 and rhs[1] in ALU:
            return [ALU[rhs[1]], dst, rhs[0], rhs[2]]
        if len(rhs) == 4 and rhs[1] == "[" and rhs[3] == "]":
            return ["load", dst, rhs[0], rhs[2]]
        op, *args = call(rhs, RETURNS)
        return [op, dst, *args]
    if len(t) == 6 and t[1] == "[" and t[3:5] == ["]", "="]:
        return ["store", t[0], t[2], t[5]]
    return call(t, OUTPUT)


def native(answer):
    """The model names one operation per line. Only block syntax needs branch resolution."""
    check(isinstance(answer, str) and len(answer.encode()) <= 48000, "response length")
    lines = [line.strip() for line in answer.split("\n") if line.strip()]
    if len(lines) == 1 and lines[0] in ("UNSUPPORTED", "CLARIFY"):
        raise Refusal(lines[0])
    check(3 <= len(lines) <= OPS*2 and lines[0] == "PROGRAM" and lines[-1] == "END", "incomplete response")
    stack, code = [], ["PROGRAM"]
    for i, line in enumerate(lines[1:-1], 2):
        try:
            t = split(line)
            if t[0] in ("if", "while") and t[-1] == "{":
                check(len(stack) < 48, "nesting too deep")
                again, finish = f"at_{i}", f"end_{i}"
                stack.append((t[0], again, finish))
                if t[0] == "while":
                    code.append(again+":")
                if t == ["while", "true", "{"]:
                    continue
                check(len(t) == 5 and t[2] in INVERT, "expected a simple comparison")
                code.append(" ".join([INVERT[t[2]], t[1], t[3], finish]))
            elif t == ["}", "else", "{"]:
                check(stack and stack[-1][0] == "if", "else without if")
                _, _, old = stack.pop()
                finish = f"end_{i}"
                code.extend(["jump "+finish, old+":"])
                stack.append(("else", "", finish))
            elif t == ["}"]:
                check(stack, "unmatched closing brace")
                kind, again, finish = stack.pop()
                if kind == "while":
                    code.append("jump "+again)
                code.append(finish+":")
            elif t in (["break"], ["continue"]):
                loop = next((s for s in reversed(stack) if s[0] == "while"), None)
                check(loop, "loop control outside loop")
                code.append("jump "+loop[2 if t[0] == "break" else 1])
            else:
                code.append(" ".join(ordinary(t)))
        except ValueError as err:
            raise ValueError(f"line {i}: {err}") from err
    check(not stack, "unclosed block")
    return "\n".join(code+["stop", "END"])


def proposal(answer):
    return parse(native(answer))
