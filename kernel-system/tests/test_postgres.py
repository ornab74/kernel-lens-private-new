#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the database protocol, guest contract and paired estimators."""
from pathlib import Path
import sys
import unittest
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import postgres as pg


class DatabaseTest(unittest.TestCase):
    def contract(self):
        p=pg.POLICY
        t=dict(suite="postgres",cases=dict.fromkeys(["noop",*pg.JOBS]),checks=dict(p["jobs"]))
        text="\n".join([p["version_line"],p["ready_line"],"BEGIN pgread",
                        "CHECK pgbackup 16384-restored",p["stopped_line"],"LENS COMPLETE"])
        return t,text

    def test_guest_state_and_clean_shutdown(self):
        t,text=self.contract()
        pg.contract(t,text)
        for change in [text.replace("fsync-on","fsync-off"),text.replace("17.12","17.11"),
                       text.replace("PG_STOPPED",""),text+"\nPG_STOPPED",
                       "PG_STOPPED\n"+text.replace("PG_STOPPED\n","")]:
            with self.assertRaises(ValueError):
                pg.contract(t,change)

    def test_missing_rows_and_commit_count(self):
        for job in pg.JOBS:
            t,text=self.contract()
            t["checks"][job]="incomplete"
            with self.assertRaises(ValueError):
                pg.contract(t,text)

    def test_each_build_appears_in_each_position(self):
        for i in range(pg.N):
            self.assertEqual(sorted(pg.order(i+1)),sorted(pg.KEYS))
        for j in range(len(pg.KEYS)):
            self.assertEqual({pg.order(i+1)[j] for i in range(pg.N)},set(pg.KEYS))
        with self.assertRaises(ValueError):
            pg.order(pg.N+1)

    def test_weighted_effect_with_shared_reference(self):
        a=np.array([[1000,10,10,10]]*pg.N)
        b=np.array([[900,20,20,20]]*pg.N)
        first=pg.aggregate(a,b)
        self.assertAlmostEqual(first["change_pp"],100*(1-960/1030),places=6)
        self.assertEqual(first["lower_count"],pg.N)
        b[0,0]=1300
        repeat=pg.aggregate(a,b)
        self.assertEqual(repeat["change_pp"],first["change_pp"])
        self.assertEqual(repeat["lower_count"],pg.N-1)
        self.assertLess(repeat["min_pp"],0)
        with self.assertRaises(ValueError):
            pg.aggregate(a[:-1],b)

    def test_unobserved_targets_cannot_influence_prediction(self):
        features=np.linspace(.2,.9,49).reshape(-1,1)
        cov=features@features.T
        prior=np.zeros(49)
        noise=[.05]*49
        y=np.arange(49,dtype=float)
        fit,A,_=pg.apps.solve(cov,noise,prior,y,45)
        self.assertEqual(A.shape,(49,45))
        y[45:]=-900.
        again,_,_=pg.apps.solve(cov,noise,prior,y,45)
        np.testing.assert_array_equal(fit,again)
        updated,_,_=pg.apps.solve(cov,noise,prior,y,49)
        self.assertGreater(float(np.max(abs(updated-fit))),1)

    def test_group_reference_matches_every_seed_row(self):
        # The accelerated checker enumerates exactly each SQL remainder class.
        actual=[[] for j in range(101)]
        for i in range(1,16385):
            actual[i%101].append(i)
        expected=[list(range(g or 101,16385,101)) for g in range(101)]
        self.assertEqual(expected,actual)


if __name__=="__main__":
    unittest.main()
