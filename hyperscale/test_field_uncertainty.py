"""Pairing, abstention and leakage checks for the supplementary analysis."""

from collections import defaultdict
import unittest

from hyperscale.unseen import design, uncertainty


class CalibratedBandTests(unittest.TestCase):
    def test_full_fold_withdrawal(self):
        rows = defaultdict(lambda: [(0, 0)])
        for r in design.calibration():
            rows[r["build"]].append((r["cycle"], r["block"]))
        for i in range(1, 7):
            train, test = uncertainty.holdout({"samples": {"standard": rows}, "features": {}}, i)
            kept = train["samples"]["standard"]
            self.assertTrue(all(c != i for v in kept.values() for c, _ in v))
            self.assertEqual(sum(len(v) for v in kept.values()), 70)
            self.assertEqual(sum(len(v) for v in test.values()), 12)
            self.assertTrue(all(c == i and j == b for b, x in test.items() for c, j in x.values()))
        self.assertEqual(sum(len(v) for v in rows.values()), 82)

    def test_touching_zero_abstains_and_block_fails_on_one_miss(self):
        rows = [{"predictions_pct": {"field": p}, "measured_pct": y,
                 "error_pp": {"field": abs(p-y)}, "release": "r", "block": 1, "cycle": 1}
                for p, y in [(-1, 0), (1, 2), (-2, 0), (3, 3)]]
        report = uncertainty.assess(rows, 1, 90)
        self.assertEqual(report["pair_coverage"], .75)
        self.assertEqual(report["covered_blocks"], 0)
        self.assertEqual(report["abstained"], 2)
        self.assertEqual(report["wrong_direction"], 1)
        self.assertEqual(report["mean_interval_score_pp"], 7)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            uncertainty.assess(rows[:3], 1, 90)


if __name__ == "__main__":
    unittest.main()
