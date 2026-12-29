#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The priority order cannot depend on the answers to this revision."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import review_order as ro


def sample(i,score=8,correct=True):
    name="test_function_"+str(i)
    return ["demo.ko",name,"c.c" if correct else "d.c",102,"c.c",100,True,2,3,
            score*ro.S,0,"c.c"]


def masked(rows,exclude=False):
    return [ro.project(i,r,lambda m,p:exclude) for i,r in enumerate(rows)]


class ReviewTests(unittest.TestCase):
    def test_labels_irrelevant(self):
        rows=[sample(i,i%6+3) for i in range(300)]
        first=masked(rows)
        for r in rows:
            r[2]="elsewhere.h"
            r[3]=7
        second=masked(rows)
        self.assertEqual(first,second)
        self.assertEqual(ro.freeze(first,ro.fit({})),ro.freeze(second,ro.fit({})))

    def test_fixed_budget_and_retraining(self):
        rows=[sample(i,score=3 if i<2 else 11,correct=i>0) for i in range(207)]
        offered=masked(rows)
        blank=ro.fit({})
        orders=ro.freeze(offered,blank)
        stats={}
        doc=ro.evaluate(offered,orders,rows,stats)
        self.assertEqual(doc["offers"],207)
        self.assertEqual(doc["errors"],1)
        self.assertEqual(doc["first_group"],dict(path="c.c",queued=2,wrong=1))
        self.assertEqual(doc["results"]["combined"]["1"]["checked"],2)
        self.assertEqual(doc["results"]["combined"]["1"]["caught"],1)
        self.assertEqual(doc["results"]["combined"]["5"]["checked"],10)
        self.assertEqual(sum(n for _,n in stats.values()),207)
        self.assertNotEqual(ro.fit(stats),blank)

    def test_exclusion_before_score(self):
        rows=[sample(0,3),sample(1,12)]
        guesses=masked(rows)
        guesses[1]=ro.project(1,rows[1],lambda m,p:True)
        orders=ro.freeze(guesses,ro.fit({}))
        self.assertEqual(orders["score"],[0,1])
        self.assertEqual(orders["combined"],[1,0])
        self.assertEqual(orders["inputs"],[1,0])

    def test_complete_components(self):
        graph=dict(paths={"shared.c":0,"unused.h":1},readers=[[1],[0]],
                   objects=["a.o","b.o"])
        links={"partial.ko":[("a.o","a.c"),("b.o",None)],"complete.ko":[("b.o","b.c")]}
        doc=dict(graph=ro.tag(graph))
        with patch.object(ro.components_map,"verify",return_value=(doc,links)), \
             patch.object(ro.components_map,"path",return_value=Path(__file__)), \
             patch.object(ro,"load_gz",return_value=graph):
            outside=ro.exclusions(ROOT,"demo",set(links))
            self.assertTrue(outside("complete.ko","unused.h"))
            self.assertTrue(outside("complete.ko","another.c"))
            self.assertFalse(outside("complete.ko","b.c"))
            self.assertFalse(outside("complete.ko","shared.c"))
            self.assertFalse(outside("partial.ko","other.c"))
            self.assertFalse(outside("","another.c"))

    def test_no_offers(self):
        row=sample(0)
        row[6]=False
        self.assertIsNone(ro.project(0,row,lambda m,p:True))
        doc=ro.evaluate([],ro.freeze([],ro.fit({})),[],{})
        self.assertEqual(doc["results"]["combined"]["1"]["uniform_mean"],0)
        self.assertIsNone(doc["first_group"])

    def test_only_verified_results_train(self):
        rows=[sample(0,correct=False)]
        offered=masked(rows)
        orders=ro.freeze(offered,ro.fit({}))
        orders["score"]=[0,0]
        with self.assertRaises(ValueError):
            ro.evaluate(offered,orders,rows,{})

    def test_chain_if_available(self):
        if not (ROOT/ro.HOME/"policy.json").is_file():
            self.skipTest("run review_order.py for this ledger")
        sequence=ro.summary(ROOT,ro.ledger(ROOT))
        n=f=0
        weights=ro.fit({})
        for doc in sequence:
            self.assertEqual((doc["prior"],doc["prior_errors"]),(n,f))
            self.assertEqual(doc["used"],weights)
            for mode,groups in doc["results"].items():
                for pct,r in groups.items():
                    self.assertEqual(r["caught"]+r["missed"],doc["errors"])
                    self.assertEqual(r["checked"],doc["offers"]*int(pct)//100)
                    self.assertEqual(r["caught"]+r["correct_checked"],r["checked"])
            n+=doc["offers"]
            f+=doc["errors"]
            weights=doc["after"]
        if any(d["key"]=="broadbase" for d in sequence):
            first=next(d for d in sequence if d["key"]=="broadbase")
            lock=ro.read(ROOT/ro.HOME/"pre-wide.json")
            self.assertEqual(lock["coefficients"],first["used"])
            self.assertEqual(lock["previous"],first["previous"])


if __name__=="__main__":
    unittest.main()
