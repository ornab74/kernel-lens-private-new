# SPDX-License-Identifier: GPL-2.0-only
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from entry_scope import ROOT,HOME,DOC,FNS,definition,score,tag,read
from scope_panel import data,rows


class Definition(unittest.TestCase):
    def setUp(self):
        self.name=FNS[0]
        self.source=b"void "+self.name.encode()+b"(void)\n{\n\tif (x) {\n\t\toutput(x);\n\t}\n}\n"

    def test_position_does_not_change_definition(self):
        old=definition(self.source,self.name)
        new=definition(b"\n/* moved */\n"+self.source+b"\n",self.name)
        self.assertEqual((old["first"],old["last"],old["bytes"]),(1,6,len(self.source)))
        self.assertEqual(new["first"],old["first"]+2)
        self.assertEqual(new["sha256"],old["sha256"])
        diff=definition(self.source.replace(b"output",b"display"),self.name)
        self.assertNotEqual(old["sha256"],diff["sha256"])

    def test_reject_bad_shapes(self):
        for b in [b"",self.source+self.source,self.source[:-2],
                  self.source.replace(b"\t}",b"\t{"),self.source.replace(b"if",b"\n#ifdef"),
                  self.source.replace(b"(void)",b"(void);")]:
            with self.subTest(value=b):
                with self.assertRaises(ValueError):
                    definition(b,self.name)
        with self.assertRaises(ValueError):
            definition(self.source,"some_other_function")

    def test_scoring_direction_and_partitions(self):
        design=dict(order=["x","y","z"],reserved=["x"],remaining=["x","y"])
        f=dict(design=tag(design),fits={"binary/direct":dict(
            cases={n:dict(predicted_pp=v) for n,v in zip("xyz",(2,-1,5))})})
        def cost(v):
            return dict(kernel=dict(pairwrite=dict(cost_pct=v,blocks=[v]*7)))
        results=dict(primary=design["order"],jobs={n:cost(v) for n,v in zip("xyz",(-2,3,10))})
        r=score(design,f,results)
        self.assertEqual(r["mae_pp"]["reserved"],{"binary/direct":0,"zero":2})
        self.assertEqual(r["mae_pp"]["remaining"],{"binary/direct":1,"zero":2.5})
        self.assertEqual(r["jobs"]["z"]["absolute"]["binary/direct"],15)
        results["jobs"]["x"]["kernel"]["pairwrite"]["blocks"].pop()
        with self.assertRaises(ValueError):
            score(design,f,results)
        with self.assertRaises(ValueError):
            score(dict(design,order=["x"]),f,results)

    @unittest.skipUnless((ROOT/HOME/"design.json").is_file(),"no scope design")
    def test_stored_design(self):
        d=read(ROOT/HOME/"design.json")
        self.assertEqual(d["plan"],tag(read(ROOT/HOME/"plan.json")))
        self.assertEqual(d["designs"]["direct"]["spec"]["features"],[[FNS[0]]])
        self.assertEqual([d["source"]["definitions"][n]["changed"] for n in FNS],[True,False])
        self.assertEqual(len(d["reserved"]),10)
        self.assertTrue(set(d["reserved"])<=set(d["remaining"]))
        for jobs in d["selection"].values():
            self.assertEqual(len(set(jobs)),4)
            self.assertTrue(set(jobs)<=set(d["train"]))

    @unittest.skipUnless((ROOT/DOC).is_file(),"no scope test outcomes")
    def test_all_exported(self):
        d=data()
        records=list(rows(d))
        self.assertEqual(len(records),175)
        self.assertEqual(sum(r["reserved"] for r in records),50)
        for name in d["jobs"]:
            self.assertEqual(sum(r["job"]==name for r in records),5)
        self.assertEqual(sum(r["probed"] for r in records),16)


if __name__=="__main__":
    unittest.main()
