#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the calculator with known pairs, unequal denominators and bad receipts."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from workload_weights import compute,verify


def fixture():
    def job(before,after):
        return {"kernel":dict(before=before,after=after),
                "total":dict(before=[n+1000 for n in before],after=[n+1000 for n in after])}
    def panel(code,items,n):
        return {"b":dict(panel=code,pairs=n,build="b",reference="a",arch="arm64",image="B",baseline="A",
                         base=[code+str(i)+"a" for i in range(n)],changes=[code+str(i)+"b" for i in range(n)],
                         jobs=items)}
    return dict(panels=dict(standard=panel("standard",dict(small=job([10,20],[20,10]),big=job([500,400],[400,500])),2),
                            applications=panel("applications",dict(extra=job([100,200,300],[100,200,300])),3)),
                journal="journal",measurements="measures",release="version")


class WorkloadWeightsTests(unittest.TestCase):
    def test_sums_before_ratios(self):
        data=fixture()
        result=compute(data,"standard","b",{"standard":{"small":2,"big":1}})
        self.assertEqual(result["blocks"][0]["pairs"][0]["counts"],[520,440,3520,3440])
        self.assertEqual(result["blocks"][0]["pairs"][1]["counts"],[440,520,3440,3520])
        self.assertAlmostEqual(result["kernel"]["median"],(-8000/520+8000/440)/2)
        self.assertAlmostEqual(result["total"]["median"],(-8000/3520+8000/3440)/2)
        self.assertEqual(result["combinations"],2)
        self.assertEqual(verify(result,data),result)

    def test_different_guests_and_different_numbers_of_pairs(self):
        data=fixture()
        d=compute(data,"standard","b",dict(standard={"small":2,"big":1},applications={"extra":1}))
        self.assertEqual((d["jobs"],d["units"],d["combinations"]),(3,4,6))
        self.assertAlmostEqual(d["kernel"]["min"],-8000/620)
        self.assertAlmostEqual(d["kernel"]["max"],8000/540)
        self.assertEqual(verify(d,data),d)

    def test_changes_are_detected(self):
        data=fixture()
        r=compute(data,"standard","b",{"standard":{"big":100}})
        for f in ("journal","measurements","schema","jobs","reference","image","blocks"):
            edited=deepcopy(r)
            edited[f]=True
            with self.assertRaises(ValueError):
                verify(edited,data)
        for v in (float("nan"),True,0,100):
            edited=deepcopy(r)
            edited["kernel"]["min"]=v
            with self.assertRaises(ValueError):
                verify(edited,data)
        r["blocks"][0]["pairs"][0]["counts"][1]+=1
        with self.assertRaises(ValueError):
            verify(r,data)

    def test_invalid_weights_and_selections(self):
        for w in (0,False,-1,101,1.25,"2"):
            with self.assertRaises(ValueError):
                compute(fixture(),"standard","b",dict(standard={"small":w}))
        for sel in ({},{"standard":{}},{"wrong":{"big":1}},{"standard":{"unknown":1}}):
            with self.assertRaises(ValueError):
                compute(fixture(),"standard","b",sel)

    def test_mismatched_comparisons_and_repeated_guests(self):
        for field in ("reference","image","baseline","arch","module","panel"):
            data=fixture()
            data["panels"]["applications"]["b"][field]="different"
            with self.assertRaises(ValueError):
                compute(data,"standard","b",dict(standard={"big":1},applications={"extra":2}))
        data=fixture()
        data["panels"]["applications"]["b"]["changes"][0]=data["panels"]["standard"]["b"]["base"][0]
        with self.assertRaisesRegex(ValueError,"twice"):
            compute(data,"standard","b",dict(standard={"big":1},applications={"extra":2}))


if __name__=="__main__":
    unittest.main()
