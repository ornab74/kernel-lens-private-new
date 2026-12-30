import unittest
from copy import deepcopy
from decimal import Decimal as D, localcontext
from fractions import Fraction as Q
from pathlib import Path
from tempfile import TemporaryDirectory

from hyperscale.linux_field.audit import counts, evaluate, pairing_sensitivity
from hyperscale.linux_field.catalog import registered, select
from hyperscale.linux_field.compare import compare, identify, measured_change
from hyperscale.linux_field.extract import (SYSTEM, bin_calls, checked_trial, fingerprint,
                                            image_record, read)
from hyperscale.linux_field.figure import chart
from hyperscale.linux_field.forecast import forecast
from hyperscale.linux_field.model import SCALE, fit, overlap, profile_changes, score
from hyperscale.linux_field.study import HERE, rounded
from hyperscale.linux_field.transfer import panels


class LinuxExtractionTests(unittest.TestCase):
    def test_registered_images_and_profile_fields(self):
        images = registered()
        saved = read(HERE / "results/catalog.json")
        self.assertEqual(set(images.values()), set(saved["fields"]))
        self.assertEqual(fingerprint(saved["fields"]), saved["fields_sha256"])
        self.assertEqual(profile_changes(saved["fields"]), saved["profiles"])
        self.assertEqual(select(images, [SYSTEM / "builds/digits/bzImage"]), ["base", "digits"])
        with self.assertRaisesRegex(ValueError, "no matching kernel"):
            select(images, [SYSTEM / "config/linux.config"])

    def test_cross_build_counts_are_aligned(self):
        fields = read(HERE / "results/catalog.json")["fields"]
        comparisons, records = panels(fields)
        self.assertEqual(len(records), 84)
        self.assertEqual(len(set(records.values())), len(records))
        self.assertEqual(sum(len(v)-1 for v in comparisons.values()), 9)
        for groups in comparisons.values():
            for samples in groups.values():
                self.assertEqual(len(samples), 7)
                for row in samples:
                    self.assertEqual(row.keys(), fields["base"]["hits"].keys())

    def test_payload_and_manifest_are_both_required(self):
        root = SYSTEM / "builds/base"
        meta = read(root / "build.json")
        actual = image_record(root / "bzImage", meta)
        self.assertEqual(actual["text"], meta["text"])
        with self.assertRaisesRegex(ValueError, "ELF identity"):
            image_record(root / "bzImage", dict(meta, build_id="wrong"))
        with self.assertRaisesRegex(ValueError, "boot image"):
            image_record(SYSTEM / "builds/stack/bzImage", meta)

    def test_bad_trial_rejected(self):
        root = SYSTEM / "logs/tuned/p01-base"
        ref = read(root / "trial.json")
        checked_trial(root, ref, "measure", ref)
        with self.assertRaisesRegex(ValueError, "runtime"):
            checked_trial(root, ref, "measure", dict(ref, firmware="different"))
        with self.assertRaisesRegex(ValueError, "trial/build mismatch"):
            checked_trial(root, dict(ref, image="different"), "measure", ref)

    def test_bucket_conservation(self):
        symbols = [
            ("one", "fs/a.c", 1, 64, "l", ""),
            ("two", "mm/a.c", 1, 65, "l", ""),
            ("ambiguous", "mm/a.c", 1, 60, "l", ""),
            ("ambiguous", "fs/b.c", 1, 60, "l", ""),
            ("mod", "fs/b.c", 1, 60, "l", "b.ko"),
        ]
        counts = {"job": {"one": 3, "two": 2, "ambiguous": 11, "mod": 9, "missing": 1}}
        bins = bin_calls(symbols, counts, {"job": {"prefix": 17}})
        self.assertEqual(bins, {"job": {"fs/le64": 3, "mm/le256": 2, "unknown": 38}})


class WorkloadChangeTests(unittest.TestCase):
    def test_fresh_measurements_reconcile_with_score_records(self):
        paths = [SYSTEM / "builds" / name / "bzImage" for name in ("base", "tuned")]
        root = HERE / "results"
        fresh = rounded(compare(*paths, {}, fresh=True))
        self.assertEqual(fresh, read(root / "fresh-comparison.json"))
        self.assertEqual(fresh["mix"], "measured")
        scores = read(root / "scores.json")
        for report, row in zip(fresh["kernel_instruction_pairs"], scores["rows"], strict=True):
            self.assertEqual(report["change_pct"], row["observed_pct"])
            self.assertEqual(report["mix_delta"], 0)
        self.assertEqual(chart(scores), (root / "forecasts.svg").read_text())

    def test_raw_counter_audit(self):
        with localcontext(prec=50):
            report = evaluate(HERE / "results")
        self.assertEqual(report["workload_forecasts_checked"], 280)
        self.assertEqual(report["assignments"], 40320)
        self.assertLess(report["mae_pp"]["field"], report["mae_pp"]["historical_median"])
        self.assertGreater(report["omit_one_pair_gap_range_pp"][0], 0)

    def test_single_guest_forecast_matches_the_locked_study(self):
        root = HERE / "results"
        image = SYSTEM / "builds/tuned/bzImage"
        result = forecast(image, root / "base/01", "tuned")
        frozen = read(root / "predictions.json")
        first = frozen["forecasts"][0]
        self.assertEqual(result["base_trial"], frozen["base_trials"][0])
        self.assertEqual(rounded(result["predicted_instructions"]), first["estimated"])
        self.assertEqual(result["next_job"], first["selected"])
        self.assertAlmostEqual(result["predicted_change_pct"],
                               100 * (first["total"]/first["reference"] - 1), places=10)
        with self.assertRaisesRegex(ValueError, "outside the archive"):
            forecast(image, SYSTEM / "logs/tuned/p01-base", "tuned")
        with self.assertRaisesRegex(ValueError, "no matched training groups"):
            forecast(image, root / "base/01", "formatter-transfer")

    def test_independent_counter_reader(self):
        root = SYSTEM / "logs/tuned/p01-base"
        expected = read(root / "trial.json")["cases"]
        self.assertEqual(counts(root), {k: v["kernel"] for k, v in expected.items() if k != "noop"})

    def test_pairing_sensitivity_counts_each_assignment_once(self):
        baseline = [D(100), D(110)]
        report = pairing_sensitivity(baseline, baseline, baseline, D(-5))
        self.assertEqual(report["assignments"], 2)
        self.assertEqual(report["assignments_favoring_field"], 1)
        self.assertEqual(report["omit_one_pair_gap_range_pp"], [5, 5])
        self.assertEqual([round(x, 12) for x in report["assignment_gap_range_pp"]], [0, 5])

    def test_simultaneous_change_in_build_and_work(self):
        before = {"a": 3, "b": 1}
        after = {"a": 1, "b": 0}
        result = measured_change({"a": 10, "b": 20}, {"a": 12, "b": 13}, before, after)
        self.assertEqual(result["reference"], 50)
        self.assertEqual(result["candidate"], 12)
        self.assertEqual(result["by_job"], {"a": 6, "b": -7})
        self.assertEqual(result["by_repeat"], {"a": -24, "b": -13})
        self.assertEqual(result["build_delta"], -1)
        self.assertEqual(result["mix_delta"], -37)
        self.assertEqual(result["change_pct"], -76)

    def test_panel_alignment_and_units(self):
        one = {"a": 1}
        for bad in ({}, {"a": 2, "b": 0}, {"a": -1}, {"a": True}, {"a": 1.5}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                measured_change(one, one, one, bad)
        with self.assertRaises(ValueError):
            measured_change(one, one, {"a": 0}, one)
        self.assertEqual(measured_change(one, one, one, {"a": 0})["change_pct"], -100)

    def test_recognize_by_bytes_only(self):
        root = HERE / "results"
        fields = read(root / "fields.json")
        with TemporaryDirectory() as directory:
            other = Path(directory) / "different-name"
            other.symlink_to(SYSTEM / "builds/stack/bzImage")
            self.assertEqual(identify(other, fields), "stack")
        with self.assertRaisesRegex(ValueError, "no unique measured profile"):
            identify(root / "fields.json", fields)

    def test_archive_reconciles_per_job_and_profiles(self):
        paths = [SYSTEM / "builds" / key / "bzImage" for key in ("base", "tuned")]
        result = compare(*paths, {"cc": 2})
        self.assertEqual(result["mix"], "linear projection")
        self.assertEqual(len(result["kernel_instruction_pairs"]), 7)
        for row in result["kernel_instruction_pairs"]:
            self.assertEqual(row["candidate"], row["reference"] + sum(row["by_job"].values())
                             + row["by_repeat"]["cc"])
        profiles = read(HERE / "results/profiles.json")["tuned"]
        self.assertEqual(result["archived_profile_entry_delta"],
                         profiles["change_in_entries"] + profiles["entries_per_workload"]["cc"])


class CountModelTests(unittest.TestCase):
    def setUp(self):
        self.groups = [
            {"base": {"a": v, "b": 100}, "change": {"a": 2*v, "b": 50}}
            for v in (80, 100, 120)
        ]
        self.shares = {"a": {"first": SCALE}, "b": {"first": SCALE}}

    def test_exact_shrinkage_and_forward_response(self):
        model = fit(self.groups, self.shares)
        self.assertEqual(model.slopes, {"first": 1})
        prediction = model.predict({"a": 110, "b": 100})
        self.assertEqual(prediction["estimated"], {"a": 210, "b": 50})
        self.assertEqual(prediction["total"], 260)
        self.assertEqual(prediction["selected"], "a")
        with self.assertRaises(ValueError):
            model.predict({"a": 100})

    def test_profile_weights_affect_the_prediction(self):
        baseline = {"a": 110, "b": 100}
        original = fit(self.groups, self.shares).predict(baseline)
        self.shares["a"]["first"] = SCALE // 2
        reduced = fit(self.groups, self.shares).predict(baseline)
        self.assertEqual(reduced["total"], 250 + Q(10, 3))
        self.assertLess(reduced["total"], original["total"])
        self.assertEqual(original["count_mean"], reduced["count_mean"])

    def test_one_answer_has_limited_scope(self):
        model = fit(self.groups, self.shares)
        pred = model.predict({"a": 90, "b": 100})
        first = score(pred, {"a": 200, "b": 52}, model)
        second = score(pred, {"a": 200, "b": 82}, model)
        self.assertEqual(first["predictions_pct"], second["predictions_pct"])
        self.assertNotEqual(first["observed_pct"], second["observed_pct"])
        self.assertEqual(first["predictions_pct"]["field_one"], 100 * Q(250-190, 190))

    def test_constant_baseline_and_no_uncertainty(self):
        model = fit([self.groups[0]] * 3, self.shares)
        pred = model.predict(self.groups[0]["base"])
        self.assertIsNone(pred["selected"])
        self.assertEqual(pred["total"], 210)
        self.assertEqual(model.slopes, {"first": 0})

    def test_frozen_fields_and_archive(self):
        root = Path(__file__).parent / "linux_field/results"
        fields = read(root / "fields.json")
        self.assertEqual(profile_changes(fields), read(root / "profiles.json"))
        weights = overlap(fields)
        self.assertTrue(all("unknown" not in w and 0 < sum(w.values()) <= SCALE
                            for w in weights.values()))
        changed = deepcopy(fields)
        changed["base"]["calls"] += 1
        with self.assertRaisesRegex(ValueError, "inconsistent profile"):
            profile_changes(changed)


if __name__ == "__main__":
    unittest.main()
