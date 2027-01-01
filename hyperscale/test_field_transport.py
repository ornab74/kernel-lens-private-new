"""The later release challenge must remain separate from the first study."""

from collections import Counter
import unittest

from hyperscale.transport import design
from hyperscale.unseen import design as original
from hyperscale.unseen.model import TRAIN
from hyperscale.unseen.records import PANELS


class TransportDesignTests(unittest.TestCase):
    def test_unseen_recipes_and_version(self):
        known = {frozenset(v) for v in [*TRAIN.values(), *original.RECIPES.values()]}
        new = {frozenset(v) for v in design.NEW.values()}
        self.assertTrue(new.isdisjoint(known))
        self.assertEqual(len(new), 24)
        self.assertEqual(len(design.ALL), 31)
        self.assertTrue(set(design.EXTRA) <= set(design.NEW))
        self.assertNotIn(design.RELEASE, original.RELEASES)
        self.assertIn(b"CONFIG_GET_FREE_REGION=y", design.config(design.RELEASE))
        for recipe in design.CANDIDATES.values():
            self.assertEqual(len({original.FILES[k] for k in recipe}), len(recipe))

    def test_fixed_sizes_and_no_control_sharing_between_cohorts(self):
        n = 0
        for p in PANELS:
            rows = design.schedule(p)
            counts = Counter(r["build"] for r in rows)
            self.assertEqual(counts.pop("reference"), 30 if p == "standard" else 6)
            self.assertEqual(set(counts.values()), {3})
            self.assertEqual(set(counts), set(design.CANDIDATES if p == "standard" else design.EXTRA))
            n += len(rows)
            for i in range(0, len(rows), 4):
                group = rows[i:i+4]
                self.assertEqual(len({r["block"] for r in group}), 1)
                self.assertEqual({r["slot"] for r in group}, set(range(1, 5)))
                names = {r["build"] for r in group} - {"reference"}
                self.assertEqual(len(names), 3)
                self.assertEqual(len({k in design.NEW for k in names}), 1)
        self.assertEqual(n, 192)


if __name__ == "__main__":
    unittest.main()
