"""Independent static x86-64 reader for Proof's restricted ABI. Never executes input.

The verifier does not import the numerical predictor, writer or language model.
The constants here identify the allowed instruction encodings, including each
memory access and every termination and branch check.
"""
from functools import lru_cache
from struct import unpack_from

from program import Action, BRANCH, Plan, SIG, validate
from shared import DATA, ENTRY, LIB, MAX_FILE, OPS, STEPS, check, library, Reject, sha

BINARY = {bytes.fromhex(code): op for op, code in [
    ("add", "4801f0"), ("sub", "4829f0"), ("mul", "480fafc6"), ("and", "4821f0"),
    ("or", "4809f0"), ("xor", "4831f0"), ("min", "4839f7480f4fc6"), ("max", "4839f7480f4cc6")]}
CONDITIONS = {0x84: "je", 0x85: "jne", 0x8c: "jlt", 0x8e: "jle", 0x8f: "jgt", 0x8d: "jge"}
FORM = (b"\x7fELF\x02\x01\x01"+bytes(9), 3, 62, 1, ENTRY, 64, 0, 0, 64, 56, 5, 0, 0, 0)


@lru_cache(maxsize=1)
def known():
    lib, meta = library()
    functions = {LIB+addr: key for key, addr in meta["addresses"].items()}
    check(len(functions) == len(meta["addresses"]), "ambiguous library")
    return lib, meta, functions


def sections(raw):
    check(isinstance(raw, bytes) and DATA <= len(raw) <= MAX_FILE, "size or format")
    check(unpack_from("<16sHHIQQQIHHHHHH", raw) == FORM, "ELF header")
    rows = [unpack_from("<IIQQQQQQ", raw, 64+56*i) for i in range(5)]
    lib, meta, _ = known()
    head, size = rows[0][5], rows[1][5]
    t = (head+4095) & ~4095
    s = t+((size+4095) & ~4095)
    ram = LIB+meta["state_address"]
    check(DATA+4 <= head < ENTRY and 0 < size < LIB-ENTRY and s+len(lib) == len(raw), "layout")
    check(rows == [(1, 4, 0, 0, 0, head, head, 4096),
                   (1, 5, t, ENTRY, ENTRY, size, size, 4096),
                   (1, 5, s, LIB, LIB, len(lib), len(lib), 4096),
                   (1, 6, 0, ram, ram, 0, meta["state_bytes"], 4096),
                   (0x6474e551, 6, 0, 0, 0, 0, 0, 16)], "unexpected ELF segments or permissions")
    check(not any(raw[344:DATA]) and not any(raw[head:t]) and not any(raw[t+size:s]), "padding")
    check(raw[s:] == lib, "unknown support library")
    return raw[DATA:head], raw[t:t+size]


def literals(data):
    n, = unpack_from("<I", data)
    check(n <= 3*OPS, "literal count")
    pos, result = 4, [b""]
    for i in range(n):
        check(pos+4 <= len(data), "truncated string size")
        length, = unpack_from("<I", data, pos)
        pos += 4
        check(1 <= length <= 4096 and pos+length <= len(data), "string bounds")
        text = data[pos:pos+length]
        text.decode("utf-8")
        result.append(text)
        pos += length
    check(pos == len(data), "excess data")
    return tuple(result)


class Cursor:
    def __init__(self, text):
        self.text = text
        self.i = 0

    def eat(self, data):
        if self.text.startswith(data, self.i):
            self.i += len(data)
            return True
        return False

    def take(self, k, signed=False):
        nxt = self.i+k
        check(nxt <= len(self.text), "truncated operand")
        result = int.from_bytes(self.text[self.i:nxt], "little", signed=signed)
        self.i = nxt
        return result

    def relative(self):
        delta = self.take(4, True)
        return ENTRY+self.i+delta

    def slot(self):
        offset = self.take(4)
        check(128 <= offset < 2176 and not offset % 8, "invalid cell address")
        return offset//8-16

    def values(self):
        args = []
        for code in (0xbf, 0xbe, 0xba):
            if self.eat(bytes([0x48, code])):
                args.append(("n", self.take(8, True)))
            elif self.eat(bytes([code])):
                args.append(("s", self.take(4)))
            elif self.eat(bytes([0x49, 0x8b, {0xbf: 0xbf, 0xbe: 0xb7, 0xba: 0x97}[code]])):
                args.append(("v", self.slot()))
            else:
                break
        return args

    def decode(self):
        _, _, functions = known()
        check(self.eat(b"\x48\x8d\x3d") and self.relative() == DATA and self.eat(b"\xe8") and
              functions.get(self.relative()) == "start", "entry")
        check(self.eat(b"\x49\x89\xc7\x41\xbe") and self.take(4) == STEPS, "entry state")
        starts, records = {}, []
        while self.i < len(self.text):
            check(len(records) < OPS, "action limit")
            starts[ENTRY+self.i] = len(records)
            conditional = self.eat(b"\x41\x83\xee\x01")
            if conditional:
                check(self.eat(b"\x0f\x82") and functions.get(self.relative()) == "limit", "missing fuel guard")
            args = self.values()
            if conditional:
                if self.eat(b"\xe9"):
                    op = "jump"
                else:
                    check(self.eat(b"\x48\x39\xf7\x0f"), "branch test")
                    op = CONDITIONS.get(self.take(1))
                    check(op in BRANCH, "branch condition")
                args.append(("l", self.relative()))
            elif self.eat(b"\xe8"):
                op = functions.get(self.relative())
                check(op in SIG and op not in BRANCH, "unknown or misplaced service call")
            elif self.eat(b"\x48\x89\xf8"):
                op = "set"
                for data, key in BINARY.items():
                    if self.eat(data):
                        op = key
                        break
            else:
                raise Reject(f"unknown instruction near byte {self.i}")
            if SIG[op].startswith("d"):
                check(self.eat(b"\x49\x89\x87"), "missing result store")
                args.insert(0, ("d", self.slot()))
            check(len(args) == len(SIG[op]), "wrong operand count")
            for j, (spec, (kind, x)) in enumerate(zip(SIG[op], args, strict=True)):
                if spec == "a":
                    check(kind == "s" and 0 <= x < 16, "bad table number")
                    args[j] = ("a", x)
            records.append((op, args))
        return tuple(Action(op, tuple((k, starts.get(x, -1) if k == "l" else x) for k, x in args))
                     for op, args in records)


def decode(raw):
    data, text = sections(raw)
    return validate(Plan(Cursor(text).decode(), literals(data)))


def describe(raw):
    plan = decode(raw)
    _, text = sections(raw)
    return dict(sha256=sha(raw), file_bytes=len(raw), application_bytes=len(text), application_sha256=sha(text),
                actions=len(plan.code), branches=sum(a.op in BRANCH or a.op == "jump" for a in plan.code),
                tables=len({x for a in plan.code for k, x in a.args if k == "a"}),
                literals=len(plan.strings)-1, library_bytes=len(known()[0]))
