"""First-answer notation changes use no examples. Tests here are outside all research panels."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from blocks import native
from check import generated,run
from shared import ROOT,encode,save,sha
from syntax.accept import inspect

PROGRAM = """PROGRAM
n = int(token())
t = array(n)
for i = 0 to n-1 {
    if i == 1 or i == 3 { continue }
    t[i] = 3
}
v = 0
for i = n-1 downto 0 { v += t[i] }
print(v)
nl()
END
"""


class Syntax(TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)

    def test_first_valid_is_unchanged(self):
        for answer in ('PROGRAM\nemit("+= or array(3)")\nEND','PROGRAM\nx = array[10]\nprint(x)\nEND'):
            info,raw = inspect(answer)
            self.assertEqual(info["decision"],"ORIGINAL")
            self.assertEqual(generated(native(answer))[1],raw)
            self.assertNotIn("text",info)

    def test_inclusive_bounds_and_zero_tables(self):
        info,raw = inspect(PROGRAM)
        self.assertEqual(info["decision"],"TRANSLATED")
        self.assertEqual(info["original"],sha(PROGRAM.encode()))
        self.assertEqual(info["image"],sha(raw))
        path = self.folder/"app"
        save(path,raw,True)
        for n in (0,1,2,3,4,5,12):
            self.assertEqual(run(path,str(n).encode()),(0,f"{3*(n-(n>1)-(n>3))}\n".encode()))
        for invalid in (b"-1",b"2097153"):
            self.assertEqual(run(path,invalid),(2,b""))

    def test_word_operators_and_quotes(self):
        answer = "PROGRAM\nlet x = 0\nif x == 0 and x != 2 { emit(' or # ++ ') }\nEND"
        info,raw = inspect(answer)
        self.assertEqual(info["decision"],"TRANSLATED")
        path = self.folder/"app"
        save(path,raw,True)
        self.assertEqual(run(path,b""),(0,b" or # ++ "))

    def test_leave_refusals_alone(self):
        for label in ("CLARIFY","UNSUPPORTED"):
            self.assertEqual(inspect(label),(dict(original=sha(label.encode()),decision=label),None))

    def test_do_not_guess(self):
        answers = (PROGRAM[:-5],PROGRAM.replace("array(n)","array(token())"),
                   PROGRAM.replace("t = array(n)","if true { t = array(n) }"),
                   PROGRAM.replace("t = array(n)","t[0] = 1\nt = array(n)"),
                   PROGRAM.replace("n = int","proof_capacity_a = int"),
                   "PROGRAM\ncall_unknown()\nEND")
        for text in answers:
            self.assertEqual(inspect(text)[0]["decision"],"FORMAT",text)
        with self.assertRaises(ValueError):
            inspect("a"*48001)

    def test_no_execution_for_choice(self):
        with patch("subprocess.run",side_effect=AssertionError("unexpected execution")):
            one = inspect(PROGRAM)
            self.assertEqual(one,inspect(PROGRAM))

    def call(self,name,*args):
        reply = self.folder/"answer.json"
        if not reply.exists():
            save(reply,encode({"model":{"text":PROGRAM}}))
        return subprocess.run([sys.executable,"-B","-m","syntax",self.folder/name,"--response",reply,*args],
                              cwd=ROOT,timeout=60,capture_output=True)

    def test_proposal_requires_check(self):
        self.assertEqual(self.call("preview").returncode,0)
        self.assertTrue((self.folder/"preview/candidate.elf").is_file())
        self.assertFalse((self.folder/"preview/candidate.elf").stat().st_mode & 0o111)
        self.assertFalse((self.folder/"preview/app").exists())
        self.assertFalse((self.folder/"preview/native.json").exists())

    def test_one_choice_across_held_outcomes(self):
        x,y,bad = (self.folder/k for k in ("x","y","bad"))
        save(x,b"5")
        save(y,b"9\n")
        save(bad,b"555\n")
        flags = ("--cc","gcc","--cc","tcc") if os.getenv("VERIFY_C")=="1" else ()
        result = self.call("good","--test",x,y,*flags)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(self.call("bad-result","--test",x,bad).returncode,2)
        self.assertFalse((self.folder/"bad-result/app").exists())
        self.assertEqual(run(self.folder/"good/app",b"12"),(0,b"30\n"))
        decisions = []
        for name in ("good","bad-result"):
            row = json.loads((self.folder/name/"decision.json").read_bytes())
            del row["elapsed_ns"]
            decisions.append(row)
        self.assertEqual(*decisions)
