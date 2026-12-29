#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Donor sensitivity must only reduce the propagation of the selected workload."""
import copy
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from surface import tag,read
from probe_guard import conservative,propose,policy,POLICY,TARGETS


class Sensitivity(unittest.TestCase):
    def test_unanimous_direction_only(self):
        m=[[2,-3,2,1,0],[5,-2,0,-1,2],[3,-9,1,3,-1]]
        np.testing.assert_equal(conservative(m),[2,-2,0,0,0])

    def test_no_extrapolation(self):
        m=np.random.default_rng(923).normal(size=(4,1500))
        y=conservative(m)
        self.assertTrue(np.all(np.abs(y)<=np.abs(m[0])))
        self.assertTrue(np.all(y*m[0]>=0))
        self.assertTrue(np.allclose(conservative(m[::-1]),y))
        self.assertTrue(np.allclose(conservative(-m),-y))

    def test_malformed(self):
        for data in ([],[[2,1]],[[1],[np.nan]],[[np.inf],[2]],np.empty((4,0))):
            with self.assertRaises(ValueError):
                conservative(data)

    def inputs(self):
        ids=["probe","similar","opposite","uncertain"]
        s=SimpleNamespace(ids=ids,train=[0,1],input_hash="input",sim=np.ones((4,4)),
                          cost=np.ones(4),noise=np.full(4,.15))
        labels={"a":[1,1,-1,3],"b":[2,2,-2,-1],"c":[3,3,-3,4]}
        p=dict(donors=list(labels),labels=labels,overlap={k:[1]*4 for k in labels},
               order=ids,selected="probe",mean=[2,2,-2,2],inputs="input")
        f=dict(plan=tag(p),observed=2.4,predicted=[2.4,2.4,-2.4,2.3])
        return s,p,f

    def test_donors_reverse_the_residual(self):
        s,p,f=self.inputs()
        expected=copy.deepcopy(f)
        result=propose(s,p,f)
        self.assertEqual(result["supported"][:3],[.4,0.,0.])
        self.assertEqual(result["predicted"][:3],[2.4,2.,-2.])
        self.assertEqual(set(result["omissions"]),set(p["donors"]))
        self.assertEqual(expected,f)
        f.update(observed=5)
        self.assertGreater(propose(s,p,f)["supported"][1],0)

    def test_no_held_out_job_or_wrong_bank(self):
        s,p,f=self.inputs()
        s.train=[1,2]
        with self.assertRaises(ValueError):
            propose(s,p,f)
        s.train=[0]
        p["donors"][0]="wrong"
        with self.assertRaises(ValueError):
            propose(s,p,f)

    def test_recorded_targets(self):
        self.assertEqual(TARGETS,("armplusstack","rvstack"))
        if (ROOT/POLICY).is_file():
            self.assertEqual(read(ROOT/POLICY),policy(ROOT))


if __name__=="__main__":
    unittest.main()
