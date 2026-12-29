# SPDX-License-Identifier: GPL-2.0-only
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from registration_cost import review,summarize
from surface import save,digest,tag


class RegistrationTimes(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.rows=[dict(build=k,hash=tag(k)) for k in ["first","second","future"]]
        for row in self.rows:
            save(self.root/"analysis/locations"/(row["build"]+".json"),row)
        program=self.root/"tools/pathbook.py"
        program.parent.mkdir()
        program.write_text("# test")
        self.sample=dict(n=2,build="second",head=tag("second"),method=digest(program),
                         scores=tag(self.rows[:2]),groups=[],cpu_savings_pct=[50.,25.],
                         median_cpu_savings_pct=37.5)
        for i,cost in enumerate((2,3)):
            order=["restore","full"][::(1 if i==0 else -1)]
            self.sample["groups"].append(dict(order=order,restore=dict(cpu_ns=cost,elapsed_ns=6),
                                              full=dict(cpu_ns=4,elapsed_ns=7)))

    def test_paired_timing_prefix(self):
        save(self.root/"analysis/registration/path-cost2.json",self.sample)
        data,=review(self.root,self.rows)
        self.assertEqual(data["median"],37.5)
        self.assertEqual(data["restore"],2.5e-9)

    def test_altered_prefix_or_time(self):
        for field,value in [("head","other"),("n",3),("scores","other"),
                            ("median_cpu_savings_pct",0),("method","unknown"),
                            ("cpu_savings_pct",[25.,50.])]:
            with self.subTest(field=field),self.assertRaises(ValueError):
                summarize(self.root,self.rows,dict(self.sample,**{field:value}))

    def test_incomplete_or_invalid_pair(self):
        for case in ("incomplete","order","negative","bool"):
            sample=deepcopy(self.sample)
            if case=="incomplete":
                sample["groups"].pop()
            elif case=="order":
                sample["groups"][-1]["order"].reverse()
            elif case=="negative":
                sample["groups"][0]["restore"]["cpu_ns"]=-1
            else:
                sample["groups"][0]["full"]["elapsed_ns"]=True
            with self.subTest(case=case),self.assertRaises(ValueError):
                summarize(self.root,self.rows,sample)


if __name__=="__main__":
    unittest.main()
