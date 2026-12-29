"""Verify the two fitted risks, review-order experiment and complete replay."""

from collections import Counter
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch
from ledger import ROOT, load, uses
from extract import read_csv
from triage_order import Fitted, unique
from simulated_history import BASES, BLOCKS, generate, segments, varied, freeze
from replay import reproduce
from repeat import run_one, summarize


class Learning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demand = uses(load())
        cls.history = list(generate("fit", cls.demand))
        cls.fit = Fitted(cls.history)
        cls.valid = list(generate("validate", cls.demand))
        cls.smoothing = cls.fit.tune(cls.valid)
        cls.stats = json.loads((ROOT / "results/model_audit.json").read_text())

    def test_family_blocks_never_overlap(self):
        last = 0
        for block in BLOCKS:
            ids = [x.family for x in generate(block, self.demand)]
            self.assertEqual(ids, list(range(last + 1, last + 1 + len(ids))))
            last = max(ids)

    def test_duplicated_history(self):
        f = Fitted(self.history + self.history[1:500])
        self.assertEqual((f.p, f.v), (self.fit.p, self.fit.v))
        self.assertEqual(
            f.forecast(BASES[0], "amount-A", self.demand, 10),
            self.fit.forecast(BASES[0], "amount-A", self.demand, 10),
        )

    def test_ambiguous_labels_fail(self):
        with self.assertRaises(ValueError):
            unique(self.history + [replace(self.history[0], basis="different")])
        with self.assertRaises(ValueError):
            self.fit.tune(self.history[:2])

    def test_unknown_group_defaults(self):
        r = self.fit.forecast("new", "new", self.demand, self.smoothing)
        self.assertEqual((r.local_risk, r.scope_risk_if_local_ok), (self.fit.p, self.fit.v))
        self.assertFalse(any(r.support))

    def test_scope_denominator(self):
        for basis in BASES:
            sub = [r for r in self.history if r.basis == basis]
            eligible = [r for r in sub if r.origin_limit == 1]
            local, elsewhere = self.fit.predict(basis, 0)
            self.assertAlmostEqual(local, 1 - len(eligible) / len(sub))
            self.assertAlmostEqual(
                elsewhere, sum(bool(r.exceptions) for r in eligible) / len(eligible)
            )

    def test_orders_change_if_cues_change(self):
        patterns = set()
        for cue in segments(self.demand):
            result = self.fit.forecast(BASES[0], cue, self.demand, self.smoothing)
            patterns.add(result.checks)
            self.assertEqual(len(set(result.checks)), 5)
            self.assertTrue(set(result.checks) <= set(self.demand))
            self.assertTrue(all(x >= y for x, y in zip(result.support, result.support[1:])))
            self.assertTrue(all(0 <= p <= 1 for p in result.disagreement))
            self.assertEqual(len(set(varied(cue, self.demand))), 5)
        self.assertGreater(len(patterns), 1)

    def test_sequence_from_first_principles(self):
        # Filter historical families after each simulation of an agreement.
        name = "size-1"
        pred = self.fit.forecast(BASES[1], name, self.demand, self.smoothing)
        remaining = set(self.demand)
        examples = [r for r in self.history if r.origin_limit == 1]
        for j, t in enumerate(pred.checks):
            cohort = [x for x in examples if x.cue == name]
            self.assertEqual(pred.support[j], len(cohort))
            weight = {}
            for key in remaining:
                base = (1 + sum(key in x.exceptions for x in examples)) / (2 + len(examples))
                weight[key] = (sum(key in x.exceptions for x in cohort) + 10 * base) / (
                    len(cohort) + 10
                )
            self.assertAlmostEqual(pred.disagreement[j], max(weight.values()))
            self.assertEqual(t, min(remaining, key=lambda v: (-weight[v], -self.demand[v], v)))
            remaining.remove(t)
            examples = [r for r in examples if t not in r.exceptions]

    def test_history_frozen_without_later_data(self):
        def allowed(block, demand):
            if block not in ("fit", "validate"):
                raise RuntimeError("Attempt to use future decisions")
            return generate(block, demand)

        with (
            TemporaryDirectory() as d,
            patch("simulated_history.generate", side_effect=allowed),
        ):
            freeze(self.demand, Path(d))
            for name in ["model.json", "review_order.csv"]:
                self.assertEqual(
                    (Path(d) / name).read_bytes(), (ROOT / "results" / name).read_bytes()
                )

    def test_counts_against_heldout(self):
        table = read_csv(ROOT / "results/exception_detection.csv")
        for block in self.stats:
            stats = self.stats[block]
            records = [r for r in table if r["block"] == block]
            raw = {x.family: x for x in generate(block, self.demand)}
            self.assertEqual(
                {int(x["family"]) for x in records},
                {n for n, r in raw.items() if not r.wrong and r.exceptions},
            )
            for strategy in ["ranked", "varied", "cue", "volume"]:
                stops = Counter(r[strategy + "_hit"] for r in records)
                for k in (1, 3, 5):
                    self.assertEqual(
                        stats[f"{strategy}_{k}"], sum(stops[str(j)] for j in range(1, k + 1))
                    )
                self.assertAlmostEqual(
                    stats[strategy + "_residual_rate"],
                    stops[""] / stats[strategy + "_passes"],
                    places=6,
                )

    def test_drift_and_control(self):
        a = self.stats["later"]
        b = self.stats["shifted"]
        self.assertEqual((a["families"], a["local_correct"], a["too_broad"]), (2100, 1880, 608))
        self.assertEqual((a["ranked_5"], a["varied_5"], a["volume_5"]), (509, 514, 310))
        self.assertEqual((b["ranked_undetected"], b["ranked_passes"]), (409, 1290))
        self.assertGreater(b["ranked_residual_rate"], a["ranked_residual_rate"])

    def test_isolated_exceptions(self):
        rows = read_csv(ROOT / "results/single_exception.csv")
        self.assertEqual(len(rows), 29)
        for r in rows:
            keys = r["reviewed"].split()
            self.assertEqual(len(set(keys)), 5)
            self.assertEqual(int(r["incorrect_if_only_proved"]), 0)
            self.assertEqual(int(r["missed"]), 70)
            missing = sum(n for k, n in self.demand.items() if k not in keys)
            self.assertEqual(missing, int(r["unsupported_if_fill_everywhere"]))

    def test_fixed_plan_repetitions(self):
        source = read_csv(ROOT / "replication/paired.csv")
        pairs = []
        for r in source:
            row = {k: int(v) for k, v in r.items() if k not in ("block", "ml_minus_varied_pp")}
            row.update(block=r["block"], ml_minus_varied_pp=float(r["ml_minus_varied_pp"]))
            pairs.append(row)
        self.assertEqual(len(pairs), 64)
        self.assertEqual(list(run_one(1, self.demand)), pairs[:2])
        self.assertEqual(
            summarize(pairs), json.loads((ROOT / "replication/summary.json").read_text())
        )

    def test_full_replay(self):
        with TemporaryDirectory() as d:
            reproduce(Path(d) / "fresh")
            with self.assertRaises(FileExistsError):
                reproduce(Path(d) / "fresh")


if __name__ == "__main__":
    unittest.main()
