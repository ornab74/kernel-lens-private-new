"""Validate loop/branch reconstruction against control transfers decoded from native bytes."""
from dataclasses import replace
import os
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from check import build, generated, run
from direct import image
from program import Action, Plan
from readable import lift
from reader import decode
from shared import ROOT, save
from structure import regions, verify


class FlowTest(unittest.TestCase):
    def exercise(self, actions, expected, data=b"", checks=None):
        plan, raw = generated("PROGRAM\n"+actions+"\nstop\nEND")
        src, stats = lift(raw)
        self.assertEqual(verify(plan, regions(plan)),stats)
        if checks:
            for key,value in checks.items():
                self.assertEqual(value, stats[key])
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            save(folder/"native",raw,True)
            self.assertEqual(run(folder/"native",data,10), expected)
            if os.getenv("VERIFY_C") == "1":
                for cc in ("gcc","tcc"):
                    build(cc,src,folder/cc)
                    self.assertEqual(run(folder/cc,data,10),expected)
        return src

    def test_backward(self):
        src = self.exercise("set a 0\nagain:\nadd a a 1\nprint a\njlt a 5 again", (0,b"12345"),
                            checks={"loops":1,"gotos":0})
        self.assertIn(b"for (;;) {",src)
        self.assertIn(b"break;",src)

    def test_nested_and_else(self):
        self.exercise("""set i 0
outer:
jge i 3 finish
set j 0
inner:
jge j 3 next
jne j i diff
put 88
jump advance
diff:
put 45
advance:
add j j 1
jump inner
next:
nl
add i i 1
jump outer
finish:""", (0,b"X--\n-X-\n--X\n"), checks={"loops":2,"two_arms":1,"breaks":2})

    def test_multi_entry(self):
        self.exercise("""size n
je n 0 inside
start:
put 65
inside:
add i i 1
jlt i 3 start""",(0,b"AA"), checks={"loops":0})

    def test_limit(self):
        self.exercise("top:\njump top",(3,b""),checks={"loops":1,"charged":1})

    def test_literals(self):
        self.exercise(r'''emit "a*/??/\n{;\\}\u0000\t"
nl''', (0,b"a*/??/\n{;\\}\0\t\n"))

    def test_arithmetic(self):
        self.exercise("""set x -9223372036854775808
sub x x 1
print x
nl
mul x x -1
print x""", (0,b"9223372036854775807\n-9223372036854775807"))

    def test_mutated_tree(self):
        plan,_ = generated("PROGRAM\nstart:\nprint 0\njump start\nstop\nEND")
        choices = regions(plan)
        self.assertEqual(choices[0].kind, "loop")
        with self.assertRaises(ValueError):
            verify(plan,(replace(choices[0],body=()),choices[1]))
        with self.assertRaises(ValueError):
            verify(plan, choices[:-1])

    def test_arbitrary_graphs(self):
        # Analyze only. These graphs intentionally need not terminate.
        rng = Random(162531)
        for k in range(300):
            length = rng.randrange(1,110)
            steps = []
            for i in range(length):
                branch = ("l", rng.randrange(length+1))
                steps.append(rng.choice([Action("jump",(branch,)),Action("je",(("n",k),("n",i),branch)),
                                         Action("nl",()),Action("stop",())]))
            plan = Plan(tuple(steps+[Action("stop",())]),(b"",))
            actual = decode(image(plan))
            verify(actual,regions(actual))

    def test_programs(self):
        for path in (ROOT/"examples").glob("*/app"):
            source, info = lift(path.read_bytes())
            self.assertEqual(info["charged"],source.count(b"charge_branch(&remaining);"))
            self.assertEqual(info["gotos"],source.count(b"goto step_"))
            self.assertEqual(info["loops"],source.count(b"for (;;) {")-source.split(b"int main(void)")[0].count(b"for (;;) {"))


if __name__ == "__main__":
    unittest.main()
