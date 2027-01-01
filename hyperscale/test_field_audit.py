"""Check the second numerical implementation with generated, known answers."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None

from hyperscale.unseen import design, model, records, scoring

if np is not None:
    from hyperscale.unseen import audit


@unittest.skipIf(np is None, "the independent numerical audit uses NumPy")
class AuditTests(unittest.TestCase):
    def test_serial_alignment(self):
        serial = b"RESULT noop 0 1 2 3 4 5 6\nRESULT foo 0 1 2 3 4 5 6\n"
        csv = b"1,100,327\n2,456,327\n"
        self.assertEqual(audit.raw_counts(serial, csv, ["foo"]).tolist(), [456])
        with self.assertRaises(ValueError):
            audit.raw_counts(serial, csv, ["other"])
        with self.assertRaises(ValueError):
            audit.raw_counts(serial, csv.replace(b"2,", b"5,"), ["foo"])

    def test_rectangular_and_centered_solve_agree(self):
        rng = np.random.default_rng(802)
        x = rng.integers(1, 20, (35, 8))
        y = rng.integers(1000, 1000000, 35)
        effects = np.arange(-7, 7)
        raw = {k: y + audit.design_matrix(x, r) @ effects + rng.integers(1, 20, (4, 35))
               for k, r in audit.TRAIN.items()}
        features = {job: dict(zip(audit.COLS, row.tolist())) for job, row in zip(audit.STANDARD, x)}
        samples = {k: [dict(zip(audit.STANDARD, v.tolist())) for v in values]
                   for k, values in raw.items()}
        for joint in (False, True):
            solved, condition = audit.regression(raw, x, joint)
            reference = model.fit_rates(samples, features, joint)
            self.assertLess(condition, 100)
            for (key, c), v in zip(audit.DESIGN, solved):
                self.assertEqual(round(v*1e6), reference[key+"/"+audit.COLS[c]])
        with self.assertRaisesRegex(ValueError, "absent training"):
            audit.regression(raw, x*0)

    def test_recompute_all_endpoints_and_detect_modified_score(self):
        """The data here are fixtures, never part of the observed study."""
        rng = np.random.default_rng(250)
        trials, forecast, independent, raw = [], {}, {}, {}
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)
            for p, jobs in records.PANELS.items():
                forecast[p] = {}
                for name in design.RECIPES:
                    values = {m: (i-4)*.1 for i, m in enumerate(model.METHODS)}
                    forecast[p][name] = {"suite_pct": values, "job_pct": {
                        m: dict.fromkeys(jobs, v) for m, v in values.items()}}
                    for m, v in values.items():
                        independent[p, name, m] = v, np.full(len(jobs), v)
                for release in design.RELEASES:
                    for row in design.schedule(release, p):
                        path = records.path_for(dest, row)
                        path.parent.mkdir(exist_ok=True, parents=True)
                        path.touch()
                        counts = rng.integers(9900, 10100, len(jobs))
                        raw[path] = counts
                        trials.append({**row, "trial": str(len(trials)),
                                       "counts": dict(zip(jobs, counts.tolist()))})
            pairs = scoring.pairs(trials, forecast)
            report = scoring.rounded(scoring.analyze(pairs, quality_passed=True))
            (dest / "pairs.json").write_text(json.dumps(scoring.rounded(pairs)))
            (dest / "results.json").write_text(json.dumps(report))

            def fake_input(directory, row):
                return raw[records.path_for(dest, row)]

            with patch.object(audit, "recorded", fake_input):
                total = audit.check_scores(dest, independent, model.METHODS)
                self.assertEqual(total["intervals"], 11172)
                self.assertEqual(total["pairs"], 348)
                report["by_panel"]["standard"]["methods"]["field"]["mae_pp"] += .000001
                (dest / "results.json").write_text(json.dumps(report))
                with self.assertRaisesRegex(ValueError, "pooled score"):
                    audit.check_scores(dest, independent, model.METHODS)


if __name__ == "__main__":
    unittest.main()
