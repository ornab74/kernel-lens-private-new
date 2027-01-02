"""Behavioral tests for the optional proposal search, independent of the model panel."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import sys

from blocks import proposal
from machine import evaluate
from repair.ask import main
from repair.notation import clean, complete, roots
from repair.search import search
from shared import filehash

BAD = "PROGRAM\ni=0\nn=size()\nwhile i<=n {\n put(byte(i))\n i=i+1\n}\nEND\n"


def checked(raw):
    return proposal(complete(clean(raw)))


class Notation(TestCase):
    def test_integers(self):
        for body in ("n=int(token());t=0;for(i=0;i<n;i++){if i==1 {continue};t+=2};print(t)",
                     "n=int(token());t=0;for i in range(n) {if i==1 {continue};t+=2};print(t)",
                     "n=int(token());t=0;for i in range(n,0,-1) {if i==2 {continue};t+=2};print(t)"):
            self.assertEqual(evaluate(checked(body),b"5"),(0,b"8"))

    def test_punctuation(self):
        plan = checked("""x = 0
        # ignored
        y = x == 0 and x != 1 // ignored
        z = y ? 11 : 22
        print(z)
        emit(" and or # // ")
        emit('ok')
        """)
        self.assertEqual(evaluate(plan,b""),(0,b"11 and or # // ok"))

    def test_arrays(self):
        plan = checked("""let table = [0] * 99
        table[7] += 1
        if table[7] == 1 or False {
            print(table[7])
        }
        """)
        self.assertEqual(evaluate(plan,b""),(0,b"1"))
        with self.assertRaises(ValueError):
            checked('answer = [0]\nprint(answer)')

    def test_guard(self):
        self.assertEqual(list(roots("UNSUPPORTED")),[])
        self.assertEqual(list(roots("CLARIFY")),[])
        self.assertEqual(list(roots("PROGRAM\nnl()")),[])
        with self.assertRaises(ValueError):
            checked("while true { print(17)")


class Repair(TestCase):
    def test_boundary(self):
        cases = [(b"ABC",(0,b"ABC")),(b"",(0,b""))]
        text,info = search([BAD],cases)
        self.assertEqual(info["decision"],"MATCH")
        self.assertEqual(info["native"],2)
        self.assertEqual(evaluate(proposal(text),b"\x00 \xff"),(0,b"\x00 \xff"))
        self.assertLess(info["tried"],100)
        again,second = search([BAD],cases)
        self.assertEqual(again,text)
        for field in ("wall_ns","cpu_ns"):
            for run in (info,second):
                self.assertGreater(run.pop(field),0)
        self.assertEqual(info,second)

    def test_missing(self):
        # There is no program or example-output fallback.
        for text in ("UNSUPPORTED","CLARIFY","PROGRAM\nnl()\nEND","PROGRAM\nunknown(x)\nEND"):
            winner,info = search([text],[(b"",(0,b"unrelated"))])
            self.assertIsNone(winner)
            self.assertEqual(info["decision"],"EXHAUSTED")
        with self.assertRaises(ValueError):
            search([""],[])
        with self.assertRaises(ValueError):
            search([""],[(b"a",(0,b""))]*2)
        with self.assertRaises(ValueError):
            search([""],[(b"x"*1025,(0,b""))])

    def test_repeated_read(self):
        raw = "PROGRAM\nwhile token()!=-1 { a=token(); emit(a) }\nEND"
        winner,_ = search([raw],[(b"a b c",(0,b"abc")),(b"d",(0,b"d"))])
        self.assertEqual(evaluate(proposal(winner),b"z t"),(0,b"zt"))

    def test_disagreement(self):
        mock = (dict(status="MISMATCH",visible=[dict(ok=False)]),b"")
        with patch("repair.search.screen",return_value=mock):
            text,r = search(["PROGRAM\nnl()\nEND"],[(b"a",(0,b"\n"))])
        self.assertIsNone(text)
        self.assertEqual(r["decision"],"DISAGREEMENT")


class Workflow(TestCase):
    def run_in(self,folder,fail=False):
        for k,b in (("one",b"x1"),("two",b"AZ\n"),("other",b"different")):
            (folder/k).write_bytes(b)
        rec = folder/"response.json"
        rec.write_text(json.dumps(dict(text=BAD)))
        output = folder/"trial"
        args = ["ask","replay",output,rec,"--case",folder/"one",folder/"one","--test",folder/"two",
                folder/("other" if fail else "two")]
        if not fail and os.environ.get("VERIFY_C")=="1":
            args.extend(("--cc","gcc","--cc","tcc"))
        with patch.object(sys,"argv",list(map(str,args))),redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            status = main()
        self.assertEqual(status,2 if fail else 0)
        return output

    def test_independent_gate(self):
        with TemporaryDirectory() as folder:
            output = self.run_in(Path(folder),True)
            self.assertFalse((output/"app").exists())
            self.assertFalse((output/"readable.c").exists())
            results = json.loads((output/"native.json").read_bytes())
            self.assertTrue(results["visible"][0]["passed"])
            self.assertFalse(results["tests"][0]["passed"])
            self.assertNotIn(filehash(Path(folder)/"two"),(output/"search-1.json").read_text())

    def test_deliverables(self):
        with TemporaryDirectory() as folder:
            output = self.run_in(Path(folder))
            self.assertTrue(os.access(output/"app",os.X_OK))
            result = json.loads((output/"manifest.json").read_bytes())
            self.assertEqual(result["selection"],"REPAIRED")
            self.assertEqual(result["held_back"],1)
            for path in ("plan.act","answer.txt","recovered.c","readable.c"):
                self.assertEqual(result["hashes"][path],filehash(output/path))
            if os.environ.get("VERIFY_C")=="1":
                self.assertEqual(list(result["rebuilt"].values()),[2]*4)


class Policy(TestCase):
    def test_stopping_rule(self):
        from repair.collect import policy
        from repair.evaluate import compare
        ok = BAD.replace("i<=n","i<n")
        observations = [dict(model=dict(text=a),outcome=dict(status=s)) for a,s in
                        ((BAD,"MISMATCH"),(ok,"MATCH"))]
        p,t,answers = policy(observations,[(b"test",(0,b"test"))])
        self.assertEqual((p["early"]["calls"],p["early"]["method"]),(1,"repair"))
        self.assertEqual((p["late"]["calls"],p["late"]["method"]),(2,"model"))
        self.assertEqual(len(answers),1)
        row = dict(group="example",policies=p,trials=t,tokens=[100,150],model_ns=[1000,2200])
        # A hypothetical later test failure must be recorded as a loss.
        merged = compare(row,{"visible":"MATCH","solved":True},{"sample-1":{"solved":False}},"sample")
        self.assertTrue(merged["early"]["loss"])
        self.assertTrue(merged["early"]["overfit"])
        self.assertFalse(merged["late"]["loss"])
        self.assertEqual(merged["early"]["saved_tokens"],150)
        self.assertEqual(merged["late"]["saved_tokens"],0)
        self.assertEqual(merged["early"]["omitted_model_ns"],2200)

    def test_refusal(self):
        from repair.collect import policy
        row = dict(model=dict(text="CLARIFY"),outcome=dict(status="CLARIFY"))
        p,t,a = policy([row],[(b"x",(0,b"x"))])
        self.assertFalse(t or a)
        self.assertEqual(p["early"]["method"],"none")
        self.assertEqual(p["late"]["method"],"none")
