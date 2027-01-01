"""Check the exact shortlist calculation against exhaustive subset enumeration."""

from collections import Counter
from fractions import Fraction
from itertools import combinations, product
import unittest

from hyperscale.decisions.study import budgets, probabilities


class DecisionTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
