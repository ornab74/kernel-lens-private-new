"""Local checks for cold-build design, deterministic transfer and independent scoring."""

from collections import Counter
from decimal import Decimal
from fractions import Fraction
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from hyperscale.unseen import design, model, quality, records, scoring, training
from hyperscale.unseen.build import config_bytes
from hyperscale.unseen.images import restore_bytes


class DesignTests(unittest.TestCase):
    def test_full_factorial_and_disjointness(self):
        recipes = set(frozenset(v) for v in design.RECIPES.values())
        self.assertEqual(len(recipes), 24)
        self.assertTrue(recipes.isdisjoint(set(frozenset(v) for v in model.TRAIN.values())))
        self.assertTrue(all(len({design.FILES[c] for c in r}) == len(r) for r in recipes))
        self.assertEqual(set(design.CALIBRATORS), set(model.TRAIN) - {"base"})
        self.assertEqual(len(design.calibration()), 72)

    def test_schedule_counts_and_shared_reference(self):
        total, jobs = 0, 0
        for release in design.RELEASES:
            for panel in records.PANELS:
                rows = design.schedule(release, panel)
                total += len(rows)
                jobs += len(rows) * len(records.PANELS[panel])
                self.assertEqual(len({records.path_for(Path("."), r) for r in rows}), len(rows))
                builds = Counter(r["build"] for r in rows if r["build"] != "reference")
                self.assertEqual(set(builds), set(design.RECIPES if panel == "standard"
                                                  else design.EXTERNAL))
                self.assertEqual(set(builds.values()), {5 if panel == "standard" else 3})
                for block in design.blocks(release, panel):
                    self.assertEqual(block["order"].count("reference"), 1)
        self.assertEqual((total, jobs), (444, 11172))

    def test_config_only_changes_the_release_comment(self):
        self.assertEqual(config_bytes("6.12.123").replace(b"6.12.123", b"6.12.122"),
                         config_bytes("6.12.122"))

    def test_no_external_treatment_outcomes(self):
        self.assertTrue(all(k == "base" for p, k, _ in training.history_paths()
                            if p != "standard"))
        self.assertEqual(len(list(training.history_paths())), 72)


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.folder = design.LAB / "logs/base/m01"
        self.row = next(r for r in design.calibration() if r["build"] == "base")
        self.raw = records.pack(self.row, self.folder)
        self.image = records.reference("standard")["image"]

    def test_archive_is_lossless_and_checks_assignment(self):
        data = records.unpack(self.raw, self.row)
        for k, v in data.items():
            self.assertEqual(v, (self.folder / k).read_bytes())
        result = records.inspect_pack(self.raw, self.row, self.image)
        self.assertEqual(len(records.counts(result, "standard")), 35)
        with self.assertRaisesRegex(ValueError, "assignment"):
            records.inspect_pack(self.raw, {**self.row, "block": 999}, self.image)
        with self.assertRaisesRegex(ValueError, "image"):
            records.inspect_pack(self.raw, self.row, "different")

    def test_modified_evidence_is_rejected(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name, value in records.unpack(self.raw, self.row).items():
                (root / name).write_bytes(value)
            (root / "counters.csv").write_bytes(b"1,2,3\n")
            with self.assertRaisesRegex(ValueError, "digest"):
                records.inspect_pack(records.pack(self.row, root), self.row, self.image)

    def test_bounded_parsing_and_atomic_writes(self):
        with self.assertRaisesRegex(ValueError, "image delta mismatch"):
            restore_bytes(b"base", b"wrong", {"bytes": 5, "delta": "unverified"})
        with self.assertRaisesRegex(ValueError, "oversize"):
            records.unpack(gzip.compress(b"a" * records.LIMIT), self.row)
        for raw in (b'{"a":1,"a":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":1e400}'):
            with self.assertRaises(ValueError):
                records.parse(raw)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "file"
            records.put(path, b"one")
            with self.assertRaises(FileExistsError):
                records.put(path, b"two")
            self.assertEqual(path.read_bytes(), b"one")

    def test_kernel_and_contract_records(self):
        for mode, loc in (("audit", "validation/base"), ("kunit", "base/kunit")):
            case = {"build": "base", "release": "6.12.123", "mode": mode}
            raw = records.pack(case, design.LAB / "logs" / loc, quality.FILES)
            result = quality.inspect(raw, case, self.image)
            self.assertTrue(result.get("verified_pages", result.get("passed")) > 0)
            with self.assertRaisesRegex(ValueError, "quality"):
                quality.inspect(raw, case, "wrong")


class ModelTests(unittest.TestCase):
    def test_no_double_count(self):
        x = training.exposures({"seq_put_decimal_ull": 8, "seq_put_decimal_ull_width": 11,
                                "vm_normal_page": 7, "smaps_page_accumulate": 2})
        self.assertEqual((x["wrapper"], x["width"], x["vmlookup"]), (8, 3, 5))
        with self.assertRaisesRegex(ValueError, "nesting"):
            training.exposures({"seq_put_decimal_ull": 8, "seq_put_decimal_ull_width": 7})

    def test_pivoted_solve(self):
        self.assertEqual(model.solve([[0, 2], [1, 1]], [6, 4]), [Decimal(1), Decimal(3)])
        with self.assertRaisesRegex(ValueError, "unidentified"):
            model.solve([[1, 2], [1, 2]], [2, 3])

    def test_joint_term_requires_both_sources(self):
        panel = "exporter"
        feats = {job: {name: int(name == "network")*2 for name in training.ANCHORS}
                 for job in records.PANELS[panel]}
        rates = {c: 0 for c in model.terms()}
        rates.update({"mib/network": -model.SCALE, "mib*digits/network": model.SCALE//2})
        graph = model.graph({"features": {panel: feats}, "rates": {"field": rates}}, panel)
        plain, _ = model.propagate(graph, panel, ("mib",))
        both, terms = model.propagate(graph, panel, ("mib", "digits"))
        self.assertEqual(sum(plain.values()), -6)
        self.assertEqual(sum(both.values()), -3)
        self.assertEqual(terms["mib*digits"], Fraction(3))

    def test_target_samples_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "modified external workload"):
            model.fit({"samples": {"standard": dict.fromkeys(model.TRAIN),
                                   "postgres": {"base": [], "tuned": []}}, "features": {}})


class ScoringTests(unittest.TestCase):
    def test_block_cannot_drop_a_slot(self):
        with self.assertRaisesRegex(ValueError, "incomplete block"):
            scoring.pairs(design.schedule("6.12.123", "standard")[:3], {})

    def test_bootstrap_preserves_shared_control(self):
        rows = [{"release": "6.12.123", "cycle": 1, "block": k, "error_pp":
                 {"sum": value, "field": 0}} for k in (1, 2, 3) for value in (0, 0, 0, 4)]
        result = scoring.resample(rows, 1000)
        self.assertEqual(result["percentile_95_pp"], [1, 1])
        self.assertEqual(result["blocks"], 3)
        with self.assertRaisesRegex(ValueError, "unequal"):
            scoring.resample(rows[:-1], 100)

    def test_decision_is_fail_closed(self):
        forecasts, trials = {}, []
        for panel, jobs in records.PANELS.items():
            forecasts[panel] = {}
            for release in design.RELEASES:
                for i, row in enumerate(design.schedule(release, panel)):
                    reference = row["build"] == "reference"
                    trials.append({**row, "trial": str(i), "counts": dict.fromkeys(
                        jobs, 100 if reference else 99)})
                    forecast = {m: (-1 if m == "field" else 0) for m in model.METHODS}
                    forecasts[panel][row["build"]] = {"suite_pct": forecast,
                        "job_pct": {k: dict.fromkeys(jobs, v) for k, v in forecast.items()}}
        pairs = scoring.pairs(trials, forecasts)
        good = scoring.analyze(pairs, quality_passed=True)
        self.assertTrue(good["lab_shadow_eligible"])
        self.assertFalse(good["production_authorized"])
        self.assertFalse(scoring.analyze(pairs, quality_passed=False)["lab_shadow_eligible"])
        with self.assertRaisesRegex(ValueError, "entire"):
            scoring.analyze(pairs[:-1], quality_passed=True)
        with self.assertRaisesRegex(ValueError, "candidate allocation"):
            scoring.analyze([*pairs[:-1], pairs[-2]], quality_passed=True)
        with self.assertRaisesRegex(ValueError, "quality decision"):
            scoring.analyze(pairs, quality_passed="no")
        trials[0]["slot"], trials[1]["slot"] = trials[1]["slot"], trials[0]["slot"]
        with self.assertRaisesRegex(ValueError, "slot assignment"):
            scoring.pairs(trials, forecasts)
        for row in pairs:
            row["error_pp"]["sum"] = 0
        self.assertFalse(scoring.analyze(pairs, quality_passed=True)["checks"][
            "relative_gain_at_least_10_percent"])


if __name__ == "__main__":
    unittest.main()
