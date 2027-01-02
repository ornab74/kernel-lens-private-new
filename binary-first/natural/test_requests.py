"""Prompt behavior without a model download. Run on x86-64 Linux."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from blocks import native, proposal
from local import payload, sample
from machine import evaluate
import proof
from reader import decode
from recover import recover
from session import screen, generate
from shared import encode, sha


def program(body):
    return "PROGRAM\n"+body+"\nEND"


class RequestTest(unittest.TestCase):
    def succeeds(self, body, cases):
        text = program(body)
        observations, data = screen(text, [(stdin, (0, out)) for stdin, out in cases])
        self.assertEqual(observations["status"], "MATCH", observations)
        plan = proposal(text)
        self.assertEqual(plan, decode(data))
        for stdin, out in cases:
            self.assertEqual(evaluate(plan, stdin), (0, out))

    def test_select(self):
        self.succeeds(r'''
x = token()
if x=="yes" || token()=="other" {emit(token())}
else if x=="try" {emit("fail")} else if x=="test" { emit("else") }
else {emit("other")}''', [
            (b'yes 9 8', b'9'), (b'no other 8', b'8'),
            (b'try 7 2', b'fail'), (b'test 3 8', b'else'), (b'no no', b'other')])

    def test_loop(self):
        self.succeeds('''
i = 0
while true {
  i = i+1
  if i > size() || byte(i-1) == 35 {break}
  if i % 2 == 0 {continue}
  put(byte(i-1))
}''', [(b"", b""), (b"abcdef", b"ace"), (b"zyx#w", b"zx")])

    def test_precedence_and_literal(self):
        self.succeeds(r'''
s = " };{ \" ;"
t[2 + 1] = (len(s)-2)*5
t[-1+2] = min(t[3], max(3*3, -(2-5)))
j = t[1] + t[3] * 2 % 30
emit(s)
print(j)
nl()''', [(b'', b' };{ " ;9\n')])

    def test_parentheses(self):
        self.succeeds(r'''
a = int(token()); b = int(token()); c = int(token())
if (a+b)*3 < c || ((a == b || b) && !c) || (a < b && b < c) { print(1) }
else { print(0) }''', [
            (f"{a} {b} {c}".encode(),
             b"1" if (a+b)*3 < c or (a == b or b) and not c or a < b < c else b"0")
            for a in (-5,0,3) for b in (-1,0,2) for c in (-3,0,1,9)])

    def test_short_circuit(self):
        self.succeeds('''
if ((false && int("") == 0) || true) && (1 == 1 || token() == "oops") {
  emit(token())
}
if false && 1/0 {invalid}
''', [(b"word test",b"word")])

    def test_disconnected_output(self):
        text = program("while true { if token() == -1 {stop} }\nprint(5)")
        info, _ = screen(text, [(b"a", (0,b"5"))])
        self.assertIn("unreachable", info["diagnostics"][0])
        text = program("while true { if token() == -1 {break} }\nprint(5)")
        info, _ = screen(text, [(b"a", (0,b"9"))])
        self.assertEqual(info["diagnostics"], [])

    def test_implicit_end_and_fence(self):
        body = 'i=1\nif i {emit("match")} else if i == 2 {invalid}\nprint(i)'
        text = program(body)
        self.assertEqual(native("```text\n"+text+"\n```"), native(text))
        self.succeeds(body, [(b"", b"match1")])

    def test_array_temporary_order(self):
        self.succeeds('''
values[int(token()) + 1] = int(token()) * (int(token())+1)
print(values[2])''', [(b"1 3 9",b"30"), (b"0 7 1",b"0")])

    def test_invalid(self):
        examples = [(b"", (0, b""))]
        malformed = ['break', 'continue', 'if true {', 'while i < 1 {break} else {invalid}',
                     'if true {emit("x") else {emit("y")}', 'if true {} else {} else {}',
                     'if () {stop}', 'if a && {stop}', 'if || a {invalid}', 'if 1 < 0 < 2 {stop}',
                     'emit("x)', 'x = __p1', 'else {stop}', 'x = f(1)', 'print(unknown)',
                     'x = 1; x = ???', 'x = 3.14', 'x = 10/3 +', 'nl(1)', 'x=100000000000000000000',
                     'y = 2 = 2', 'i = "x" "y"', 'a = 7\nEND\nPROGRAM', '}', 'stop()', '\n',
                     'x='+('('*18)+'1'+(')'*18)]
        for text in malformed:
            with self.subTest(text):
                obs, raw = screen(program(text), examples)
                self.assertEqual(obs["status"], "FORMAT", obs)
                self.assertIsNone(raw)
        for choice in ["CLARIFY", "UNSUPPORTED"]:
            obs, raw = screen(choice, examples)
            self.assertEqual(obs["status"], choice)
            self.assertIsNone(raw)

    def test_payload(self):
        meta, wire = payload("Make some tea")
        self.assertEqual(sha(wire), meta["payload"])
        data = json.loads(wire)
        self.assertEqual([x["role"] for x in data["messages"]], ["system", "user"])
        self.assertNotIn("tools", data)
        self.assertNotIn("grammar", data)
        self.assertEqual("Make some tea", data["messages"][1]["content"])
        for request in [" ", "a"*8193, "<|role|>"]:
            with self.assertRaises(ValueError):
                payload(request)

    @patch("local.Local")
    def test_capture_final_only(self, factory):
        answer = program("stop")
        instance = factory.return_value
        instance.getresponse.return_value = SimpleNamespace(status=200, read=lambda n: json.dumps(dict(
            choices=[dict(message=dict(content=answer, reasoning_content="PRIVATE"), finish_reason="stop")],
            usage={"completion_tokens": 20})).encode())
        row = sample("ordinary request", "/no/file")
        self.assertEqual(row["text"], answer)
        self.assertNotIn(b"PRIVATE", encode(row))
        instance.close.assert_called_once()

    @patch("session.sample")
    def test_repair(self, sampler):
        cases = [(b"7", (0, b"49")), (b"10", (0, b"100"))]
        sampler.side_effect = [{"text":"HUH"}, {"text":program("print(1)")},
                               {"text":program("x=int(token()); print(x*x)")}]
        calls = []
        rows, raw = generate("Square the number", None, cases, 4, emit=lambda i, row: calls.append(i))
        self.assertEqual(calls, [0, 1, 2])
        self.assertEqual([r["outcome"]["status"] for r in rows], ["FORMAT", "MISMATCH", "MATCH"])
        previous = sampler.call_args_list[2].args[2]
        self.assertEqual(len(previous), 1)
        self.assertIn('stdout "49"', previous[0][1])
        self.assertNotIn("100", previous[0][1])
        self.assertEqual(generate("Square the number", None, cases, 4, resume=rows)[1], raw)
        self.assertEqual(sampler.call_count, 3)

    @patch("session.sample")
    def test_no_elf_on_failure(self, sampler):
        sampler.return_value = dict(text=program("invalid"))
        rows, raw = generate("Do it", None, [(b"", (0,b""))], 2)
        self.assertIsNone(raw)
        self.assertEqual(len(rows), 2)
        sampler.return_value = dict(text="UNSUPPORTED")
        rows, raw = generate("Do it", None, (), 3)
        self.assertIsNone(raw)
        self.assertEqual(len(rows), 1)

    def test_cli(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(directory)
            response, stdin, stdout = root/"result", root/"in", root/"out"
            stdin.write_bytes(b"AB")
            stdout.write_bytes(b"BA")
            for i, wrapper in enumerate((lambda d: d, lambda d: dict(model=d))):
                dest = root/str(i)
                response.write_bytes(encode(wrapper(dict(text=program("put(byte(1)); put(byte(0))")))))
                args = SimpleNamespace(command="replay", case=[(stdin,stdout)], response=response, directory=dest)
                self.assertEqual(proof.run(args), 0)
                data = (dest/"app").read_bytes()
                self.assertEqual((dest/"recovered.c").read_bytes(), recover(data))
                self.assertEqual(json.loads((dest/"manifest.json").read_bytes())["sha256"], sha(data))
                with self.assertRaises(FileExistsError):
                    proof.run(args)
            response.write_bytes(b'[]')
            args.directory = root/"bad"
            with self.assertRaises(ValueError):
                proof.run(args)
            self.assertFalse((args.directory/"app").exists())


if __name__ == "__main__":
    unittest.main()
