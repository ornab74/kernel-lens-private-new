import unittest
from copy import deepcopy
from fractions import Fraction

if __package__:
    from .field_replay import check_interactions, forecast, load_groups, replay, split_sensitivity
else:
    from field_replay import check_interactions, forecast, load_groups, replay, split_sensitivity


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = load_groups()

    def test_matched_counts_and_published_interactions(self):
        self.assertEqual(len(self.groups), 7)
        self.assertTrue(all(len(counts) == 35 for group in self.groups for counts in group.values()))
        check_interactions(self.groups)
        changed = deepcopy(self.groups)
        changed[3]["source"]["copy"] += 1
        with self.assertRaisesRegex(ValueError, "interaction mismatch"):
            check_interactions(changed)

    def test_weight_by_baseline_count(self):
        pred = forecast({"A": 100, "B": 300}, {"A": 90, "B": 330}, {"A": 80, "B": 300},
                        {"A": 2, "B": -2}, {"A": 5, "B": 2})
        self.assertEqual(pred.jobs, {"A": -28, "B": 8})
        self.assertEqual(pred.additive, 0)
        self.assertEqual(pred.output.value, -1)
        self.assertEqual(pred.output.rank(), [("B", Fraction(3, 2)), ("A", Fraction(5, 4))])
        with self.assertRaises(ValueError):
            forecast({"A": 1}, {}, {}, {}, {})

    def test_replay_scores(self):
        report = replay(self.groups)
        self.assertEqual([row["chosen_job"] for row in report["groups"]], ["copy"] * 3)
        self.assertEqual([row["jobs_outside_range"] for row in report["groups"]], [7, 9, 5])
        self.assertEqual({k: round(float(v), 6) for k, v in report["mae_pp"].items()}, {
            "zero": 7.294839, "historical_median": 0.057669,
            "additive": 0.355456, "suite_correction": 0.132909, "largest_job": 0.086193,
            "workload_corrections": 0.118166, "one_measurement": 0.077009,
            "uniform_one_measurement": 0.115112,
        })

    def test_all_four_group_subsets(self):
        sensitivity = split_sensitivity(self.groups)
        self.assertEqual(sensitivity["splits"], 35)
        self.assertEqual(sensitivity["one_measurement_beats_history"], 14)
        scores = sensitivity["mae_pp"]
        self.assertAlmostEqual(float(scores["one_measurement"]), 0.132518, places=6)
        self.assertAlmostEqual(float(scores["historical_median"]), 0.114704, places=6)

    def test_changing_unselected_answers_only_changes_scoring(self):
        original = replay(self.groups)
        altered = deepcopy(self.groups)
        for group in altered[4:]:
            for job in group["change"]:
                if job != "copy":
                    group["change"][job] *= 2
        for before, after in zip(original["groups"], replay(altered)["groups"]):
            self.assertNotEqual(before["actual_pct"], after["actual_pct"])
            self.assertEqual(before["chosen_job"], after["chosen_job"])
            for label, value in before["forecast_pct"].items():
                if label != "largest_job":
                    self.assertEqual(value, after["forecast_pct"][label])

    def test_one_measurement_updates_by_exact_instruction_share(self):
        group = self.groups[4]
        changed = deepcopy(self.groups)
        changed[4]["change"]["copy"] += 17
        base = replay(self.groups)["groups"][0]
        new = replay(changed)["groups"][0]
        self.assertEqual(base["chosen_job"], new["chosen_job"])
        a, b = base["forecast_pct"], new["forecast_pct"]
        self.assertEqual(a["workload_corrections"], b["workload_corrections"])
        self.assertEqual(b["one_measurement"] - a["one_measurement"],
                         Fraction(1700, sum(group["base"].values())))


if __name__ == "__main__":
    unittest.main()
