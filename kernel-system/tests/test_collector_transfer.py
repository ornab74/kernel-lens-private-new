# SPDX-License-Identifier: GPL-2.0-only
import sys
from pathlib import Path
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import collector_transfer as study
from collector_model import model,projection,errors
from formatter_fit import fit,rounded
from surface import ROOT,read,tag


class Transfer(unittest.TestCase):
    def setUp(self):
        self.x=np.array([[i/80,(i%3)/12] for i in range(1,61)])
        self.y=self.x@np.array([-2,1])
        self.sd=np.ones(60)*.3
        self.tasks=list(range(25))+list(range(35))
        self.z=np.array([[.12,.04],[.12,.06],[.07,.07],[.2,.09],[.18,.2],[.1,.1]])
        self.noise=np.array([.2]*6)
        self.cost=np.array([2,1,2,4,3,1])
        self.labels=study.ORDER

    def plan(self):
        return model(self.x,self.y,self.sd,self.tasks,self.z,self.noise,self.cost,self.labels)

    def test_all_training_jobs_omitted_together(self):
        p=self.plan()
        self.assertEqual(len(p["folds"]),36)
        self.assertEqual(len(p["order"]),6)
        for fold in p["folds"]:
            prior=np.array([k!=fold["omitted"] for k in self.tasks])
            w,c=fit(self.x[prior],self.y[prior],self.sd[prior])
            self.assertEqual(fold["prediction"],rounded(self.z@w))

    def test_projection_independent_outcomes(self):
        p=self.plan()
        v=projection(p,[0.]*6,p["mean"][p["selected"]])
        self.assertEqual(v["prior"],v["one"])
        v=projection(p,[0.]*6,10.)
        self.assertTrue(max(abs(x-y) for x,y in zip(v["one"],v["prior"]))<1)
        self.assertTrue(all(abs(s-p)<=abs(t-p)+1e-8 for s,t,p in zip(v["guarded"],v["one"],v["prior"])))

    def test_duplicate_or_missing_endpoints(self):
        p=self.plan()
        self.noise[1]=0
        with self.assertRaises(ValueError):
            self.plan()
        with self.assertRaises(ValueError):
            projection(p,[0]*5,0.)
        with self.assertRaises(ValueError):
            errors(["duplicate"]*6,"duplicate",[0]*6,{})
        with self.assertRaises(ValueError):
            errors(self.labels,"unknown/job",[0]*6,{})

    def test_cost_matters(self):
        a=self.plan()
        self.cost[a["selected"]]*=1000
        self.assertNotEqual(a["job"],self.plan()["job"])

    def test_holdouts_never_reuse_selected_result(self):
        for i,label in enumerate(self.labels):
            truth=[0.]*6
            truth[i]=1000.
            truth[(i+3)%6]=100.
            h={k:[0]*6 for k in ("zero","early","prior","one","guarded")}
            scored=errors(self.labels,label,truth,h)
            self.assertEqual(scored["mae_pp"]["remaining"]["prior"],20.)
            self.assertEqual(scored["mae_pp"]["different_job"]["prior"],0.)
            self.assertEqual(len(scored["jobs"]["remaining"]),5)
            self.assertEqual(len(scored["jobs"]["different_job"]),4)

    def test_aggregation_before_ratios(self):
        def trial(n):
            return {"cases":{k:{"kernel":m,"user":m} for k,m in zip(study.NAMES,[100,n,20])}}
        blocks=[{"stack":trial(80),"reportpair":trial(60)} for _ in range(7)]
        r=study.comparison(blocks,study.ARMS["combined"])
        self.assertEqual(r["all"]["change_pp"],10.)
        self.assertEqual(r["all"]["lower"],7)
        self.assertEqual(r["cases"]["hostprobe"]["change_pp"],25.)
        self.assertEqual(r["cases"]["netprobe"]["lower"],0)
        self.assertEqual(r["cases"]["hostprobe"]["before"],[80]*7)
        self.assertEqual(r["cases"]["hostprobe"]["after"],[60]*7)

    def test_group_contract(self):
        self.assertEqual(len(study.SEQUENCE),7)
        for row in study.SEQUENCE:
            self.assertCountEqual(study.KEYS,row)
        for j in range(4):
            self.assertCountEqual(study.KEYS,[r[j] for r in study.SEQUENCE[:4]])
        if (ROOT/study.POLICY).is_file():
            self.assertEqual(read(ROOT/study.POLICY),study.rule(ROOT))
        if (ROOT/study.RESULT).is_file():
            from collector_panel import data
            d=data(ROOT)
            self.assertEqual(d["results"],tag(read(ROOT/study.RESULT)))
            self.assertEqual(d["refit"],66)


if __name__=="__main__":
    unittest.main()
