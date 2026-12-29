# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import host_mix as h


def row(fast=4,small=6,split="train"):
    return dict(split=split,count=8,fast=fast,small=small,padded=2,digits=19)


def example(value=8.):
    return dict(pairwrite=9.,repeat_pair=11.,digits=12.,fieldmix=value)


class NativeComposition(unittest.TestCase):
    def test_marginal_estimate(self):
        with patch.object(h.cf,"predict",return_value=dict(pairwrite=-20.,digits=-40.)):
            self.assertEqual(h.prior({},row(0,6)),-25.)
            self.assertEqual(h.prior({},row(4,8)),-12.5)
            self.assertEqual(h.prior({},row(0,0)),0.)
            self.assertEqual(h.prior({},row(5,5)),0.)
            with self.assertRaises(ValueError):
                h.prior({},row(5,2))

    def test_selector_uses_only_training_distributions(self):
        observed={"t1":row(2),"t2":row(3),"t3":row(5)}
        first,scores=h.choose(observed)
        more=dict(reversed(list(observed.items())))
        more.update(test=row(1,split="reserved"),extra=row(3,split="control"))
        self.assertEqual((first,scores),h.choose(more))
        self.assertIn(first,observed)
        self.assertEqual(scores[first],max(scores.values()))

    def test_no_control_or_future_labels(self):
        groups={"a":row(),"b":row(split="reserved"),"c":row(split="control")}
        initial=dict(a=2.,b=-2.,c=15.)
        self.assertEqual(h.project(groups,initial,{})["estimates"],initial)
        self.assertLess(h.project(groups,initial,{"a":-4.})["estimates"]["b"],-2.)
        for key in ("b","c","missing"):
            with self.subTest(key=key),self.assertRaises(ValueError):
                h.project(groups,initial,{key:1.})
        with self.assertRaises(ValueError):
            h.project(groups,initial,{"a":float("nan")})

    def test_direct_and_control_denominators(self):
        seq=[example()]*16
        x=h.summary(seq)
        self.assertEqual(x["paired"]["cost_pct"],-20.)
        self.assertEqual(x["paired"]["lower"],16)
        self.assertAlmostEqual(x["digits"]["cost_pct"],-100/3)
        self.assertAlmostEqual(x["control"]["median_abs"],200/9)
        for rows in (seq[:15],seq[:15]+[example(0)]):
            with self.assertRaises(ValueError):
                h.summary(rows)

    def test_repeat_threshold_and_both_layouts(self):
        groups={str(i):row(split="reserved") for i in range(28)}
        def compare(a,b):
            seq=[example(a)]*8+[example(b)]*8
            data={k:seq for k in groups}
            return h.score(dict(groups=groups),data,{},{"zero":{k:0 for k in groups}})
        self.assertFalse(compare(8.,8.)["passed"])
        self.assertFalse(compare(1.,11.)["passed"])
        good=compare(7.,7.)
        self.assertTrue(good["passed"])
        self.assertEqual(good["errors"]["zero"],30.)
        self.assertEqual(good["fields"],28*8)

    def test_release_receipts_if_present(self):
        if not (h.ROOT/h.RESULT).exists():
            self.skipTest("host composition still pending")
        doc=h.study("verify")
        self.assertEqual(len(doc["trials"]),176)
        after=h.read(h.ROOT/h.HOME/"after.json")
        self.assertEqual(len(after["fit"]["used"]),40)


if __name__=="__main__":
    unittest.main()
