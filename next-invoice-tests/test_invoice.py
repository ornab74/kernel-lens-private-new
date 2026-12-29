"""Independent checks of the optimization, replay boundaries and examples."""
import csv
import itertools
import math
from pathlib import Path
import unittest

import numpy as np
from threadpoolctl import threadpool_limits
from links import Receipt
from optimizer import (apply_plan, demand, MODES, charge, optimize, first_budget, current_masks,
                       joint_one, score_plan, satisfied, letters)
from offline import previous, ranker, recover, fetch, lookup_order, FIRST_SEED, read, csv_rows
from run import decision
from stream import run_window, top_indices, POLICIES

REF=Path(__file__).resolve().parent/"reference"


def brute(hist,e,mode):
    """Independent enumeration, including every profile's full target subset."""
    choices=[[t for t in range(16) if (t|m)==t] for m in e]
    def cost(m,t):
        if m==t:
            return 0
        if mode=="launch":
            return 1
        if mode=="extend":
            return int(t).bit_count()-int(m).bit_count()
        return int(t).bit_count()
    cap=sum(cost(m,15) for m in e)
    scores=np.zeros(cap+1)
    for end in itertools.product(*choices):
        used=sum(cost(m,t) for m,t in zip(e,end))
        gain=sum(hist[h,a] for h,t in enumerate(end) for a in range(1,16)
                 if a&t==a and a&e[h]!=a)
        scores[used]=max(scores[used],gain)
    return np.maximum.accumulate(scores)


class ExactAllocation(unittest.TestCase):
    def test_all_budgets_random_small_instances(self):
        rng=np.random.default_rng(452)
        for k in range(15):
            e=rng.integers(0,16,size=3)
            hist=rng.integers(0,9,size=(3,16))
            hist[:,0]=0
            if k%2:
                hist=hist*rng.uniform(.1,1.,size=hist.shape)
            for mode in MODES:
                expected=brute(hist,e,mode)
                got=optimize(hist,e,mode)
                np.testing.assert_allclose([p.value for p in got],expected,rtol=1e-11)
                for b,p in enumerate(got):
                    self.assertLessEqual(p.cost,b)
                    self.assertAlmostEqual(p.value,score_plan(hist,e,p,mode))
                    self.assertEqual(p.cost,first_budget(got,p.value).cost)
                    self.assertTrue(np.all((apply_plan(e,p,mode)&e)==e))

    def test_complementary_bundle_can_change_optimal_choice(self):
        hist=np.zeros((2,16))
        hist[0,1]=8
        hist[1,3]=30
        curve=optimize(hist,np.zeros(2,int))
        self.assertEqual(curve[1].actions,((0,1),))
        self.assertEqual(curve[2].actions,((1,3),))
        self.assertEqual(curve[2].value,30)
        self.assertEqual(curve[3].value,38)
        self.assertIsNone(first_budget(curve,39))

    def test_cost_semantics(self):
        hist=np.zeros((1,16))
        hist[0,15]=17
        hist[0,1]=3
        e=np.array([7])
        for mode,cost in [('fresh',4),('extend',1),('launch',1)]:
            curve=optimize(hist,e,mode)
            self.assertEqual(curve[-1].value,17)
            self.assertEqual(curve[-1].cost,cost)
            self.assertEqual(curve[cost-1].value,0)
        self.assertEqual(charge(15,15,"fresh"),0)
        with self.assertRaises(ValueError):charge(7,8,"extend")

    def test_order_and_empty_demand(self):
        empty=np.zeros((3,16))
        for mode in MODES:
            self.assertTrue(all(p.cost==p.value==0 for p in optimize(empty,np.array([15,0,7]),mode)))
        self.assertEqual(letters(15),"ABCD")
        self.assertEqual(letters(9),"AD")

    def test_scope_expiry_and_conflict(self):
        recs=[Receipt(1,3,1,3),Receipt(3,7,0,5,disputed=True)]
        self.assertEqual(current_masks(recs,8).sum(),3)
        self.assertEqual(current_masks(recs,9).sum(),0)
        self.assertEqual(current_masks(recs,2).sum(),0)
        with self.assertRaises(ValueError):current_masks([recs[0],recs[0]],8)

    def test_bad_inputs(self):
        h=np.zeros((2,16))
        for bad in (np.array([0,-1]),np.array([1,16]),np.array([1.,2.])):
            with self.assertRaises(ValueError):optimize(h,bad)
        with self.assertRaises(ValueError):optimize(h,np.zeros(2,int),"other")
        h[1,2]=np.nan
        with self.assertRaises(ValueError):optimize(h,np.zeros(2,int))
        with self.assertRaises(ValueError):
            demand([0],[0],[False],[-1])
        with self.assertRaises(ValueError):
            demand([0],[1],[False],[-1],np.array([[.2,.4]]),size=2)

    def test_marginalization_is_not_confirmation(self):
        b=np.array([0,0,1,1,2])
        n=np.array([1,3,2,1,1])
        loc=np.array([0,0,1,0,0],bool)
        confirmed=np.array([-1,0,-1])
        q=np.array([[.25,.75],[0,1],[0,1.]])
        h=demand(b,n,loc,confirmed,size=2)
        pred=demand(b,n,loc,confirmed,q,2)
        self.assertEqual(h.sum(),1)
        self.assertEqual(pred.sum(),4)
        self.assertAlmostEqual(pred[0,1],1.25)
        self.assertEqual(pred[1,3],.75)
        np.testing.assert_array_equal(confirmed,[-1,0,-1])

    def test_joint_choice_exhaustively(self):
        # Exactly integrate the hidden profiles of two unconfirmed branches.
        b=np.array([0,0,0,1,1,2,2,2,2,2])
        n=np.array([1,2,3,4,1,1,1,4,4,7])
        local=np.zeros(len(n),bool)
        local[5]=True
        known=np.array([1,-1,-1])
        p=np.array([[.9,.1],[.3,.7],[.8,.2]])
        e=np.array([3,0])
        start=satisfied(b,n,local,known,e).sum()
        for mode in MODES:
            for limit in (0,1,2):
                options=[e]
                for h in range(len(e)):
                    for t in range(16):
                        if t&e[h]!=e[h] or t==e[h]:continue
                        price=1 if mode=="launch" else (t^int(e[h]) if mode=="extend" else t).bit_count()
                        if price!=1:continue
                        end=e.copy()
                        end[h]=t
                        options.append(end)
                def expectation(opts,ids):
                    total=0
                    for a,c in itertools.product(range(2),repeat=2):
                        shown=known.copy()
                        truth=np.array([1,a,c])
                        shown[list(ids)]=truth[list(ids)]
                        total+=p[1,a]*p[2,c]*(satisfied(b,n,local,shown,opts).sum()-start)
                    return total
                pick=joint_one(b,n,local,known,e,p,limit,mode)
                self.assertAlmostEqual(pick.forecast,max(expectation(target,ids) for target in options
                     for ids in itertools.combinations((1,2),limit)))
                self.assertAlmostEqual(pick.forecast,
                          expectation(apply_plan(e,pick.plan,mode),pick.lookups))


class SavedQueue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with threadpool_limits(limits=1):
            cls.s,cls.register=recover(FIRST_SEED,ranker(),previous()[FIRST_SEED])
        cls.order,_=lookup_order(cls.s)
        cls.all_known=fetch(cls.s,cls.register,cls.order)
        cls.hist=cls.s.histogram(cls.all_known)

    def test_original_identity_and_partition(self):
        s=self.s
        self.assertEqual(s.ready().sum(),1752)
        self.assertEqual(len(self.order),571)
        self.assertEqual(s.ready(self.all_known).sum(),2069)
        self.assertEqual((~s.ready(self.all_known)&~s.local).sum(),7431)
        self.assertEqual(s.local.sum(),500)
        self.assertTrue(np.all(self.hist[:,15]>0))

    def test_bound_and_saturation(self):
        for mode,target in zip(MODES,(96,78,24)):
            curve=optimize(self.hist,self.s.evidence,mode)
            self.assertEqual(curve[-1].value,7431)
            self.assertEqual(first_budget(curve,7431).cost,target)
            self.assertLess(curve[target-1].value,7431)
        self.assertEqual(int(self.hist[:,15].sum()),int(np.sum((self.s.needs==15)&~self.s.local)))

    def test_hidden_inventory_cannot_select_the_plan(self):
        s=self.s
        true,p=decision(s,self.register,16,"fresh",True)
        false,q=decision(s,(self.register+1)%24,16,"fresh",True)
        self.assertEqual(p['choices'],q['choices'])
        self.assertEqual(p["parent"],q["parent"])
        self.assertEqual(true["forecast"],false["forecast"])
        self.assertNotEqual(true["additional"],false["additional"])
        self.assertEqual(true["additional"],194)

    def test_first_batch_and_inventory_only(self):
        d,_=decision(self.s,self.register,16,"fresh",False)
        self.assertEqual(d['additional'],65)
        d,_=decision(self.s,self.register,16,"launch",True)
        self.assertEqual(d["scope"],"Noto Sans 18 px [ABCD]")
        self.assertEqual(d["additional"],536)
        self.assertEqual(d["already_confirmed"],254)
        with self.assertRaises(ValueError):fetch(self.s,self.register,[58])

    def test_reserved_bound_no_duplicate_lookups(self):
        stats,records,extra=run_window(self.s,self.register,detail=True)
        ids=[int(x) for r in records for x in r["branch_ids"].split()]
        self.assertEqual(len(set(ids)),384)
        self.assertEqual(len(set(r["profile"] for r in records)),24)
        self.assertEqual(set(x['branch_id'] for x in extra)|set(ids),set(self.order))
        self.assertEqual(stats['inventory_needed'],187)
        self.assertEqual(stats['inventory_blocked'],625)
        self.assertEqual(stats['open'],1125)
        self.assertEqual(stats['terminal'],stats['terminal_bound'])
        self.assertEqual(stats['answered_of_original_waiting'],7123)
        self.assertEqual(sum(r['newly_supported'] for r in extra),625)

    def test_rollover_with_variable_lookup_capacity(self):
        for k in (0,3,16,24,40):
            stats=run_window(self.s,self.register,slots=k)
            self.assertEqual(stats["terminal"],stats["terminal_bound"])
            self.assertEqual(stats["queries"],min(k*24,571))
            self.assertEqual(stats['inventory_needed'],max(0,571-24*k))
            self.assertEqual(stats['terminal']+stats['inventory_blocked']+stats['local'],10000)

    def test_stored_csv_reconciles(self):
        rows=csv_rows(REF/"remaining_cases.csv")
        self.assertEqual(len(rows),8248)
        self.assertEqual(len({x["case_id"] for x in rows}),8248)
        self.assertEqual(sum(x['path']=='local evidence' for x in rows),500)
        self.assertEqual(sum(x['path']=='reuse' for x in rows),317)
        for k,n in [('inventory16',65),('single16',194),('suite16',536)]:
            self.assertEqual(sum(bool(x[k]) for x in rows),n)
        self.assertEqual(sum(int(x["gain"]) for x in csv_rows(REF/"suite_order.csv")),7431)
        self.assertTrue(all(int(x["cases_needing_all_four"])>0 for x in csv_rows(REF/"suite_order.csv")))

    def test_saved_renewal_order(self):
        stats,steps,extra=run_window(self.s,self.register,"original_waiting",detail=True)
        self.assertEqual(stats["terminal"],8875)
        self.assertEqual(stats["progress1"],536)
        rows=csv_rows(REF/"renewal/next_test_order.csv")
        self.assertEqual(len(rows),36)
        self.assertEqual([int(x["total_original_cases"]) for x in rows[:24]],
                         [x["original_remainder_answered"] for x in steps])
        self.assertEqual(int(rows[-1]["original_still_open"]),500)
        self.assertTrue(all(x["amounts"]=="" for x in rows[24:]))
        self.assertEqual(sum(int(x["branch_lookups"]) for x in rows[24:]),len(extra))

    def test_verified_records_only_after_both_requirements(self):
        rows=csv_rows(REF/"renewal/case_trace.csv")
        self.assertEqual(len(rows),8248)
        self.assertEqual(len({x["case_id"] for x in rows}),8248)
        self.assertEqual(sum(1 for x in rows if x["outcome"]=="needs extra lookup"),625)
        for r in rows:
            i=int(r["case_id"])
            if self.s.local[i]:
                self.assertEqual(r["ready_step"],"")
                self.assertEqual(r["outcome"],"local evidence")
            else:
                self.assertEqual(int(r["ready_step"]),max(int(r["test_step"]),int(r["inventory_step"])))
                self.assertEqual(int(r["profile"]),self.register[int(r["branch_id"])])

    def test_expiry_forces_full_renewal(self):
        fresh=np.zeros(24,int)
        self.assertFalse(satisfied(self.s.branch,self.s.needs,self.s.local,self.all_known,fresh).any())
        for mode,expected in zip(MODES,(96,96,24)):
            last=optimize(self.hist,fresh,mode)[-1]
            self.assertEqual(last.cost,expected)
            self.assertEqual(last.value,9500)


if __name__=="__main__":
    unittest.main()
