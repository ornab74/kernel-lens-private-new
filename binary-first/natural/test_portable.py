"""Cross-runtime identity, size and basic invalid-record checks for the ACT1 data interface."""
from itertools import product
import subprocess
import unittest

from direct import image
from portable.export import WRITER, pack_plan
from program import Action, Plan, SIG, parse
from reader import decode
from shared import ROOT
from test_intervals import synthesized


class PortableTest(unittest.TestCase):
    def check(self, plan):
        data = pack_plan(plan)
        p = subprocess.run([WRITER],input=data,capture_output=True,timeout=5,check=True)
        self.assertEqual(p.stdout, image(plan))
        self.assertEqual(decode(p.stdout),plan)
        self.assertFalse(p.stderr)

    def test_mixed(self):
        for seed in range(50,66):
            self.check(synthesized(seed,1391))

    def test_types(self):
        # All signatures in a single file. No execution.
        actions = [Action("set",(("d",0),("n",1)))]
        for name in sorted(SIG):
            for kinds in product(*("vsn" if t=="v" else t for t in SIG[name])):
                args = [(k, {"s":1,"n":-127, "v":0,"d":0,"l":0,"a":0}[k]) for k in kinds]
                actions.append(Action(name,tuple(args)))
        self.assertEqual(len(actions),314)
        self.check(Plan(tuple(actions+[Action("stop",())]),(b"",b"test")))

    def test_multi_page_literals(self):
        words = [b""]+[("字"*1200+str(i)).encode() for i in range(14)]
        plan = Plan(tuple(Action("emit",(("s",i),)) for i in range(1,len(words)))+(Action("stop",()),),
                    tuple(words))
        self.check(plan)

    def test_bad_records(self):
        record = pack_plan(parse('PROGRAM\nemit "abc"\nstop\nEND'))
        bad = [record[:end] for end in range(len(record))]
        bad.extend([b"",b"words",record+b"other",record.replace(b"abc",b"\xff\xff\xff"),
                    record[:4]+b"\xff\xff"+record[6:],b"X"*131072])
        for raw in bad:
            p = subprocess.run([WRITER],input=raw,capture_output=True,timeout=3)
            self.assertEqual((p.returncode, p.stdout, p.stderr),(2,b"",b""))

    def test_packaged(self):
        paths = list((ROOT/"portable/plans/assistant").glob("*.act"))
        self.assertEqual(len(paths),24)
        for path in paths:
            folder = ROOT/"examples"/path.stem
            if not folder.exists():
                folder = ROOT/"extra/examples"/path.stem
            p = subprocess.run([WRITER],input=path.read_bytes(),capture_output=True,timeout=3,check=True)
            self.assertEqual(p.stdout,(folder/"app").read_bytes())


if __name__ == "__main__":
    unittest.main()
