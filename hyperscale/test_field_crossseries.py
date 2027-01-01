"""Exercise the new-series design without reading a held-out measurement."""

from collections import Counter
from copy import deepcopy
import unittest

import numpy as np

from hyperscale.crossseries import design, learn
from hyperscale.forward import design as forward, learn as prior
from hyperscale.test_field_forward import artificial
from hyperscale.unseen.records import PANELS


def fixture():
    model, one, two = artificial()
    three = []
    for p, jobs in PANELS.items():
        matrix, weights = prior.reference(model, p)
        for row in forward.schedule(p):
            if row["build"] == "reference":
                continue
            x = np.array(prior.indicators(forward.CANDIDATES[row["build"]]))
            y = x @ matrix
            block = f'{forward.RELEASE}/{p}/{row["block"]}'
            three.append({**row, "reference": block, "candidate": block+"/"+row["build"],
                          "measured_pct": float(y @ weights),
                          "job_pct": dict(zip(jobs, y.tolist(), strict=True))})
    return model, (one, two, three)


class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model, cls.rows = fixture()
        cls.stocks = dict.fromkeys(learn.RELEASES, cls.model)

    def test_disjoint_assignment(self):
        self.assertEqual(len({frozenset(z) for z in design.ALL.values()}), 14)
        tally = 0
        for panel in PANELS:
            rows = design.schedule(panel)
            self.assertEqual(rows, design.schedule(panel))
            self.assertEqual({r["build"] for r in design.schedule(panel, True)},
                             {design.ANCHOR, "reference"})
            self.assertNotIn(design.ANCHOR, {r["build"] for r in rows})
            self.assertEqual(len(rows), 48)
            tally += len(rows)*len(PANELS[panel])
            for block in range(1, 13):
                names = [r["build"] for r in rows if r["block"] == block]
                self.assertEqual(len(set(names)), 4)
                self.assertEqual(names.count("reference"), 1)
            for cycle in range(1, 4):
                trials = Counter(r["build"] for r in rows if r["cycle"] == cycle)
                self.assertEqual(trials.pop("reference"), 4)
                self.assertEqual(trials, Counter(design.TARGETS.keys()))
        self.assertEqual(tally, 2352)

    def test_known_field_recovered_after_full_refit(self):
        rows = 0
        for p in PANELS:
            data = learn.history(*self.rows, self.stocks, p)
            rows += len(data.x)
            old = prior.train(data.take(data.releases != forward.RELEASE), diagnostic=True)
            record, result = learn.calibrate(data, self.stocks, self.model, p, old)
            self.assertEqual(set(record["folds"]), set(learn.RELEASES))
            self.assertEqual(sum(r["validation"] for r in record["folds"].values()), len(data.x))
            self.assertEqual(record["votes"], [7]*32)
            matrix, weights = prior.reference(self.model, p)
            for k, recipe in design.CANDIDATES.items():
                truth = np.array(prior.indicators(recipe)) @ matrix @ weights
                self.assertAlmostEqual(result[k]["cold"][0], truth, places=10)
        self.assertEqual(rows, 698)

    def test_omitted_profile_cannot_rescale_training(self):
        p = "applications"
        d = learn.history(*self.rows, self.stocks, p)
        train = d.take(d.releases != forward.RELEASE)
        scale = {k: learn.magnitude(v, p) for k, v in self.stocks.items()}
        original = learn.fit(train, scale)
        scale[forward.RELEASE] *= 10000
        changed = learn.fit(train, scale)
        np.testing.assert_array_equal(original[0], changed[0])
        for k in original[1]:
            np.testing.assert_array_equal(original[1][k], changed[1][k])
        self.assertTrue(set(train.controls).isdisjoint(d.controls[d.releases == forward.RELEASE]))

    def test_bad_source_reference(self):
        one, two, three = self.rows
        with self.assertRaisesRegex(ValueError, "source comparisons"):
            learn.history(one, two, three[1:], self.stocks, "standard")
        changed = [{**three[0], "reference": one[0]["reference"]}, *three[1:]]
        with self.assertRaisesRegex(ValueError, "control"):
            learn.history(one, two, changed, self.stocks, "standard")

    def test_one_candidate_moves_shared_terms_only(self):
        p = "postgres"
        cold = {k: {"suite_pct": {"cold": 0.}, "job_pct": {"cold": dict.fromkeys(PANELS[p], 0.)}}
                for k in design.CANDIDATES}
        before = deepcopy(cold)
        anchor = {"build": design.ANCHOR, "measured_pct": .5, "panel": p}
        stable, updated = learn.update(self.model, cold, anchor, [1000]*3, p)
        noisy, reduced = learn.update(self.model, cold, anchor, [800, 1200, 1000], p)
        self.assertEqual(cold, before)
        self.assertEqual(set(updated), set(design.TARGETS))
        self.assertLess(stable["noise_pp2"], noisy["noise_pp2"])
        self.assertEqual(updated["stock-sf"]["suite_pct"]["updated"], 0.)
        self.assertEqual(updated["stock-sf"]["suite_pct"]["copied"], .5)
        key = "mib-pair-sfv"
        self.assertGreater(updated[key]["suite_pct"]["updated"],
                           reduced[key]["suite_pct"]["updated"])
        self.assertEqual(stable["slopes"]["digits"], 0.)
        with self.assertRaisesRegex(ValueError, "calibration"):
            learn.update(self.model, cold, {**anchor, "build": key}, [1000]*3, p)

    def test_no_observed_signal_disables_update(self):
        stock = deepcopy(self.model)
        p = "exporter"
        for row in stock["features"][p].values():
            row.update(dict.fromkeys(row, 0))
        cold = {k: {"suite_pct": {"cold": 0.}, "job_pct": {"cold": dict.fromkeys(PANELS[p], 0.)}}
                for k in design.CANDIDATES}
        anchor = {"build": design.ANCHOR, "measured_pct": -1., "panel": p}
        doc, _ = learn.update(stock, cold, anchor, [100]*3, p)
        self.assertTrue(all(v == 0 for v in doc["slopes"].values()))
