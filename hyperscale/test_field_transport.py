"""The later release challenge must remain separate from the first study."""

from collections import Counter
import unittest

try:
    import numpy as np
except ImportError:
    np = None

from hyperscale.transport import design
from hyperscale.unseen import design as original
from hyperscale.unseen.model import TRAIN, terms
from hyperscale.unseen.records import PANELS

if np is not None:
    from hyperscale.transport import audit, scoring, update


class TransportDesignTests(unittest.TestCase):
    def test_unseen_recipes_and_version(self):
        known = {frozenset(v) for v in [*TRAIN.values(), *original.RECIPES.values()]}
        new = {frozenset(v) for v in design.NEW.values()}
        self.assertTrue(new.isdisjoint(known))
        self.assertEqual(len(new), 24)
        self.assertEqual(len(design.ALL), 31)
        self.assertTrue(set(design.EXTRA) <= set(design.NEW))
        self.assertNotIn(design.RELEASE, original.RELEASES)
        self.assertIn(b"CONFIG_GET_FREE_REGION=y", design.config(design.RELEASE))
        for recipe in design.CANDIDATES.values():
            self.assertEqual(len({original.FILES[k] for k in recipe}), len(recipe))

    def test_fixed_sizes_and_no_control_sharing_between_cohorts(self):
        n = 0
        for p in PANELS:
            rows = design.schedule(p)
            counts = Counter(r["build"] for r in rows)
            self.assertEqual(counts.pop("reference"), 30 if p == "standard" else 6)
            self.assertEqual(set(counts.values()), {3})
            self.assertEqual(set(counts), set(design.CANDIDATES if p == "standard" else design.EXTRA))
            n += len(rows)
            for i in range(0, len(rows), 4):
                group = rows[i:i+4]
                self.assertEqual(len({r["block"] for r in group}), 1)
                self.assertEqual({r["slot"] for r in group}, set(range(1, 5)))
                names = {r["build"] for r in group} - {"reference"}
                self.assertEqual(len(names), 3)
                self.assertEqual(len({k in design.NEW for k in names}), 1)
        self.assertEqual(n, 192)


@unittest.skipIf(np is None, "the transport fit uses NumPy")
class TransportLearningTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for release in original.RELEASES:
            for row in original.schedule(release, "standard"):
                if row["build"] != "reference":
                    block = release+"/"+str(row["block"])
                    self.rows.append({**row, "reference": block,
                                      "candidate": block+"/"+row["build"]})

    def test_fold_excludes_both_releases_and_control_siblings(self):
        rows = update.training_rows(self.rows)
        covered = Counter()
        for name, train, valid in update.folds(rows):
            covered.update(valid)
            controls = {rows[i]["reference"] for i in valid}
            self.assertEqual(len(train), 200)
            self.assertEqual({rows[i]["release"] for i in valid}, set(original.RELEASES))
            self.assertFalse(any(rows[i]["build"] == name or rows[i]["reference"] in controls
                                 for i in train))
        self.assertEqual(covered, Counter(range(240)))
        with self.assertRaisesRegex(ValueError, "cohort"):
            update.training_rows(self.rows[:-1])
        self.rows[0]["reference"] = "wrong"
        with self.assertRaisesRegex(ValueError, "multiplicity"):
            update.training_rows(self.rows)

    def test_schur_reduction_matches_direct_penalized_fit(self):
        rng = np.random.default_rng(56)
        x = rng.normal(size=(4, 30, 6))
        y = x.sum(axis=2)+rng.normal(size=(4, 30))*.1
        gram, rhs = update.moments(x, y, [k//3 for k in range(30)])
        shared, local = .12, .18
        a = np.diag([1/shared**2]*6 + [1/local**2]*24)
        b = np.zeros(30)
        for j in range(4):
            indices = np.r_[:6, (j+1)*6:(j+2)*6]
            a[np.ix_(indices, indices)] += np.tile(gram[j], (2, 2))
            b[indices] += np.tile(rhs[j, :, 0], 2)
        direct = np.linalg.solve(a, b)
        common, by_job = update.partial_pool(gram, rhs, shared, local)
        np.testing.assert_allclose(common/update.UNIT, 1+direct[:6], atol=1e-8)
        np.testing.assert_allclose(by_job/update.UNIT, 1+direct[:6]+direct[6:].reshape(4, 6),
                                   atol=1e-8)
        compressed = audit.reduced(x, y, [k//3 for k in range(30)])
        for g, l in update.GRID:
            u, v = audit.direct(compressed, g, l)
            s, t = update.partial_pool(gram, rhs, g, l)
            np.testing.assert_array_equal(u, s/update.UNIT)
            np.testing.assert_array_equal(v, t/update.UNIT)

    def test_known_multiplier_recovered_without_target_runs(self):
        jobs = PANELS["standard"]
        fake = {"scale": 1, "rates": {"field": {k: -1 for k in terms()}},
                "counts": {"standard": {"base": {"n": 1, "sums": dict.fromkeys(jobs, 10000)}}},
                "features": {"standard": {j: {ch: 50 for _, ch in terms().values()} for j in jobs}}}
        x, mix = update.matrices(fake, "standard", [original.RECIPES[r["build"]] for r in self.rows])
        true = x.sum(axis=2)*.8
        for i, row in enumerate(self.rows):
            row["observed_jobs_pct"] = dict(zip(jobs, true[:, i]))
            row["measured_pct"] = float(mix @ true[:, i])
        result = update.learn(fake, self.rows)
        selected = result["validation"][result["selected_index"]]
        self.assertLess(selected["cv_mae_pp"], .001)
        self.assertGreater(result["validation"][0]["cv_mae_pp"], .1)
        total, values, _ = update.apply(fake, result, "standard", original.RECIPES[self.rows[0]["build"]])
        self.assertAlmostEqual(total, self.rows[0]["measured_pct"], places=3)
        self.assertEqual(set(values), set(jobs))
        result["by_job"][0][0] = -1
        with self.assertRaisesRegex(ValueError, "multipliers"):
            update.apply(fake, result, "standard", ())

    def test_exclude_repeated_recipes_and_score_shared_blocks(self):
        runs, results = [], {}
        for panel, jobs in PANELS.items():
            results[panel] = {}
            for row in design.schedule(panel):
                name = row["build"]
                total = 100 if name == "reference" else (110 if name in design.ANCHORS else 99)
                runs.append({**row, "counts": dict.fromkeys(jobs, total), "trial": len(runs)})
                pct = {k: (-1 if k == "updated" else 0) for k in scoring.ALL_METHODS}
                results[panel][name] = {"suite_pct": pct, "job_pct":
                                       {k: dict.fromkeys(jobs, v) for k, v in pct.items()}}
        comparisons = scoring.comparisons(runs, results)
        report = scoring.analyze(comparisons, True)
        self.assertTrue(report["passes_transfer_targets"])
        self.assertFalse(report["production_authorized"])
        self.assertEqual(report["cohorts"]["new"]["methods"]["updated"]["mae_pp"], 0)
        self.assertEqual(report["cohorts"]["anchors"]["methods"]["updated"]["mae_pp"], 11)
        self.assertEqual(report["standard_block_gain_95_pp"]["field"], [1.0, 1.0])
        self.assertFalse(scoring.analyze(comparisons, False)["passes_transfer_targets"])
        with self.assertRaisesRegex(ValueError, "assignment"):
            scoring.comparisons(runs[:-1], results)
        with self.assertRaisesRegex(ValueError, "duplicate guest"):
            scoring.comparisons([*runs[:-1], {**runs[-1], "trial": 1}], results)


if __name__ == "__main__":
    unittest.main()
