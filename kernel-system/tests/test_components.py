#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The module learner can establish support only across separate linked examples."""
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import components_map as cm
import module_fit as mf
import localizer


class ComponentsTests(unittest.TestCase):
    def test_keep_incomplete_lists_explicit(self):
        table={"compiled":{"drivers/a.o":"drivers/a.c"}}
        doc={"parts":{"drivers/m.ko":"drivers/a.o\ndrivers/b.o\n"}}
        self.assertEqual(cm.linked_objects(doc,table)["drivers/m.ko"],
            [("drivers/a.o","drivers/a.c"),("drivers/b.o",None)])
        for value in ("", "a.o\na.o\n", "../a.o", "/etc/a.o"):
            with self.subTest(value=value),self.assertRaises(ValueError):
                cm.linked_objects({"parts":{"m.ko":value}},table)

    def test_no_cross_section_or_tie(self):
        anchors={0:"x.c",3:"x.c",6:"y.c"}
        self.assertEqual(mf.ordered_neighbors([[0,1,2,3,4,5,6]],anchors),{1:"x.c",2:"x.c"})
        self.assertEqual(mf.ordered_neighbors([[0,1],[2,3]],anchors),{})
        self.assertEqual(mf.ordered_neighbors([[-2,1,2,3]],anchors),{})
        self.assertEqual(mf.ordered_neighbors([[0,-4,3]],anchors),{})
        self.assertEqual(mf.ordered_neighbors([[0,1]+[-1]*17+[3]],anchors),{})

    def test_module_specific_header(self):
        g={"paths":{"a.h":0,"b.h":1},"readers":[[0,4],[1,3,9]]}
        self.assertTrue(mf.related([4],set(),"a.h",g))
        self.assertFalse(mf.related([2,5],set(),"b.h",g))
        self.assertTrue(mf.related([],{"src.c"},"src.c",g))

    def test_line_features_and_fallback(self):
        targets={}
        localizer.lexical(b'void hello(void)\n{\n   /* body */\n   int a;\n}',targets)
        self.assertEqual(targets["hello"],(2,4))
        r=dict(anchor="a.c",alt="wrong.c",rule="supplement",line_keys=["x","all"],brace=29)
        m=dict(supplement={"supplement":{"enabled":True}},lines={"x":dict(total=2,shift=-1)})
        self.assertEqual(mf.apply(m,r),("a.c",29))
        m["lines"]["all"]=dict(total=500,shift=1)
        self.assertEqual(mf.apply(m,r),("a.c",30))
        r["anchor"]=None
        self.assertEqual(mf.apply(m,r),("wrong.c",None))
        m["supplement"]["supplement"]["enabled"]=False
        self.assertEqual(mf.apply(m,r),(None,None))

    def test_sparse_or_poor_history_withheld(self):
        self.assertFalse(mf.allow(6,6))
        self.assertFalse(mf.allow(970,1000))
        self.assertTrue(mf.allow(995,1000))
        self.assertTrue(mf.score(0,0)==0)
        self.assertLess(mf.score(900,1000),0.9)

    def test_module_holdout_not_available_to_fit(self):
        ids=[str(i)+".ko" for i in range(25)]
        a=next(p for p in ids if mf.holdout(p))
        b=next(p for p in ids if not mf.holdout(p))
        proposals={(p,"fn"):dict(anchor="a.c",line_keys=["all"],brace=12,alt=None) for p in (a,b)}
        targets={(a,"fn"):("a.c",15),(b,"fn"):("a.c",12)}
        keep=lambda m:not mf.holdout(m)
        first=mf.learn(proposals,targets,keep)
        targets[(a,"fn")]=("a.c",43)
        self.assertEqual(first,mf.learn(proposals,targets,keep))
        self.assertEqual(first["lines"]["all"]["total"],1)


if __name__=="__main__":
    unittest.main()
