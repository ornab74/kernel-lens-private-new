# SPDX-License-Identifier: GPL-2.0-only
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from first_lines import labelled,row_for
from first_model import Model,Site,count,tally


def site():
    return Site("test.ko","read_value","test.c",10,11,12,36,"l","arm64")


class FirstAppearance(unittest.TestCase):
    def test_no_prediction_leaks_its_own_label(self):
        x=site()
        a,b=Model(),Model()
        inputs=(("test.ko","read_value"),(36,"l"),"arm64","test.c",10,11,12)
        p1=row_for(a,*inputs)
        p2=row_for(b,*inputs)
        self.assertEqual(p1,p2)
        self.assertFalse(p1[11])
        for _ in range(90):
            a.learn(x,x.path,x.brace)
            b.learn(x,x.path,x.first)
        self.assertEqual(row_for(a,*inputs)[8],11)
        self.assertEqual(row_for(b,*inputs)[8],12)
        self.assertEqual(p1,p2)

    def test_first_statement_and_new_architecture(self):
        x=site()
        a=Model()
        for _ in range(90):
            a.learn(x,x.path,12)
        value=a.project(x)
        self.assertEqual(value["line"],12)
        self.assertTrue(value["offer"])
        cross=a.project(replace(x,arch="riscv64"))
        self.assertEqual(cross["line"],12)
        self.assertLess(cross["confidence"],value["confidence"])
        self.assertEqual(cross["support"],90)

    def test_repeated_coordinate_is_counted_once(self):
        a=Model()
        x=replace(site(),brace=10,first=10)
        for _ in range(60):
            a.learn(x,x.path,10)
        self.assertEqual(a.samples,60)
        self.assertEqual(a.hist[()],[60,0,0,0])
        self.assertEqual(a.project(x)["kind"],"brace")
        self.assertLessEqual(a.project(x)["confidence"],1_000_000)

    def test_wrong_file_and_outside_positions(self):
        a=Model()
        x=site()
        for _ in range(50):
            a.learn(x,"other.c",11)
            a.learn(x,x.path,18)
        self.assertEqual(a.hist[()],[0,0,0,100])
        self.assertFalse(a.project(x)["offer"])

    def test_unmatched_site_abstains(self):
        row=row_for(Model(),("","item"),(12,"g"),"x86_64","",0,0,0)
        self.assertEqual(row[4:],["",0,0,0,0,0,0,False])
        ref=tally()
        count(ref,None,None,"truth.c",42)
        self.assertEqual((ref["tested"],ref["assigned"],ref["eligible"]),(1,0,0))

    def test_compare_same_cases(self):
        stats=tally()
        x=site()
        decision=dict(line=x.first,confidence=995000,offer=True)
        for path,line in [(x.path,12),(x.path,11),("other.c",12)]:
            count(stats,x,decision,path,line,x.path)
        self.assertEqual(stats["offered_exact"],1)
        self.assertEqual(stats["offered_file_errors"],1)
        self.assertEqual(stats["outside"],1)
        self.assertEqual(stats["gains"],1)
        self.assertEqual(stats["losses"],1)
        self.assertEqual(stats["confidence"][-2]["n"],3)

    def test_exact_update_and_tamper(self):
        x=site()
        a=Model()
        for n in range(140):
            a.learn(replace(x,size=n+1),x.path,10+n%4)
        b=Model()
        b.extend(a.dump())
        self.assertEqual(a.dump(),b.dump())
        self.assertEqual(a.project(x),b.project(x))
        for records in (a.dump()[1:],a.dump()+a.dump()[:1]):
            with self.assertRaises(ValueError):
                b.extend(records)
        data=deepcopy(a.dump())
        data[-1][2]+=1
        with self.assertRaises(ValueError):
            b.extend(data)

    def test_ambiguous_and_module_scoped(self):
        x=["lookup","x.c",24,17,"l",""]
        y=["lookup","module.c",122,17,"l","net.ko"]
        entries=labelled({"symbols":[x,y,x,x]})
        self.assertIsNone(entries["","lookup"])
        self.assertEqual(entries["net.ko","lookup"][:2],("module.c",122))
        with self.assertRaises(ValueError):
            site().truth("",0)
        with self.assertRaises(ValueError):
            replace(site(),token=19)


if __name__=="__main__":
    unittest.main()
