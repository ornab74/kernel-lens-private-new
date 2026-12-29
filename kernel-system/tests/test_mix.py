# SPDX-License-Identifier: GPL-2.0-only
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import mix_study as study
from mix_fit import KEYS,TARGET,adjust,propose,effects
from surface import ROOT,read,tag


class FieldMix(unittest.TestCase):
    def setUp(self):
        self.x=np.array([[0.,.1],[.1,0],[.2,.1],[.05,.1],[.13,.09],[.1,.01],[0,.12]])
        self.names=["memstat","procstat","smaps","sysstat","file","other","held"]
        self.train=list(range(6))
        self.labels={k:dict(zip(self.names[:6],self.x[:6]@coef))
                     for k,coef in (("digits",[-5,-26]),("pairwrite",[-20,-3]))}

    def design(self):
        return propose(self.x,self.labels,np.ones(7)*.2,np.ones(7),self.train,self.names)

    def test_pick_and_update(self):
        plan=self.design()
        self.assertEqual(plan["selected"],["pairwrite","digits"])
        self.assertEqual(plan["support"],[6,6])
        self.assertIn(plan["job"],self.names[:6])
        pred=plan["predicted"][TARGET]
        i=self.names.index(plan["job"])
        self.assertEqual(adjust(plan,pred[i],self.names)["predicted"],pred)
        updated=adjust(plan,pred[i]+1,self.names)
        self.assertAlmostEqual(updated["predicted"][i]-pred[i],plan["gain"][i])
        self.assertGreater(plan["gain"][i],0)
        self.assertLess(plan["gain"][i],1)
        self.assertNotEqual(updated["predicted"][-1],pred[-1])

    def test_leakage(self):
        self.labels["pairwrite"]["held"]=0
        with self.assertRaises(ValueError):
            self.design()
        del self.labels["pairwrite"]["held"]
        self.train.append(0)
        with self.assertRaises(ValueError):
            self.design()

    def test_ambiguous_composition(self):
        base="a\nb\nc\nd\n"
        alpha="a\nB\nc\nd\n"
        beta="a\nb\nc\nd\ne\n"
        for edits in (dict(one=alpha,two=beta),dict(two=beta,one=alpha)):
            self.assertEqual(study.compose(base,edits),"a\nB\nc\nd\ne\n")
        for variant in (alpha,base,"a\nx\nc\nd\n"):
            with self.assertRaises(ValueError):
                study.compose(base,dict(one=alpha,two=variant))

    def test_match_group_before_ratio(self):
        record={k:dict(kernel=[[a,b]]*7,total=[[2*a,2*b]]*7)
                for k,(a,b) in zip(KEYS,[(100,900),(90,900),(75,900),(50,900)])}
        row=effects(record,[0,1])["kernel"]
        self.assertEqual(row[TARGET]["cost_pct"],-5)
        self.assertAlmostEqual(row["vs_pair"]["cost_pct"],100*(950/975-1))
        self.assertEqual(row["vs_digits"]["below"],7)
        with self.assertRaises(ValueError):
            effects(record,[1,1])
        record["digits"]["kernel"].pop()
        with self.assertRaises(ValueError):
            effects(record,[0,1])

    def test_review_conditions(self):
        names=self.names
        s=SimpleNamespace(ids=names,test=np.array([6]))
        d=dict(model=self.design())
        f=dict(update=adjust(d["model"],-1,names))
        counts={k:dict(kernel=[[v]*7 for _ in range(7)],total=[[3*v]*7 for _ in range(7)])
                for k,v in zip(KEYS,[100,96,98,90])}
        score=lambda:study.score(s,d,f,counts,[{} for _ in range(7)])["decision"]
        self.assertTrue(score()["review"])
        for i in range(5):
            counts[TARGET]["kernel"][i][-1]=103
        self.assertTrue(score()["review"])
        counts[TARGET]["kernel"][5][-1]=103
        self.assertFalse(score()["review"])
        self.assertEqual(score()["repeated_increases"],["held"])

    @unittest.skipUnless((ROOT/study.PLAN).exists(),"no composition plan")
    def test_stored_selection(self):
        d=read(ROOT/study.PLAN)
        if not d["selected"]:
            self.skipTest("two-call model abstained")
        p=d["model"]
        self.assertIn(p["job"],d["train"])
        self.assertFalse(set(d["train"])&set(d["reserved"]))
        self.assertEqual(set(d["labels"]["digits"]),set(d["train"]))
        self.assertEqual(p["selected"],["pairwrite","digits"])
        self.assertEqual(tag(study.specification()),d["request"])
        self.assertEqual(read(ROOT/study.BOUNDARY)["candidate"],d["source"])


if __name__=="__main__":
    unittest.main()
