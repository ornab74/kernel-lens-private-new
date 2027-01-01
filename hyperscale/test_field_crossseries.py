"""Exercise the new-series design without reading a held-out measurement."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from hyperscale.crossseries import audit, design, guests, learn, portable, scoring, study
from hyperscale.forward import design as forward, learn as prior
from hyperscale.shadow import package, qualify, reader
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

    def test_whitening_matches_weighted_normal_equations(self):
        p = "applications"
        samples = learn.history(*self.rows, self.stocks, p)
        rng = np.random.default_rng(1741)
        samples.y[:] += rng.normal(size=samples.y.shape)
        scales = {v: rng.uniform(0, 10, size=(len(PANELS[p]), 9)) for v in self.stocks}
        info = {v: (None, s, None) for v, s in scales.items()}
        rows = [(v, token, None, tuple(label for label, x in zip(learn.TERMS[:7], features[:7])
                                       if x), y, None, f, mix)
                for v, token, features, y, f, mix in
                zip(samples.releases, samples.controls, samples.x, samples.y, samples.prior,
                    samples.mix, strict=True)]
        a, w = audit.direct(rows, info)
        b, d = learn.fit(samples, scales)
        np.testing.assert_array_equal(a, b)
        for i, option in enumerate(learn.OPTIONS):
            if option in d:
                np.testing.assert_allclose(w[i], d[option], atol=1e-11, rtol=1e-10)
        v = learn.combine(samples, scales)
        for i, row in enumerate(rows):
            rows[i] = (*row[:5], samples.suite[i], *row[6:])
        self.assertEqual(audit.votes(rows, info, v), v["votes"])

    def test_lock_and_phase_separation(self):
        self.assertEqual([len(list(guests.subjects(m))) for m in study.STAGES], [18, 8, 192, 26])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "evaluation preceded"):
                study.no_targets(root)
            for row in guests.subjects("anchor"):
                path = guests.path(root, row)
                path.parent.mkdir(exist_ok=True, parents=True)
                path.touch()
            study.no_targets(root)
            with self.assertRaisesRegex(ValueError, "late cold"):
                study.freeze(root, False)
            guests.path(root, next(guests.subjects("evaluate"))).touch()
            with self.assertRaisesRegex(ValueError, "evaluation preceded"):
                study.no_targets(root)

    def test_known_gains_and_attempt_failure(self):
        trials = [{**r, "trial": str(i), "counts": dict.fromkeys(PANELS[r["panel"]],
                   100 if r["build"] == "reference" else 99)}
                  for i, r in enumerate(guests.subjects("evaluate"))]
        suite = {k: (-1. if k == "cold" else 0.) for k in scoring.METHODS}
        estimates = {p: {k: {"suite_pct": suite,
                              "job_pct": {m: dict.fromkeys(jobs, v) for m, v in suite.items()}}
                         for k in design.TARGETS} for p, jobs in PANELS.items()}
        pairs = scoring.pairs(trials, estimates)
        self.assertEqual(len(pairs), 144)
        report = scoring.analyze(pairs, estimates, {"a": "failed attempt"})
        np.testing.assert_allclose(report["block_gain_95_pp"]["cold"]["refit"], (1., 1.))
        self.assertEqual(report["macro_mae_pp"]["cold"], 0.)
        self.assertTrue(report["checks"]["cold_gain"])
        self.assertFalse(report["checks"]["complete_quality"])
        self.assertFalse(report["checks"]["update_over_cold"])
        with self.assertRaisesRegex(ValueError, "assignment"):
            scoring.pairs(trials[1:]+[trials[-1]], estimates)
        with self.assertRaisesRegex(ValueError, "assignment"):
            scoring.pairs(trials, estimates, anchor=True)

    def test_portable_vectors_and_operator_stop(self):
        rng = np.random.default_rng(916)
        params = {"terms": list(learn.TERMS), "panels": {},
                  "options": [list(k) for k in learn.OPTIONS]}
        update, estimates = {}, {}
        for panel, jobs in PANELS.items():
            rows = learn.history(*self.rows, self.stocks, panel)
            rows.y[:] += rng.normal(size=rows.y.shape)*.01
            rows.suite[:] += rng.normal(size=rows.suite.shape)*.01
            old = prior.train(rows.take(rows.releases != forward.RELEASE), diagnostic=True)
            doc, projected = learn.calibrate(rows, self.stocks, self.model, panel, old)
            params["panels"][panel] = doc
            cold = {k: {"suite_pct": {"cold": d["cold"][0]}, "job_pct": {"cold": d["cold"][1]}}
                    for k, d in projected.items()}
            anchor = {"build": design.ANCHOR, "measured_pct": -.3, "panel": panel}
            update[panel], estimates[panel] = learn.update(self.model, cold, anchor, [100]*3, panel)
        meta = package.parameters(self.model, "a"*64, [])
        meta["prospective_stage"] = "updated"
        meta["residuals"] = portable.collapse(self.model, params, update)
        for key, recipe in design.TARGETS.items():
            for panel in PANELS:
                target = estimates[panel][key]
                actual = reader.projection(meta, panel, recipe)
                self.assertAlmostEqual(actual["change_pct"], target["suite_pct"]["updated"], 8)
                for j in PANELS[panel]:
                    self.assertAlmostEqual(actual["jobs_pct"][j], target["job_pct"]["updated"][j], 8)
        with TemporaryDirectory() as tmp:
            image = Path(tmp)/"kernel"
            image.write_bytes(b"fixture")
            sha = reader.identity(image)
            recipe = list(design.TARGETS["mib-pair-sfv"])
            expected = reader.projection(meta, "standard", recipe)
            entry = {"release": design.RELEASE, "name": "mib-pair-sfv", "model": "updated",
                     "components": recipe, "verified_panels": {"standard": reader.signature(expected)}}
            data = {**reader.BASE, "images": {sha: entry}, "models": {"updated": meta}}
            bundle = Path(tmp)/"reader.pyz"
            bundle.write_bytes(package.package(data)[0])
            code, out = qualify.invoke(bundle, "--image", image)
            self.assertEqual((code, out["reason"]), (3, "prospective_research_only"))
            code, out = qualify.invoke(bundle, "--image", image, "--research")
            self.assertEqual((code, out["change_pct"]), (0, expected["change_pct"]))
            code, out = qualify.invoke(bundle, "--image", image, "--research", disable=True)
            self.assertEqual((code, out["reason"]), (3, "operator_disabled"))
