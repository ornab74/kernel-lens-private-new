"""Check gain weights, sibling dependence and presentation without any measured labels."""

import csv
from io import StringIO
import unittest
import xml.etree.ElementTree as ET

from hyperscale.decisions import synthesis as s, synthesis_plot


def units(panel, blocks, size):
    return [{"panel": panel, "block": b, "cycle": 1, "reference": f"{panel}/{b}",
             "candidate": f"{panel}/{b}/{i}"} for b in range(blocks) for i in range(size)]


class SynthesisTests(unittest.TestCase):
    def test_different_suite_sizes_and_opposing_siblings(self):
        rows = units("a", 3, 4)+units("b", 2, 2)
        values = [{"m": 2., "one": x, "two": 4.-x} for x in [1., 3.]*6+[3., 3.]*2]
        point, contrasts, blocks, n = s.measure("check", rows, values, ("m", "one", "two"), 3200)
        self.assertEqual((blocks, n), (5, 2))
        self.assertEqual(point, {"m": 2., "one": 2.5, "two": 1.5})
        for b, gain in (("one", .5), ("two", -.5)):
            self.assertEqual(contrasts[b]["gain_pp"], gain)
            self.assertEqual(contrasts[b]["interval_99_375_pp"], [gain, gain])
            self.assertFalse(contrasts[b]["single_block_sensitive"])

    def test_renormalized_omission_detects_dominant_block(self):
        rows = units("a", 3, 2)
        values = [{"m": 2., "b": b} for b in (0., 0., 1., 1., 9., 9.)]
        result = s.measure("test", rows, values, ("m", "b"), 3200)[1]["b"]
        self.assertTrue(result["single_block_sensitive"])
        lo, hi = result["omit_one_block_pp"]
        self.assertAlmostEqual(lo, -1.5)
        self.assertAlmostEqual(hi, 3.)
        self.assertEqual(result, s.measure("test", rows, values, ("m", "b"), 3200)[1]["b"])

    def test_shared_controls_and_candidate_ids(self):
        for field in ("reference", "candidate"):
            rows = units("a", 3, 2)
            rows[0][field] = rows[-1][field]
            with self.assertRaises(ValueError):
                s.layout(rows)
        with self.assertRaises(ValueError):
            s.layout(units("a", 3, 2)[:-1])

    def test_population_excludes_anchors(self):
        rows = [{"panel": p, "anchor": a} for p in ("standard", "applications") for a in (True, False)]
        selected, _ = s.population("transport", rows, {"cohorts": {"new": {"methods": {}}}})
        self.assertEqual(selected, [{"panel": "standard", "anchor": False}])

    def test_workflow_opposing_signs(self):
        truth = {j: 100+(-1)**j for j in range(8)}
        row = {"build": "x", "candidate_counts": truth, "base": dict.fromkeys(truth, 100),
               "job_mae_pp": {"m": 1.}}
        forecasts = {"x": {"job_pct": {"m": dict.fromkeys(truth, 0.)}}}
        self.assertAlmostEqual(s.losses(row, forecasts)["m"], 1.)
        row["job_mae_pp"]["m"] = 0
        with self.assertRaises(ValueError):
            s.losses(row, forecasts)

    def test_files_have_eight_contrasts_even_for_all_ties(self):
        diff = {"gain_pp": 0., "relative_gain_pct": None, "interval_99_375_pp": [0., 0.],
                "interval_95_pp": [0., 0.], "omit_one_block_pp": [0., 0.],
                "single_block_sensitive": True}
        values = {k: {"contrasts": dict.fromkeys(other, diff), "pairs": n, "blocks": b,
                      "mae_pp": dict.fromkeys((m, *other, "zero", "historical"), 0.), "misses": []}
                  for k, m, other, _, n, b, _ in s.DESIGN}
        files = synthesis_plot.render(values, s.DESIGN)
        tree = ET.fromstring(files["contrasts.svg"])
        self.assertEqual(len(tree.findall(".//{*}circle")), 8)
        self.assertEqual(len(list(csv.DictReader(StringIO(files["contrasts.csv"].decode())))), 8)
