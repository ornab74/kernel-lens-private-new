"""Synthetic tests without opening any held-out Linux measurement."""

from collections import Counter
from copy import deepcopy
import unittest

import numpy as np

from hyperscale.unseen import model
from hyperscale.unseen.records import PANELS
from hyperscale.workloads import audit, design, guests, learn, portable, runtime, scoring
from hyperscale.shadow import reader


def fixture():
    doc = {"features": {}, "counts": {}, "rates": {"field": dict.fromkeys(model.terms(), -3),
           "exposure": dict.fromkeys(model.terms(False), -2)}, "scale": 1}
    for p, jobs in PANELS.items():
        doc["features"][p] = {j: {e: (i+k*7) % 53 for k, (_, e) in enumerate(model.terms().values())}
                              for i, j in enumerate(jobs)}
        doc["counts"][p] = {name: {"sums": {j: 100000-i for j in jobs}, "n": 1}
                            for i, name in enumerate(model.TRAIN)}
    history, stock = [], {}
    for module in learn.SOURCES:
        initial = module is learn.first
        rows = []
        for version in learn.first.RELEASES if initial else (module.RELEASE,):
            stock[version] = doc
            for p, jobs in PANELS.items():
                for r in module.schedule(version, p) if initial else module.schedule(p):
                    if r["build"] == "reference":
                        continue
                    token = f'{version}/{p}/{r["block"]}'
                    name = r["build"]
                    y = {j: -(len(module.ALL[name])+i/10)/20 for i, j in enumerate(jobs)}
                    label = "observed_jobs_pct" if initial else "job_pct"
                    rows.append({**r, "reference": token, "candidate": token+"/"+name, label: y})
        history.append(rows)
    target = {"features": {j: {e: (i+k*13) % 67 for k, (_, e) in enumerate(model.terms().values())}
                           for i, j in enumerate(design.JOBS)},
              "samples": [dict.fromkeys(design.JOBS, 100000+i) for i in range(3)]}
    return doc, history, stock, target


def evaluation():
    return [{**r, "trial": str(i), "counts": dict.fromkeys(design.JOBS, 10000 if
             r["build"] == "reference" else 10000-i)}
            for i, r in enumerate(design.schedule())]


class WorkloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.history, cls.stock, cls.target = fixture()
        cls.data = learn.source_rows(cls.history, cls.stock)
        cls.fit = learn.select(cls.data)
        cls.out = learn.forecast(cls.fit, cls.doc, cls.target)

    def test_registration(self):
        self.assertEqual([len(list(guests.subjects(k))) for k in guests.STAGES], [6, 80, 24])
        self.assertEqual(len(set(design.JOBS) & set(learn.groups())), 0)
        self.assertEqual(len(design.ALL), 13)
        self.assertEqual(len(set(self.data.family)), 12)
        self.assertAlmostEqual(self.data.weight.sum(), 49)
        for i in range(1, 6):
            counts = Counter(r["build"] for r in design.schedule() if r["cycle"] == i)
            self.assertEqual(counts.pop("reference"), 4)
            self.assertEqual(dict(counts), dict.fromkeys(design.TARGETS, 1))

    def test_runtime_and_outputs(self):
        self.assertEqual(len(runtime.overlay()) % 512, 0)
        self.assertIn(b"bench/application.py\0", runtime.overlay())
        self.assertIn("guest.cpio", runtime.load())
        valid = {"prepare": "5715811", "invariants": "0"*64,
                 **{k: runtime.OUTPUT[k.removesuffix("stats")] for k in design.JOBS}}
        runtime.answers(valid)
        with self.assertRaisesRegex(ValueError, "output"):
            runtime.answers({**valid, "ledgerstats": "wrong"})

    def test_missing_training_and_reference_swap(self):
        changed = deepcopy(self.history)
        changed[-1][0]["reference"] = "other"
        with self.assertRaisesRegex(ValueError, "control"):
            learn.source_rows(changed, self.stock)
        changed[-1].pop(0)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            learn.source_rows(changed, self.stock)

    def test_correlation(self):
        ids = np.array([2, 0, 1, 0, 0, 2])
        x = np.arange(24.).reshape(6, 4)
        weight = (ids+1.)/10
        whitened = audit.whiten(x, ids, weight)
        precision = learn.precision(x, ids, weight)
        np.testing.assert_allclose(whitened.T @ whitened, x.T @ precision)

    def test_holdout_does_not_change_fitting_scale(self):
        mask = self.data.family != "monitor"
        changed = deepcopy(self.data)
        changed.density[~mask] *= 500
        changed.y[~mask] *= -10000
        for a, b in zip(learn.fit(self.data, mask), learn.fit(changed, mask), strict=True):
            np.testing.assert_array_equal(a, b)

    def test_verification_and_conservation(self):
        result = audit.verify(self.data, self.fit, self.out, self.doc, self.target)
        self.assertEqual(result["groups"], 12)
        self.assertTrue(result["same_votes"])
        self.assertEqual(len(self.fit["selection"]["transfer"]["votes"]), 32)
        self.assertEqual(len(self.out["forecasts"]), 12)
        item = self.out["forecasts"]["digits-bv"]
        self.assertEqual(item["channel_pp"]["transfer"]["ledger"]["mib/network"], 0)
        changed = deepcopy(self.out)
        changed["forecasts"]["digits-bv"]["suite_pct"]["transfer"] += .01
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            scoring.pairs(evaluation(), changed)

    def test_no_exposure_gives_no_effect(self):
        target = deepcopy(self.target)
        for features in target["features"].values():
            features.update(dict.fromkeys(features, 0))
        forecasts = learn.forecast(self.fit, self.doc, target)
        for row in forecasts["forecasts"].values():
            for key in ("transfer", "zero_prior", "field", "exposure"):
                self.assertEqual(row["suite_pct"][key], 0)

    def test_portable_projects_every_term(self):
        compact = portable.project(self.doc, self.fit, self.target, "f"*64)
        for name, recipe in design.TARGETS.items():
            result = reader.projection(compact, design.PANEL, recipe)
            locked = self.out["forecasts"][name]
            self.assertAlmostEqual(result["change_pct"], locked["suite_pct"]["transfer"], 9)
            for j in design.JOBS:
                self.assertAlmostEqual(result["jobs_pct"][j], locked["job_pct"]["transfer"][j], 9)

    def test_schedule_and_block_analysis(self):
        trials = evaluation()
        pairs = scoring.pairs(trials, self.out)
        result = scoring.analyze(trials, pairs, self.out, {"rejection": True})
        self.assertFalse(result["checks"]["no_rejected_attempts"])
        self.assertEqual(result["primary"]["transfer"]["n"], 480)
        self.assertEqual(result["suite"]["transfer"]["n"], 60)
        self.assertEqual(result["reference_dispersion"]["n"], 60)
        self.assertEqual(result["gains"], scoring.comparison(pairs[::-1], "job_mae_pp"))
        with self.assertRaisesRegex(ValueError, "repeated"):
            scoring.pairs([*trials[:-1], trials[0]], self.out)
        with self.assertRaisesRegex(ValueError, "sampling"):
            scoring.comparison(pairs[:-1], "job_mae_pp")
