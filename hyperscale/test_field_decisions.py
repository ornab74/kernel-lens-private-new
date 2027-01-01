"""Check the exact shortlist calculation against exhaustive subset enumeration."""

from collections import Counter
from fractions import Fraction
from itertools import combinations, product
import unittest
import xml.etree.ElementTree as ET

from hyperscale.decisions import figures
from hyperscale.decisions.study import budgets, probabilities


class DecisionTests(unittest.TestCase):
    def test_plot_includes_zero_and_labels_each_build(self):
        for values in ([0.], [-5., -1.5], [2.1], [-.1, .3]):
            lo, hi, ticks = figures.scale(values)
            self.assertIn(0, ticks)
            self.assertTrue(all(lo < v < hi for v in values))
        data = {p: {v: {"a&b": -.3, "c": .1} for v in figures.RELEASES_IN_ORDER}
                for p in figures.PANELS}
        svg = figures.effects(data)
        self.assertEqual(figures.effects(data), svg)
        root = ET.fromstring(svg)
        self.assertEqual(len(root.findall(".//{*}circle")), 32)
        self.assertIn(b"a&amp;b", svg)

    def test_all_cutoff_partitions(self):
        previous = dict(enumerate([2, 3, 0, 0, -2]))
        for ranks in product(range(3), repeat=5):
            scores = dict(enumerate(ranks))
            for budget in range(1, 6):
                # Optimal subsets minimize the total predicted change.
                choices = list(combinations(range(5), budget))
                cost = [sum(ranks[i] for i in chosen) for chosen in choices]
                selected = [min(v, key=lambda k: (previous[k], k)) for v, w in zip(choices, cost)
                            if w == min(cost)]
                answer = Counter(selected)
                result = probabilities(scores, previous, budget)
                for k in range(5):
                    self.assertEqual(result.get(k, 0), Fraction(answer[k], len(selected)))

    def test_hidden_cycle_is_never_used_for_choice(self):
        rows = [{"cycle": cycle, "build": str(i), "measured_pct": (-5 if cycle == i else i),
                 "predictions_pct": {"rank": i, "flat": 0}}
                for cycle in range(1, 4) for i in range(24)]
        result = budgets(rows)
        self.assertEqual(result["1"]["rank"]["held_out_pct"], [0, 0, 0])
        self.assertEqual(result["1"]["random"], result["1"]["flat"])
        self.assertTrue(all(v >= 0 for v in result["24"]["rank"]["held_out_pct"]))
        self.assertEqual(result["24"]["rank"], result["24"]["random"])
        rows[0]["predictions_pct"]["rank"] = 10
        with self.assertRaisesRegex(ValueError, "hidden cycle"):
            budgets(rows)

    def test_forward_shortlists_use_all_38_as_ceiling(self):
        rows = [{"cycle": cy, "build": str(i), "measured_pct": -i,
                 "predictions_pct": {"order": -i, "flat": 0}} for cy in range(4) for i in range(38)]
        stats = budgets(rows)
        self.assertEqual(set(stats), {"1", "3", "6", "24", "38"})
        self.assertEqual(stats["38"]["random"]["held_out_pct"], stats["1"]["order"]["held_out_pct"])
        self.assertEqual(stats["38"]["flat"]["mean_change_pct"], -37)


if __name__ == "__main__":
    unittest.main()
