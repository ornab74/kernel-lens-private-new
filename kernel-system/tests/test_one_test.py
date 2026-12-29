#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Binary evidence, a constrained single-job choice and held-out comparison."""
import sys
from pathlib import Path
import unittest
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import one_test as model


class Evidence(unittest.TestCase):
    def test_multiple_definitions(self):
        rows=[["abc","foo.c",1,25,"g",""],["def","foo.c",9,4,"g",""],
              ["def","foo.c",21,6,"l",""],["xyz","foo.c",22,3,"g","foo.ko"]]
        self.assertEqual(model.sizes(rows,{k:"foo.c" for k in ("abc","def","xyz")}),{"abc":25})

    def test_both_sizes_needed(self):
        a,b={"a":4,"b":3},{"a":6,"b":2}
        h=np.array([[4,1],[1,0]])
        x=model.similarity((a,b),(a,dict(b,b=5)),["a","b"],h)
        np.testing.assert_allclose(x,[2/3,1])
        np.testing.assert_allclose(model.similarity((a,b),({"a":5},b),["a","b"],h),0)
        with self.assertRaises(ValueError):
            model.similarity((a,b),(a,b),["a","b"],h*0)

    def test_limited_weight_and_psd(self):
        y=np.array([[1.,2.,3.],[5.,4.,3.],[0.,1.,4.]])
        w,p,c=model.pool(y,np.eye(3))
        np.testing.assert_allclose(w.sum(axis=1),1)
        self.assertTrue(np.all(w.diagonal()>.9))
        self.assertLess(p[0],1.1)
        self.assertGreaterEqual(np.linalg.eigvalsh(c).min(),-1e-12)
        _,avg,_=model.pool(y,np.zeros_like(y))
        np.testing.assert_allclose(avg,y.mean(axis=1))
        with self.assertRaises(ValueError):
            model.pool(y,np.eye(3)*2)

    def test_never_query_holdout_or_diagonal_only(self):
        ones=np.ones(4)
        c=np.diag([100.,1.,1.,1.])
        c[2,3]=c[3,2]=1.
        j,r,w,cap=model.pick(c,np.ones((4,4)),ones,ones,[0,1,2])
        self.assertEqual(j,2)
        self.assertEqual(r[0],0.)
        np.testing.assert_allclose(w,[0,0,1/3,1/3])
        self.assertAlmostEqual(cap,2*np.sqrt(3))

    def test_expensive_observation_and_noise(self):
        c=np.ones((3,3))
        j,_,_,_=model.pick(c,c,np.ones(3),np.array([4.,2.,1.]),[0,1])
        self.assertEqual(j,1)
        j,_,_,_=model.pick(c,c,np.array([.1,2.,1.]),np.ones(3),[0,1])
        self.assertEqual(j,0)
        with self.assertRaises(ValueError):
            model.pick(c,c,np.ones(3),np.zeros(3),[1])

    def test_bounded_correction(self):
        plan=dict(order=["a","b","c"],selected="b",mean=[0.,2.,3.],gain=[0.,.25,-.5],limit=1.)
        self.assertEqual(model.prediction(plan,98.)["predicted"],[0.,2.25,2.5])
        self.assertEqual(model.prediction(plan,-98.)["predicted"],[0.,1.75,3.5])
        self.assertFalse(model.prediction(plan,2.)["clipped"])

    def test_guest_selects_in_panel_order(self):
        ids=["memstat","smaps","netstat","snmp"]
        ranked=["memstat","smaps","snmp","netstat"]
        self.assertEqual(model.requested_order(ids,ranked),["noop",*ids])
        for malformed in (["memstat","not-in-suite"],[],["snmp","snmp"]):
            with self.assertRaises(ValueError):
                model.requested_order(ids,malformed)

    def test_score_disjoint(self):
        ids=["a","b","c","d"]
        args=(ids,["d"],"a",[0]*4,dict(test=[99,88,1,3]))
        doc=model.summarize(*args,["b"])
        self.assertEqual(doc["holdout"]["scores"]["test"]["mae_pp"],3)
        self.assertEqual(doc["unselected"]["scores"]["test"]["mae_pp"],2)
        with self.assertRaises(ValueError):
            model.summarize(*args,["b","d"])

if __name__=="__main__":
    unittest.main()
