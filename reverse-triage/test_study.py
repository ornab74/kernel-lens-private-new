"""Run with python3 -m unittest -v in this directory."""
import itertools
import unittest
import numpy as np
from threadpoolctl import threadpool_limits

from scheduler import Coverage
from fixture import ROUNDS, SLOTS, fit_models, make_queue, predict, replay
from adaptation import mixture_batch, update_weight, replay_adaptive
from exact import complementary_example, value
from transfer import forecast, invoice_example
from flow import flow, schedule, INCOMING, LIMIT


def exhaustive(a, need, probs, events):
    """Slow independent expected-value reference over all success patterns."""
    events = list(events)
    if not events:
        return 0.
    expect = 0.
    for outcomes in itertools.product((0, 1), repeat=len(events)):
        good = [j for j,y in zip(events, outcomes) if y]
        prob = np.prod([probs[j] if y else 1-probs[j] for j,y in zip(events, outcomes)])
        expect += prob*need[a[:, good].any(axis=1)].sum()
    return expect


class MathChecks(unittest.TestCase):
    def test_prior_to_posterior(self):
        rec = invoice_example()
        self.assertAlmostEqual(rec["prior_need"], .24)
        self.assertAlmostEqual(rec["need_if_clipped"], .148/.22)
        self.assertAlmostEqual(rec["need_if_intact"], .092/.78)
        self.assertAlmostEqual(rec["value"], .60)
        np.testing.assert_allclose(rec["control"], [.24,.24])

    def test_parallel_conditioning(self):
        rng = np.random.default_rng(1)
        joint = rng.dirichlet(np.ones(4), size=5).T
        py, post, before, after = forecast(np.full(5,.2),joint,rng.random((10_000,5)))
        self.assertEqual(after.shape,(10_000,4))
        np.testing.assert_allclose(after@py, before)
        np.testing.assert_allclose(post.sum(axis=1), 1.)
        with self.assertRaises(ValueError):
            forecast([1.], [[1.],[0.]], [[.4]])

    def test_pending_works_in_reverse(self):
        a = np.zeros((105,3))
        a[:80,[0,2]] = 1
        a[80:,1] = 1
        g = Coverage(a)
        p = np.array([.75,.8,.90])
        n = np.ones(105)
        choices = [True,True,False]
        self.assertEqual(g.batch(n,p,choices,1),([0],[60.]))
        selected, values = g.batch(n,p,choices,2,pending=[2])
        self.assertEqual([1,0],selected)
        np.testing.assert_allclose(values, [20, 6])
        np.testing.assert_array_equal(n,np.ones(105))

    def test_scores_and_submodular_bound(self):
        rng = np.random.default_rng(256)
        for _ in range(12):
            a = (rng.random((12,7)) < .35).astype(float)
            p = rng.random(7)
            w = rng.uniform(.1,3,12)
            g = Coverage(a)
            next_jobs, scores = g.batch(w,p,np.ones(7,bool),3,pending=[0])
            used = [0]
            initial = exhaustive(a,w,p,used)
            for j,r in zip(next_jobs,scores):
                candidates = [k for k in range(7) if k not in used]
                prev = exhaustive(a,w,p,used)
                best = max(exhaustive(a,w,p,used+[k])-prev for k in candidates)
                self.assertAlmostEqual(r,best)
                self.assertAlmostEqual(r,exhaustive(a,w,p,used+[j])-prev)
                used.append(j)
            optimum = max(exhaustive(a,w,p,[0]+list(s))-initial
                          for s in itertools.combinations(range(1,7),3))
            self.assertGreaterEqual(sum(scores)+1e-10,(1-1/np.e)*optimum)

    def test_exact_complements(self):
        x = complementary_example()
        self.assertEqual(x['first_field'],0)
        self.assertEqual(x['second_field'],0)
        self.assertEqual(x['both'],.5)
        self.assertEqual(x['second_if_first_pending'],.5)

    def test_redundant_evidence(self):
        self.assertEqual(value([.5,.5],[[[0,1]],[[1,0]]],[[0,0],[1,1]],[0],pending=[1]),0)

    def test_gradient_equals_discrete_step(self):
        a = np.array([[1,1,0],[1,0,0],[0,1,1]],dtype=float)
        b = np.array([8.,12.,10.])
        p = np.array([.8,.75,.9])
        g = Coverage(a)

        def objective(x):
            return b @ (1 - np.prod(1 - a*p*x, axis=1))

        for x in (np.zeros(3), np.array([1.,0.,0.]), np.array([.35,0.,.5])):
            residual = b*np.prod(1 - a*p*x, axis=1)
            gain = p*(g.back @ residual)
            for j in np.flatnonzero(x == 0):
                direction = np.eye(3)[j]
                difference = objective(x+direction)-objective(x)
                self.assertAlmostEqual(gain[j],difference)
                step = 1e-4*direction
                self.assertAlmostEqual(gain[j], (objective(x+step)-objective(x))/1e-4)
        chosen, scores = g.batch(b,p,[True]*3,2)
        self.assertEqual(chosen,[0,2])
        np.testing.assert_allclose(scores,[16.,9.])
        self.assertAlmostEqual(objective(np.array([1.,1.,0.])),24.7)
        self.assertAlmostEqual(objective(np.array([1.,0.,1.])),25.)

    def test_bad_masks_weights_and_probabilities(self):
        with self.assertRaises(ValueError):
            Coverage([[.5,0.]])
        with self.assertRaises(ValueError):
            Coverage([[1.]]).batch([1.],[1.2],[True],1)
        with self.assertRaises(ValueError):
            Coverage([[1.]]).residual([-1.],[.8])
        with self.assertRaises(ValueError):
            Coverage([[1.]]).residual([1.],[np.nan])
        self.assertEqual(Coverage([[1.]]).batch([0.],[.5],[True],1),([],[]))

    def test_cross_expert_value(self):
        a = np.array([[1,1,0,0],[0,1,0,1],[0,0,1,1],[0,0,1,0]])
        g = Coverage(a)
        w = np.array([2.,3.,2.,1.])
        p,q = np.array([.9,.92,.1,.7]), np.full(4,.42)
        selected = mixture_batch(g,w,p,q,.3,np.ones(4,bool),2,[0])
        def ev(js):
            return .3*exhaustive(a,w,p,js)+.7*exhaustive(a,w,q,js)
        used = [0]
        for j in selected:
            self.assertAlmostEqual(ev(used+[j]),max(ev(used+[k]) for k in range(4) if k not in used))
            used.append(j)

    def test_feedback_math(self):
        # Prior odds 1, likelihood ratio 9, posterior .9, then a .02 switch.
        self.assertAlmostEqual(update_weight(.5,[True],np.array([.9]),np.array([.1])),.884)
        self.assertAlmostEqual(update_weight(.5,[False],np.array([.9]),np.array([.1])),.116)


class ReplayChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with threadpool_limits(limits=1):
            cls.q = make_queue(987)
            cls.p = predict(fit_models(),cls.q.x)

    def test_no_usable_record_no_progress(self):
        labels = np.zeros(self.q.graph.m,dtype=bool)
        out = replay(self.q,'trees',self.p,labels)
        self.assertEqual(out["routed"],0)
        self.assertEqual(out["waiting_case_minutes"],10_000*ROUNDS)

    def test_no_future_arrivals(self):
        q = self.q
        arrival = schedule(301)
        altered = arrival.copy()
        altered[altered>1] = 2
        data = q.results()
        first = flow(q,self.p['trees'],arrival,data)
        other = flow(q,self.p['trees'],altered,data)
        self.assertEqual(first[0],other[0])
        for event in first:
            seen = q.graph.n - INCOMING*(ROUNDS-event['minute'])
            self.assertEqual(seen, event['awaiting_evidence'] + event['cumulative_routed'])
            self.assertGreaterEqual(event['open_to_acceptance'],seen-LIMIT*event['minute'])
            self.assertEqual(event['open_to_acceptance'],
                             event['awaiting_acceptance']+event['awaiting_evidence'])

    def test_no_arrivals_matches_static_queue(self):
        q = self.q
        events = flow(q,self.p['trees'],schedule(12,incoming=0),q.results(),capacity=q.graph.n)
        rec = replay(q,'trees',self.p,q.results())
        self.assertEqual([e['cumulative_accepted'] for e in events],rec['by_minute'])
        self.assertEqual(events[-1]['cumulative_cache_hits'],0)

    def test_prior_records_need_valid_scope(self):
        q = self.q
        due = q.due[0,0]
        data = np.zeros(q.graph.m,bool)
        data[due] = True
        arrival = np.ones(q.graph.n,int)*2
        yes = flow(q,self.p['trees'],arrival,data,capacity=0)
        no = flow(q,self.p['trees'],arrival,data,reuse=False)
        eligible = len(q.graph.cases(due))
        self.assertGreater(eligible,0)
        self.assertEqual(yes[0]['cumulative_routed'],0)
        self.assertEqual(yes[-1]['cumulative_routed'],eligible)
        self.assertEqual(yes[-1]['cumulative_cache_hits'],eligible)
        self.assertEqual(yes[-1]['awaiting_acceptance'],eligible)
        self.assertEqual(no[-1]['cumulative_routed'],0)

    def test_no_lookahead(self):
        labels = self.q.results()
        _, a = replay(self.q,'trees',self.p,labels,trace=True)
        _, b = replay(self.q,'trees',self.p,~labels,trace=True)
        self.assertEqual(a[0]["selected"],b[0]["selected"])
        self.assertEqual(a[0]["values_at_pick"],b[0]["values_at_pick"])

    def test_eligibility_and_routing(self):
        q = self.q
        unlinked = q.graph.by_case.getnnz(axis=1)==0
        self.assertEqual(int(unlinked.sum()),500)
        for j in range(q.graph.m):
            self.assertTrue(np.all(q.case_context[q.graph.cases(j)] == q.record_context[j]))
        labels = q.results()
        summary, trace = replay(q,'trees',self.p,labels,trace=True)
        seen = np.zeros(q.graph.n,dtype=bool)
        jobs = set()
        for t,event in enumerate(trace):
            self.assertEqual(len(event['selected']),SLOTS)
            self.assertFalse(jobs.intersection(event['selected']))
            jobs.update(event['selected'])
            for j in event['selected']+event['pending']:
                if labels[j]:
                    seen[q.graph.cases(j)] = True
            self.assertEqual(int(seen.sum()),summary['by_minute'][t])
        self.assertFalse((seen & unlinked).any())

    def test_fixed_experts_equivalent(self):
        q = self.q
        for policy in ('flat','trees'):
            actual, weights = replay_adaptive(q,self.p,'standard',policy)
            fixed = replay(q,policy,self.p,q.results())
            self.assertEqual(actual,fixed['by_minute'])

    def test_unique_cases_bound(self):
        with threadpool_limits(limits=1):
            q = make_queue(34,n=1000,private=True)
            p = {'trees':np.full(q.graph.m,.9)}
            s = replay(q,'trees',p,np.ones(q.graph.m,dtype=bool))
            self.assertLessEqual(s['routed'], SLOTS*ROUNDS+q.due.size)


if __name__ == "__main__":
    unittest.main()
