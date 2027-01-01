"""Test the supplementary timing and repeatability checks."""

from collections import Counter
import unittest

from hyperscale.crossseries import design
from hyperscale.measurement import markers, replay
from hyperscale.measurement.line_endings import reconcile
from hyperscale.unseen.records import PANELS


class SerialReconciliationTests(unittest.TestCase):
    def test_only_one_carriage_return_can_differ(self):
        expected = {"job": "123"}
        raw = {"checks": {"job": "123\r"}, "count": 8}
        parsed = {"checks": expected, "count": 8}
        self.assertEqual(reconcile(raw, parsed, expected), 1)
        for changed in ("124\r", "123\r\r", "123", " 123\r"):
            with self.assertRaises(ValueError):
                reconcile({**raw, "checks": {"job": changed}}, parsed, expected)
        with self.assertRaises(ValueError):
            reconcile(raw, {**parsed, "count": 9}, expected)


class MeasurementTests(unittest.TestCase):
    def test_parallel_counter_alignment_and_single_faults(self):
        events = markers.decode(b"1,1,11,12\n2,1,21,62\n3,1,31,73\n4,1,44,99\nend,4\n")
        counts = [(1, 10, 50), (2, 13, 26)]
        markers.compare(events, counts, 2)
        self.assertEqual(markers.challenge(events, counts), 16)
        with self.assertRaisesRegex(ValueError, "nonincreasing"):
            markers.compare([*events[:3], (4, 1, 32, 73)], counts, 2)
        with self.assertRaisesRegex(ValueError, "identity"):
            markers.compare([*events[:3], (3, 1, 44, 99)], counts, 2)
        with self.assertRaisesRegex(ValueError, "terminal"):
            markers.decode(b"1,1,11,12\n2,1,21,62\n")
        with self.assertRaisesRegex(ValueError, "terminal"):
            markers.decode(b"1,1,11,12\nend,3\n")

    def test_parallel_counter_schedule(self):
        rows = markers.schedule()
        self.assertEqual(len(rows), 16)
        self.assertEqual(Counter(r["panel"] for r in rows), Counter(dict.fromkeys(PANELS, 4)))
        self.assertEqual(sum(len(PANELS[r["panel"]])+1 for r in rows), 212)
        self.assertEqual(set(r["build"] for r in rows), {"reference"})

    def test_reject_old_misaligned_intervals(self):
        examples = replay.rejected()
        self.assertEqual(len(examples), 2)
        for item in examples.values():
            self.assertFalse(item["initial"]["size_ok"])
            self.assertLess(item["initial"]["slack_ns"], 0)

    def test_replay_invalid_new_control(self):
        records = replay.current_rejections()
        key = "53b94d2d4954461dea93c2f70bff42355432485b062628e8d002e77e8f0d9076"
        row = records[key]
        self.assertEqual(row["assignment"]["release"], "6.12.122")
        self.assertEqual(row["initial"]["user"], 918851297)
        self.assertFalse(row["initial"]["size_ok"])
        self.assertLess(row["initial"]["slack_ns"], 0)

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
