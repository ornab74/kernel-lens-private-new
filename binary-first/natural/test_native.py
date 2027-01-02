"""Small deterministic backend contracts. Tests do not participate in language inference."""
from pathlib import Path
import os
import subprocess
from tempfile import TemporaryDirectory
import unittest

from check import generated, run, verify
from program import display, parse, Refusal
from reader import decode
from shared import save
from writer import image

TOOLS = ("gcc", "tcc") if os.getenv("VERIFY_C") == "1" else ()


def actions(*lines):
    return "PROGRAM\n"+"\n".join(lines)+"\nstop\nEND"


class TestNative(unittest.TestCase):
    def exercise(self, answer, *rows):
        raw, source = verify(answer, list(rows), TOOLS)
        self.assertEqual(image(parse(display(decode(raw)))), raw)
        self.assertNotIn(b"PROGRAM\n", source)
        return raw

    def test_branch_limits(self):
        lines = []
        for op, x, y in (("je", 2, 2), ("jne", -7, 7), ("jlt", -1, 0),
                         ("jle", 1, 1), ("jgt", 0, -1), ("jge", -1, -1)):
            lines.extend([f"{op} {x} {y} {op}_passed", "invalid", f"{op}_passed:"])
        self.exercise(actions(*lines, 'emit "A"', "jump finish", 'emit "B"', "finish:", 'emit "C"'),
                      (b"", (0, b"AC")))
        self.exercise(actions("set i 0", "loop:", "add i i 1", "jlt i 8 loop", "print i"),
                      (b"", (0, b"8")))
        _, raw = generated(actions("forever:", "jump forever"))
        with TemporaryDirectory() as d:
            f = Path(d)/"bounded"
            save(f, raw, True)
            self.assertEqual(run(f, b"", 5), (3, b""))

    def test_integer_math(self):
        lines, output = [], []
        for x, y in [(-9223372036854775808, -1), (9223372036854775807, 255),
                     (-13, 2), (1, -2), (191, -9223372036854775808)]:
            q = abs(x)//abs(y)*(-1 if (x < 0) != (y < 0) else 1)
            expected = dict(add=x+y, sub=x-y, mul=x*y, div=q, mod=x-q*y, min=min(x,y), max=max(x,y),
                            **{"and": x&y, "or": x|y, "xor": x^y})
            for op, ans in expected.items():
                lines += [f"{op} z {x} {y}", "print z", "nl"]
                output.append(str(((ans+(1<<63))%(1<<64))-(1<<63)))
        self.exercise(actions(*lines), (b"", (0, ("\n".join(output)+"\n").encode())))

    def test_numbers(self):
        self.exercise(actions("again:", "token s", "je s -1 end", "isint ok s", "je ok 0 again",
                              "int n s", "str txt n", "emit txt", "nl", "jump again", "end:"),
                      (b"-00 +12 9223372036854775808 -9223372036854775808 x --3 1a +",
                       (0, b"0\n12\n-9223372036854775808\n")),
                      (b"0"*5000+b"42", (0, b"42\n")), (b"", (0, b"")))
        self.exercise(actions("line s", "int n s", "print n"),
                      (b"9223372036854775807", (0, b"9223372036854775807")),
                      *[(bad, (2, b"")) for bad in (b"", b"\n", b" 1", b"+", b"-", b"42L",
                                                    b"9223372036854775808", b"-9223372036854775809")])

    def test_text(self):
        answer = actions("line a", "trim b a", "lower s b", 'cat name s "!"', "len n name",
                         'find pos name "," 1', "slice rest name pos n", "char x rest 0",
                         'cmp test rest ",beta!"', 'fields count name ","', 'part missing name "," 3',
                         'part p name "," 0', "print n", "nl", "emit p", "put x", "emit rest",
                         "nl", "print test", "print count", "print missing", "nl")
        self.exercise(answer, (b"  Alpha,BETA\t\r\n", (0, b"11\nalpha,,beta!\n02-1\n")))
        self.exercise(actions("line a", 'fields nf a ""', 'part b a "" 1', 'part c a "," 1',
                              "print nf", "emit b", "put 0", "emit c"),
                      (b" a    b\t c,,z\n", (0, b"3b\0")))
        self.exercise(actions('emit "*/?\\u0000 \\u03bb \\n \\u2603\\\\"', 'emit ""'),
                      (b"", (0, "*/?\0 λ \n ☃\\".encode())))

    def test_large_slots(self):
        self.exercise(actions(*(f"set x{i} {i}" for i in range(256)),
                              "store t 2097151 x255", "load x0 t 2097151", "print x0"),
                      (b"", (0, b"255")))

    def test_bytes(self):
        self.exercise(actions("size n", "byte a 0", "sub i n 1", "byte b i", "byte c n",
                              "print n", "put b", "put a", "print c"),
                      (b"\x00X\xff", (0, b"3\xff\0-1")))
        self.exercise(actions("line s", "emit s", "nl"),
                      (b"\n", (0, b"\n")), (b"x"*131072, (0, b"x"*131072+b"\n")))

    def test_invalid_data(self):
        for line in ("load k a -1", "store b 2097152 0", "div q 23 0", "mod q 23 0", "emit -1",
                     "emit 100", 'part s "row" "too long" 0', 'slice r "" -1 5', "put 256"):
            self.exercise(actions('emit "unfinished"', line), (b"", (2, b"")))

    def test_invalid_form(self):
        for text in ("", "hello", "PROGRAM\nstop", actions("jump now"), actions("je 0 0 4"),
                     actions('emit "long"stuff'), actions("jump stop", "stop:", "stop:"),
                     actions("add a missing 3"), actions("print 9223372036854775808"),
                     actions("set r 5", "emit", "bad:"), actions("stop", "unknown"), actions("put 1 2"),
                     actions("emit \"bad\\q\""), actions("put 3;"), actions("jump done")[:-9]+"done:\nEND"):
            with self.subTest(text=text):
                self.assertRaises(ValueError, parse, text)
        for refusal in ("CLARIFY", "UNSUPPORTED"):
            self.assertRaises(Refusal, parse, refusal)

    def test_wrong_elf(self):
        raw = image(parse(actions("start:", "byte d 0", "jlt d 65 start", "put d")))
        for wrong in (b"", raw[:500], raw[:-1], raw+b"X", raw+bytes(2**20)):
            self.assertRaises(ValueError, decode, wrong)
        for index in [0, 17, 68, 129, 286, 340, 511, 512, 4096, 4101, 4109, 4114, -1]:
            copy = bytearray(raw)
            copy[index] ^= 1
            self.assertRaises(ValueError, decode, bytes(copy))

    def test_is_restricted(self):
        import time
        def status(pid):
            entries = Path(f"/proc/{pid}/status").read_text().splitlines()
            return {a: int(b) for a, b in (s.split(":", 1) for s in entries)
                    if a in ("NoNewPrivs", "Seccomp", "Seccomp_filters")}
        parent = status("self")
        with TemporaryDirectory() as d:
            p = Path(d)/"app"
            _, raw = generated(actions("size n", "print n"))
            save(p, raw, True)
            with subprocess.Popen([p], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env={}) as child:
                try:
                    for _ in range(100):
                        s = status(child.pid)
                        if s["Seccomp_filters"] > parent["Seccomp_filters"]:
                            break
                        time.sleep(.01)
                    self.assertEqual(s, dict(NoNewPrivs=1, Seccomp=2,
                                             Seccomp_filters=parent["Seccomp_filters"]+1))
                finally:
                    out, _ = child.communicate(b"", timeout=2)
            self.assertEqual(out, b"0")


if __name__ == "__main__":
    unittest.main()
