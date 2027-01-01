"""Test the supplementary timing and repeatability checks."""

from collections import Counter
import unittest

from hyperscale.crossseries import design
from hyperscale.measurement import replay
from hyperscale.unseen.records import PANELS


class MeasurementTests(unittest.TestCase):
    def test_reject_old_misaligned_intervals(self):
        examples = replay.rejected()
        self.assertEqual(len(examples), 2)
        for item in examples.values():
            self.assertFalse(item["initial"]["size_ok"])
            self.assertLess(item["initial"]["slack_ns"], 0)

    @staticmethod
    def files(row):
        names = ("noop", *PANELS["exporter"])
        control = row["build"] == "reference"
        serial = "".join(f"RESULT {name} 0 30000000 0 0 0 0 100\n" for name in names)
        csv = "".join(f"{i+1},{10000 if control else 9800},{200000 if not i else 2000000}\n"
                      for i in range(len(names)))
        return serial.encode(), csv.encode()

    def test_known_fixed_effect(self):
        rows = design.schedule("exporter")
        doc = replay.panel(rows, self.files)
        self.assertEqual((doc["references"], doc["comparisons"], doc["intervals"]), (12, 36, 192))
        self.assertEqual(doc["reference_pairs"]["ratios"], 36)
        self.assertEqual(doc["repeat_pairs"]["ratios"], 72)
        self.assertEqual(doc["repeat_pairs"]["mean_pp"], 0)
        self.assertEqual(doc["reference_pairs"]["mean_pp"], 0)
        self.assertEqual(doc["assigned_absolute_effect"]["mean_pp"], 2)
        self.assertEqual(doc["review"], [])
        with self.assertRaisesRegex(ValueError, "repeated"):
            replay.panel([*rows, rows[0]], self.files)

    def test_outlier_stays_in_summary(self):
        rows = design.schedule("exporter")
        def one_extreme(row):
            serial, csv = self.files(row)
            if row == rows[0]:
                csv = csv.replace(b",2000000\n", b",12000000\n", 1)
            return serial, csv

        doc = replay.panel(rows, one_extreme)
        self.assertEqual(doc["guests"], len(rows))
        self.assertEqual(len(doc["review"]), 1)
        self.assertEqual(doc["review"][0]["factor"], 6)

    def test_asymmetric_denominators(self):
        data = replay.dispersion({"cycle": [100, 200]})
        self.assertEqual(data["mean_pp"], 75)
        self.assertEqual(data["ratios"], 2)

    def test_every_plan_guest_counted_once(self):
        tally = Counter()
        for v, group in replay.STUDIES.items():
            for p in PANELS:
                rows = group.schedule(v, p) if group == replay.first else group.schedule(p)
                tally.update(guests=len(rows), jobs=len(PANELS[p])*len(rows),
                             pairs=sum(r["build"] != "reference" for r in rows))
        self.assertEqual(tally, dict(guests=1096, jobs=25256, pairs=842))
