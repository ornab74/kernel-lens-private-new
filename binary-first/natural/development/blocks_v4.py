"""Resolve branches and order nested operations named by the model. No Python code execution."""
import re

from program import IDENT, Refusal, parse
from shared import OPS, check

INVERT = {"==": "jne", "!=": "je", ">=": "jlt", "<=": "jgt", "<": "jge", ">": "jle"}
ALU = {"+": "add", "-": "sub", "*": "mul", "/": "div", "%": "mod", "&": "and", "|": "or", "^": "xor"}
RETURNS = {"token": 0, "line": 0, "size": 0, "int": 1, "isint": 1, "str": 1, "byte": 1, "len": 1,
           "lower": 1, "trim": 1, "min": 2, "max": 2, "fields": 2, "char": 2, "cmp": 2, "cat": 2,
           "part": 3, "find": 3, "slice": 3}
OUTPUT = {"print": 1, "put": 1, "emit": 1, "nl": 0}
LEXER = re.compile(r'"(?:[^"\\\n]|\\.)*"|[A-Za-z_][A-Za-z_0-9]*|\d+|==|!=|<=|>=|[+\-*/%&|^<>{}(),=\[\]]', re.ASCII)


def split(line):
    parts, pos = [], 0
    for m in LEXER.finditer(line):
        check(not line[pos:m.start()].strip(), "unknown symbol")
        parts.append(m.group())
        pos = m.end()
    check(parts and not line[pos:].strip(), "bad action")
    return parts



PRECEDENCE = {"|": 1, "^": 2, "&": 3, "+": 4, "-": 4, "*": 5, "/": 5, "%": 5}


class Line:
    """The response cannot supply opcodes, pointer values or call addresses."""

    def __init__(self, line, code):
        self.tokens = split(line)
        self.i = 0
        self.code = code
        self.temp_count = 0
        check(len(self.tokens) <= 240 and all(not t.startswith("__p") for t in self.tokens),
              "too many operands or reserved name")

    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def take(self):
        word = self.peek()
        check(word is not None, "missing operand")
        self.i += 1
        return word

    def eat(self, literal):
        if self.peek() == literal:
            self.i += 1
            return True
        return False

    def need(self, literal):
        check(self.eat(literal), "expected "+literal)

    def temporary(self, op, *args):
        self.temp_count += 1
        name = "__p"+str(self.temp_count)
        self.code.append(" ".join([op, name, *args]))
        return name

    def component(self, depth):
        check(depth <= 16, "nested value limit")
        negative = self.eat("-")
        t = self.take()
        if t == "(":
            value = self.expr(0, depth+1)
            self.need(")")
        elif t in ("true", "false"):
            value = str(int(t == "true"))
        elif t.startswith('"') or t.isascii() and t.isdigit():
            value = t
        else:
            check(IDENT.fullmatch(t), "invalid variable")
            if self.eat("("):
                check(t in RETURNS, "unknown input or value operation "+t)
                args = []
                for j in range(RETURNS[t]):
                    if j:
                        self.need(",")
                    args.append(self.expr(0, depth+1))
                self.need(")")
                value = self.temporary(t, *args)
            elif self.eat("["):
                index = self.expr(0, depth+1)
                self.need("]")
                value = self.temporary("load", t, index)
            else:
                value = t
        if not negative:
            return value
        return "-"+value if value.isdigit() else self.temporary("sub", "0", value)

    def expr(self, precedence=0, depth=0):
        left = self.component(depth)
        while self.peek() in ALU and PRECEDENCE[self.peek()] >= precedence:
            symbol = self.take()
            right = self.expr(PRECEDENCE[symbol]+1, depth+1)
            left = self.temporary(ALU[symbol], left, right)
        return left

    def condition(self, target):
        a = self.expr()
        if self.peek() in INVERT:
            jump = INVERT[self.take()]
            b = self.expr()
        else:
            jump, b = "je", "0"
        self.need("{")
        self.code.append(" ".join((jump, a, b, target)))

    def ordinary(self):
        left = self.take()
        if left in ("stop", "invalid") and self.peek() is None:
            self.code.append(left)
        elif left in OUTPUT and self.eat("("):
            if left != "nl":
                x = self.expr()
                # A direct string literal has its own unambiguous type.
                op = "emit" if left == "print" and x.startswith('"') else left
                self.code.append(op+" "+x)
            else:
                self.code.append(left)
            self.need(")")
        else:
            check(IDENT.fullmatch(left) and left not in ("true", "false"), "invalid destination")
            index = None
            if self.eat("["):
                index = self.expr()
                self.need("]")
            self.need("=")
            start = len(self.code)
            result = self.expr()
            if index is not None:
                self.code.append(" ".join(["store", left, index, result]))
            elif len(self.code) > start and result.startswith("__p"):
                # Assign the last result directly, without an extra copy.
                words = self.code[-1].split(" ", 2)
                check(words[1] == result, "value location")
                words[1] = left
                self.code[-1] = " ".join(words)
            else:
                self.code.append(" ".join(["set", left, result]))


def native(answer):
    """Resolve each branch and temporary under a fixed, bounded ABI."""
    check(isinstance(answer, str) and len(answer.encode()) <= 48000, "response length")
    lines = [line.strip() for line in answer.split("\n") if line.strip()]
    if len(lines) == 1 and lines[0] in ("UNSUPPORTED", "CLARIFY"):
        raise Refusal(lines[0])
    check(3 <= len(lines) <= OPS*2 and lines[0] == "PROGRAM" and lines[-1] == "END", "incomplete response")
    stack, code = [], ["PROGRAM"]
    for i, line in enumerate(lines[1:-1], 2):
        try:
            stream = Line(line, code)
            t = stream.tokens
            if t[0] in ("if", "while") and t[-1] == "{":
                check(len(stack) < 48, "nesting too deep")
                again, finish = f"at_{i}", f"end_{i}"
                stack.append((t[0], again, finish))
                if t[0] == "while":
                    code.append(again+":")
                if t == ["while", "true", "{"]:
                    continue
                stream.take()
                stream.condition(finish)
            elif t == ["}", "else", "{"]:
                check(stack and stack[-1][0] == "if", "else without if")
                _, _, old = stack.pop()
                finish = f"end_{i}"
                code.extend(["jump "+finish, old+":"])
                stack.append(("else", "", finish))
                continue
            elif t == ["}"]:
                check(stack, "unmatched closing brace")
                kind, again, finish = stack.pop()
                if kind == "while":
                    code.append("jump "+again)
                code.append(finish+":")
                continue
            elif t in (["break"], ["continue"]):
                loop = next((s for s in reversed(stack) if s[0] == "while"), None)
                check(loop, "loop control outside loop")
                code.append("jump "+loop[2 if t[0] == "break" else 1])
                continue
            else:
                stream.ordinary()
            check(stream.peek() is None, "extra tokens in operation")
            check(len(code) <= OPS*3, "too many operations")
        except ValueError as err:
            raise ValueError(f"line {i}: {err}") from err
    check(not stack, "unclosed block")
    return "\n".join(code+["stop", "END"])


def proposal(answer):
    return parse(native(answer))
