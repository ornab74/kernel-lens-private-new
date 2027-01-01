"""Tests of the forward design and learner, independent of incoming measurements."""

from collections import Counter, defaultdict
import unittest

try:
    import numpy as np
except ImportError:
    np = None

from hyperscale.forward import design
from hyperscale.transport import design as second
from hyperscale.unseen import design as first
from hyperscale.unseen.model import TRAIN, terms
from hyperscale.unseen.records import PANELS

if np is not None:
    from hyperscale.forward import learn


class ForwardDesignTests(unittest.TestCase):
    def test_complement(self):
        sources = (TRAIN, first.RECIPES, second.NEW, design.CANDIDATES)
        observed = Counter(frozenset(z) for m in sources for z in m.values())
        self.assertEqual(len(observed), 96)
        self.assertEqual(set(observed.values()), {1})
        self.assertEqual([len(s) for s in sources], [10, 24, 24, 38])
        for z in observed:
            self.assertEqual(len({first.FILES[k] for k in z}), len(z))
        self.assertIn(b"6.12.124 Kernel Configuration", design.config("6.12.124"))
        with self.assertRaises(ValueError):
            design.config(second.RELEASE)

    def test_allocation(self):
        count = 0
        for p in PANELS:
            schedule = design.schedule(p)
            self.assertEqual(schedule, design.schedule(p))
            blocks = defaultdict(list)
            names = Counter()
            for r in schedule:
                blocks[r["block"]].append(r)
                names[r["build"]] += 1
            self.assertEqual(names.pop("reference"), 44 if p == "standard" else 6)
            self.assertEqual(set(names), set(design.CANDIDATES if p == "standard" else design.EXTRA))
            self.assertEqual(set(names.values()), {4} if p == "standard" else {3})
            count += len(schedule)
            for rows in blocks.values():
                self.assertEqual(len({r["cycle"] for r in rows}), 1)
                self.assertEqual([r["slot"] for r in rows], list(range(1, 1+len(rows))))
                keys = {r["build"] for r in rows}
                self.assertEqual(len(keys), len(rows))
                keys.remove("reference")
                groups = {design.stratum(p, name) for name in keys}
                self.assertEqual(len(groups), 1)
                self.assertEqual(len(keys), 4 if groups == {"small"} else 3)
        self.assertEqual(count, 268)
        self.assertEqual({k.rsplit("-", 1)[0] for k in design.EXTRA}, set(first.REPORTS))


def artificial():
    """Create exact, non-constant entry costs with no reference noise."""
    model = {"counts": {}, "scale": 1, "rates": {"field": dict.fromkeys(terms(), -1)},
             "features": {}}
    one, two = [], []
    for panel, jobs in PANELS.items():
        model["features"][panel] = {j: {h: 5+i for _, h in terms().values()}
                                    for i, j in enumerate(jobs)}
        model["counts"][panel] = {"base": {"n": 1, "sums": {j: 50000+i for i, j in enumerate(jobs)}}}
        for v in (*first.RELEASES, second.RELEASE):
            if v in first.RELEASES:
                rows, recipes, dest, label = first.schedule(v, panel), first.RECIPES, one, "observed_jobs_pct"
            else:
                rows, recipes, dest, label = second.schedule(panel), second.CANDIDATES, two, "job_pct"
            for row in rows:
                if row["build"] == "reference":
                    continue
                block = f'{v}/{panel}/{row["block"]}'
                z = recipes[row["build"]]
                n = sum(set(g) <= set(z) for g, _ in terms().values())
                job = {j: -100*n*(5+i)/(50000+i) for i, j in enumerate(jobs)}
                total = -100*n*sum(5+i for i in range(len(jobs)))/sum(50000+i for i in range(len(jobs)))
                dest.append({**row, "candidate": block+"/"+row["build"], "reference": block,
                             "measured_pct": total, label: job})
    return model, one, two


@unittest.skipIf(np is None, "forward estimates need NumPy")
class ForwardLearningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model, cls.one, cls.two = artificial()

    def data(self, panel, rows=None):
        return learn.observations(rows if rows is not None else self.one, self.two,
                                  dict.fromkeys(learn.PREVIOUS, self.model), panel)

    def test_folds_purge_shared_control_and_entire_subset(self):
        for panel in PANELS:
            data = self.data(panel)
            inclusion = np.zeros(len(data.x))
            for name, train, valid in learn.folds(data):
                self.assertEqual(set(data.masks[valid]), {name})
                self.assertNotIn(name, data.masks[train])
                self.assertTrue(set(data.controls[train]).isdisjoint(data.controls[valid]))
                inclusion += valid
            np.testing.assert_array_equal(inclusion, np.ones_like(inclusion))
        with self.assertRaisesRegex(ValueError, "assignments"):
            self.data("standard", self.one[1:])
        bad = [{**self.one[0], "reference": "different"}] + self.one[1:]
        with self.assertRaisesRegex(ValueError, "shared"):
            self.data("standard", bad)

    def test_empty_training_fold_gives_prior(self):
        data = self.data("exporter")
        source = data.take(data.releases != "6.12.100")
        empty, = [source.take(keep) for _, keep, _ in learn.folds(source) if not keep.any()]
        self.assertFalse(learn.coefficients(empty).any())

    def test_block_gls_matches_explicit_whitening(self):
        data = self.data("applications")
        rng = np.random.default_rng(619)
        data.y[:] += rng.normal(size=data.y.shape)
        cov = np.eye(len(data.x)) + (data.controls[:, None] == data.controls[None, :])
        factor = np.linalg.cholesky(cov)
        white = np.linalg.solve(factor, data.x)
        np.testing.assert_allclose(learn.precision_times(data.x, data.controls),
                                   np.linalg.solve(cov, data.x), atol=1e-13)
        for (a, penalty), delta in zip(learn.ALTERNATIVES, learn.coefficients(data), strict=True):
            if penalty is None:
                self.assertFalse(delta.any())
                continue
            basis = np.vstack((white, np.sqrt(penalty * learn.PENALTY)))
            response = np.vstack((np.linalg.solve(factor, data.y-a*data.prior),
                                  np.zeros_like(delta)))
            expected = np.linalg.lstsq(basis, response, rcond=None)[0]
            np.testing.assert_allclose(delta, expected, atol=1e-11)

    def test_exact_and_zero_priors(self):
        result = learn.fit(self.one, self.two, self.model, self.model)
        for panel, doc in result["panels"].items():
            self.assertEqual(doc["models"]["ensemble"]["field_votes"], 8)
            self.assertEqual(doc["models"]["empirical"]["field_votes"], 0)
            self.assertEqual(doc["band"]["half_width_pp"], 0)
            self.assertEqual(doc["band"]["blocks"], 90 if panel == "standard" else 18)
            self.assertEqual(len(doc["folds"]), 8)
            data = self.data(panel)
            data.y[:] = 0
            data.suite[:] = 0
            self.assertEqual(learn.train(data)["models"]["ensemble"]["field_votes"], 0)

    def test_votes_are_deterministic_under_equal_loss(self):
        data = self.data("standard")
        scores = dict.fromkeys("abcdef", [1.]*14)
        doc = learn.vote(scores, learn.coefficients(data))
        self.assertEqual(set(doc["votes"].values()), {0})
        self.assertEqual(doc["field_votes"], 6)
        self.assertFalse(np.asarray(doc["correction_pct"]).any())
