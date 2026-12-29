"""Unit and integration checks for learning an invoice evidence map."""
from dataclasses import replace
import csv
import json
from pathlib import Path
import unittest
import numpy as np
from threadpoolctl import threadpool_limits
from learn import fields, fit, catalogue, prob_stats
from links import choose, counts_by_receipt, decide, fits, Receipt
from queue_lab import (make,replay,automatic,comparison,STEPS,N,FIRST_SEED,
                       BUDGET, BRANCHES, KNOWN)
from measure import amounts, CLAIMS

BASE=Path(__file__).resolve().parent/"reference"
OBS=BASE/"observations"
RESULTS=BASE/"results"


class RecordChecks(unittest.TestCase):
    def setUp(self):
        self.rec=Receipt(3,7,4,1)
        self.branches=np.array([0,0,1,1,2,3,4,5])
        self.needs=np.array([1,7,3,9,0,1,1,1])
        self.local=np.array([False,False,False,False,False,False,False,True])
        self.profile=np.array([3,3,3,4,-1,3])

    def resolve(self, record, tick=1):
        return decide(self.branches,self.needs,self.local,self.profile,[record],tick)

    def test_directional_coverage(self):
        # A wide record answers narrow questions, including a recorded change.
        links,changed=self.resolve(self.rec)
        np.testing.assert_array_equal(links,[0,0,0,-1,-1,-1,-1,-1])
        np.testing.assert_array_equal(changed,[0,1,0,0,0,0,0,0])
        small=replace(self.rec,covers=1,changed=0)
        np.testing.assert_array_equal(self.resolve(small)[0],[0,-1,-1,-1,-1,-1,-1,-1])

    def test_result_sign_does_not_establish_scope(self):
        a,changed=self.resolve(self.rec)
        b,clean=self.resolve(replace(self.rec,changed=0))
        np.testing.assert_array_equal(a,b)
        self.assertTrue(changed.any() and not clean.any())

    def test_revoke_with_time_or_dispute(self):
        for tick in (0,9,10):
            self.assertTrue(np.all(self.resolve(self.rec,tick)[0]<0))
        for args in (dict(disputed=True),dict(trusted=False),dict(scope=("other",)),
                     dict(changed=8),dict(covers=0),dict(profile=-1),dict(profile=24)):
            self.assertTrue(np.all(self.resolve(replace(self.rec,**args))[0]<0))
        self.assertTrue(np.any(self.resolve(self.rec,8)[0]>=0))

    def test_profile_change_invalidates_links(self):
        links,_=self.resolve(self.rec)
        self.assertTrue(np.all(links[:2]>=0))
        self.profile[0]=0
        self.assertTrue(np.all(self.resolve(self.rec)[0][:2]<0))
        self.profile[0]=-1
        self.assertTrue(np.all(self.resolve(self.rec)[0][:2]<0))

    def test_identical_behavior_different_requirements(self):
        # The two cases belong to the very same branch, so the field is identical.
        # Their tests differ, hence their answers differ.
        a,_=self.resolve(self.rec)
        self.assertEqual(self.branches[2],self.branches[3])
        self.assertEqual((a[2],a[3]),(0,-1))

    def test_duplicate_profile_rejected(self):
        with self.assertRaises(ValueError):
            decide(self.branches,self.needs,self.local,self.profile,[self.rec,self.rec],1)
        with self.assertRaises(ValueError):
            choose(np.ones((1,4))*.25,[-1],np.array([[1,1]]),[self.rec,self.rec],1)

    def test_scoring_matches_enumeration(self):
        rng=np.random.default_rng(1801)
        need = np.array([1,3,4,7,5,0,6,9])
        group = np.array([0,1,0,3,2,1,1,0])
        loc = np.array([0,0,0,0,0,1,0,0],bool)
        recs=[Receipt(0,7,2,1),Receipt(1,3,0,1)]
        counts=counts_by_receipt(group,need,loc,4,recs,1)
        for _ in range(10):
            proba=rng.dirichlet(np.ones(3),size=4)
            known=np.array([-1,-1,0,-1])
            picks,scores=choose(proba,known,counts,recs,3)
            self.assertNotIn(2,picks)
            brute=np.zeros(4)
            for g in range(4):
                for h in range(3):
                    guess=np.full(4,-1)
                    guess[g]=h
                    parent,_=decide(group,need,loc,guess,recs,1)
                    brute[g]+=proba[g,h]*(parent>=0).sum()
            brute[2]=0
            np.testing.assert_allclose(brute[picks],scores)
            self.assertEqual(picks[0],brute.argmax())

    def test_unknowns_stay_open_even_at_certainty(self):
        known=np.array([-1])
        choices=np.array([[0.,0.,0.,1.]])
        pick,score=choose(choices,known,np.array([[9]]),[self.rec],1)
        self.assertEqual(score[0],9)
        np.testing.assert_array_equal(known,[-1])
        self.assertTrue(np.all(decide(np.array([0]),np.array([1]),np.array([False]),
                                      known,[self.rec],1)[0]<0))

    def test_bad_scores(self):
        for bad in ([0.,0.,.8,.5],[.1,.5,-.1,.5],[float('nan')]*4):
            with self.assertRaises(ValueError):
                choose(np.array([bad]),np.array([-1]),np.ones((1,1)),[self.rec],1)
        for k in (-1,1.5):
            with self.assertRaises(ValueError):
                choose(np.ones((1,4))*.25,np.array([-1]),np.ones((1,1)),[self.rec],k)


class ReplayChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x=fields(OBS)
        cls.changes=np.load(OBS/"compared.npy",allow_pickle=False)[-24:]
        cls.meta=json.loads((OBS/"meta.json").read_text())
        cls.q=make(FIRST_SEED,cls.changes)
        with threadpool_limits(limits=1):
            cls.model=fit(cls.x["fit"],cls.x["cal"])
            cls.ref=catalogue(cls.x["test"])
            cls.branch=cls.q.history(cls.x["test"],1)
            cls.scores=cls.model.scores(cls.branch,cls.ref,1)

    def test_no_shared_family_or_amount(self):
        lists=self.meta['split']
        self.assertEqual(len(set(sum(lists.values(),[]))),24)
        names = self.meta['fonts']
        self.assertEqual(len({r['sha256'] for r in names.values()}),24)
        self.assertEqual(len(set(amounts()+CLAIMS)),52)
        self.assertEqual(self.meta['catalogue_amounts']+self.meta['archive_amounts'],amounts())
        self.assertEqual(len(self.x['fit']),48)

    def test_original_invoice_reproduced(self):
        self.assertEqual(self.changes[3,0],0)
        self.assertEqual(self.changes[7,0],91)

    def test_metric_normalization_and_equivalence(self):
        for p in self.scores.values():
            np.testing.assert_allclose(p.sum(axis=1),1.,atol=1e-10)
        standalone=self.model.metric_only(self.branch,self.ref,1)
        np.testing.assert_allclose(self.scores["metric"],standalone)
        self.assertGreater(np.linalg.eigvalsh(self.model.within).min(),0)

    def test_order_equivariance(self):
        a=self.model.metric_only(self.branch[::-1],self.ref[::-1],1)
        np.testing.assert_allclose(a[::-1,::-1],self.scores["metric"],atol=1e-11)

    def test_no_lookahead_or_verdict_leak(self):
        p=self.scores["metric"]
        _,_,a=replay(self.q,p,details=True)
        flipped=make(FIRST_SEED,1-(self.changes!=0))
        _,_,b=replay(flipped,p,details=True)
        self.assertEqual(a["log"],b["log"])
        np.testing.assert_array_equal(a["parent"],b["parent"])
        self.assertTrue(np.any(a["changed"]!=b["changed"]))
        future=replace(self.q,receipts=[self.q.receipts[0]]+self.q.receipts[1:][::-1])
        _,_,other=replay(future,p,details=True)
        self.assertEqual(a["log"][0],other["log"][0])

    def test_no_budget_and_full_budget(self):
        p=self.scores['metric']
        none=replay(self.q,p,budget=0)[0]
        full=replay(self.q,p,budget=BRANCHES)[0]
        self.assertEqual(none['supported'],none['baseline'])
        self.assertEqual(full['supported'],full['eligible'])
        self.assertLessEqual(full['checks'],BRANCHES-KNOWN)

    def test_replay_agrees_with_separate_row_check(self):
        q=self.q
        for p in self.scores.values():
            result,trail,d=replay(q,p,details=True)
            all_requests=[r for t in d["log"] for r in t["branches"]]
            self.assertEqual(len(set(all_requests)),BUDGET*STEPS)
            self.assertTrue(np.all(q.confirmed[all_requests]<0))
            seen={r.profile:r for r in q.receipts}
            approved=0
            for i,b in enumerate(q.branch):
                profile=d['confirmed'][b]
                rec=seen.get(profile)
                ok=bool(rec and not q.local[i] and
                        all(not (q.needs[i]&bit) or rec.covers&bit for bit in (1,2,4,8)))
                self.assertEqual(bool(d['parent'][i]>=0),ok)
                if ok:
                    self.assertEqual(q.registry[b],profile)
                    self.assertEqual(bool(q.needs[i]&rec.changed),d['changed'][i])
                    approved+=1
            self.assertEqual(result["supported"],approved)

    def test_stale_fields_and_sparse_matrices(self):
        q=self.q
        self.assertEqual(int(np.sum(q.old!=q.registry)),140)
        status=np.load(RESULTS/'first_queue_status.npy',allow_pickle=False)
        soft=np.load(RESULTS/'first_queue_planning.npy',allow_pickle=False)
        self.assertEqual(status.shape,(N,STEPS))
        self.assertTrue(np.isin(status,[-1,0,1]).all())
        self.assertTrue(np.all((soft>=0)&(soft<=1)))
        expected=replay(q,self.scores["metric"],details=True)[2]
        np.testing.assert_array_equal(status==1,expected["parent"][:,None]==np.arange(STEPS))
        self.assertTrue(np.any(status<0))
        self.assertTrue(np.all(status[q.local]==0))
        self.assertTrue(np.any((soft>=.95)&(status==0)))

    def test_branch_800_is_an_audited_counterexample(self):
        q=self.q
        with (RESULTS/'first_queue_cases.csv').open() as f:
            rows=[r for r in csv.DictReader(f) if int(r['branch_id'])==800]
        self.assertEqual(len(rows),10)
        self.assertEqual(sum(r['receipt']=='5' for r in rows),9)
        self.assertEqual(sum(r['needs']=='AD' and not r['receipt'] for r in rows),1)
        self.assertEqual(sum(r['needs']=='A' for r in rows),6)
        self.assertTrue(all(r['confirmed_at']=='8' for r in rows))
        self.assertEqual(q.registry[800],14)
        self.assertGreater(self.scores['metric'][800,2],.999)
        self.assertLess(self.scores['metric'][800,14],.001)

    def test_adversarial_predictions_cannot_add_false_edges(self):
        q=self.q
        wrong=np.eye(24)[(q.registry+1)%24]
        s,_,d=replay(q,wrong,details=True)
        truth=comparison(q,q.registry)[0]
        self.assertTrue(np.all((d['parent']<0)|(d['parent']==truth)))
        false=automatic(q,wrong)
        self.assertGreater(false['proposed'],0)
        self.assertEqual(false['proposed'],false['unsupported'])


if __name__=='__main__':
    unittest.main()
