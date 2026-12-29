#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Properties of source-assisted prediction in registered kernel builds."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import localizer as rank


class RankingTests(unittest.TestCase):
    @staticmethod
    def index():
        return SimpleNamespace(
            active={"mm/page.c","fs/page.c","fs/common.h"},direct={"mm/page.c","fs/page.c"},
            versions={"fs/page.c":"123","mm/page.c":"321"},
            inverted={"walk_page":{"mm/page.c":(11,6),"fs/page.c":(0,15),"fs/common.h":(3,3),
                                   "drivers/unbuilt.c":(11,2)}})

    def test_comments_strings_and_offsets(self):
        raw=(b'/* unreachable(p) {\n */\n#define sample(x) (x)\n'
             b'static int real_name(\n int (*f)(long val))\n{\n'
             b'    call("bogus()"); // nope();\n    return f(1);\n}\n')
        tokens=rank.lexical(raw)
        self.assertEqual(set(tokens),{"sample","real_name","call","f"})
        self.assertEqual(tokens["sample"],(6,3))
        self.assertEqual(tokens["real_name"],(11,4))
        self.assertEqual(tokens["call"],(0,7))
        self.assertEqual(rank.lexical(b'foo(x);\nint foo(int x) {return x;}\n')["foo"],(11,2))

    def test_no_unbuilt_files_or_dwarf_inputs(self):
        inputs=self.index()
        candidates,n=rank.choices(inputs,("mm/page.ko","walk_page.isra.0"),100,"l")
        self.assertEqual(n,3)
        self.assertEqual([r[0] for r in candidates],sorted(inputs.active))
        flags=dict(zip(rank.FEATURES,rank.vector(candidates[-1][-1])))
        self.assertTrue(flags["only_definition"] and flags["module_stem"])
        self.assertTrue(flags["module_directory"] and flags["compiler_clone"])
        self.assertFalse(flags["header"] or flags["tiny"] or flags["large"])
        self.assertEqual(rank.choices(inputs,("","nothing"),100,"l"),([],0))

    def test_logistic_fit_and_veto(self):
        # The same features and frequencies yield identical coefficients.
        hist={1:[0,1000],3:[1000,1000]}
        w=rank.learn(hist)
        self.assertEqual(w,rank.learn(dict(reversed(hist.items()))))
        m=rank.Ranker(w)
        options=[("a.c",2,1),("b.c",1,3)]
        top,level,second,keep=m.predict(options)
        self.assertTrue(keep and level>second)
        self.assertEqual(top,options[1])
        self.assertFalse(m.predict(options+[("c.c",1,3)])[3])
        self.assertFalse(m.predict(options[:1])[3])
        self.assertFalse(rank.Ranker(None).predict(options)[3])
        with self.assertRaises(ValueError):
            rank.learn({1:[2,1]})

    def test_same_proposals_for_different_truth(self):
        # Permuting rows, changing lines or changing the file must not alter the
        # predictions already made by this fit. Later fits may learn the change.
        def replay(path,line):
            h=rank.History()
            h.weights=rank.learn({1:[0,1000],3:[1000,1000]})
            m={"changed":[],"config":"cfg"}
            symbol=["walk_page",path,line,40,"l",""]
            alt=["other","",0,18,"g",""]
            rows=[symbol,alt] if path=="mm/page.c" else [alt,symbol]
            return h.step("k",{"hash":"entry"},self.index(),rows,m,"test")
        a,y=replay("mm/page.c",6)
        b,x=replay("fs/page.c",90)
        self.assertEqual(a["predictions"],b["predictions"])
        self.assertEqual(a["weights_used"],b["weights_used"])
        self.assertNotEqual(a["training"],b["training"])
        self.assertNotEqual(a["results"],b["results"])
        self.assertEqual(y[0][4:],x[0][4:])
        self.assertEqual(a["scores"]["new"]["correct"],1)
        self.assertEqual(b["scores"]["new"]["errors"],1)

    def test_no_repeated_labels_or_duplicate_names(self):
        h=rank.History()
        m={"config":"cfg","changed":[]}
        symbol=["walk_page","mm/page.c",6,40,"g",""]
        def step(rows):
            return h.step("k",{"hash":"x"},self.index(),rows,m,"f")[0]
        self.assertEqual(step([symbol])["added"],1)
        self.assertEqual(step([symbol])["added"],0)
        self.assertEqual(step([symbol,symbol])["duplicates"],2)
        symbol[3]=88
        self.assertEqual(step([symbol])["added"],1)
        m["config"]="cfg2"
        self.assertEqual(step([symbol])["added"],1)

    def test_too_many_references(self):
        inputs=self.index()
        for n in range(rank.POLICY["limit"]):
            path=f"test/new{n}.c"
            inputs.active.add(path)
            inputs.inverted["walk_page"][path]=(0,2)
        choices,total=rank.choices(inputs,("","walk_page"),400,"g")
        self.assertFalse(choices)
        self.assertGreater(total,rank.POLICY["limit"])


if __name__=="__main__":
    unittest.main()
