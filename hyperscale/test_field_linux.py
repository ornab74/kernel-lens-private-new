import unittest
from copy import deepcopy
from fractions import Fraction as Q
from pathlib import Path

from hyperscale.linux_field.extract import SYSTEM, bin_calls, checked_trial, image_record, read
from hyperscale.linux_field.model import SCALE, fit, overlap, profile_changes, score


class LinuxExtractionTests(unittest.TestCase):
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
