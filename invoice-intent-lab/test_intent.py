"""Tests for the fixed invoice histories and their policy transfer."""

import shutil
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from catalog import records
from drafts import assignments, possible_questions, prepare, queue, summary, verify
from experiment import acceptances, committed_outputs, grade
from explain import fit_interval, movement
from learn import DISPOSITIONS, clarify, posterior, screen, training
from previous_rules import language, move
from runtime import Book, apply_rule, demo_fields
from shared import DATA, ROOT, csvread, load
from update import delta, index

F = ROOT / "frozen"


class Learn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = csvread(DATA / "episodes.csv")
        cls.model, cls.counts, cls.trace, cls.controls = training()
        cls.info = cls.model["by_context"]

    def test_dispositions(self):
        self.assertEqual(
            DISPOSITIONS,
            dict(
                approved_variation=(True, True),
                confirmed_repair=(False, True),
                confirmed_regression=(True, False),
            ),
        )

    def test_counts(self):
        self.assertEqual(
            self.counts, dict(records=152, copies=64, retained=64, later=8, unattributed=16)
        )
        self.assertEqual(len(self.trace), 64)

    def test_late_reports(self):
        good, _ = screen(self.ledger, 60)
        self.assertTrue(all(int(r["known_on"]) <= 60 for r in good))
        self.assertFalse(any(int(r["opened"]) == 54 for r in good))
        self.assertEqual(len(screen(self.ledger, 90)[0]), 72)

    def test_no_echo_votes(self):
        before = screen(self.ledger, 60)[0]
        after = screen(self.ledger + self.ledger * 10, 60)[0]
        self.assertEqual(before, after)

    def test_conflicting_lineage(self):
        r = next(x for x in self.ledger if x["decision"] == "approved_variation")
        with self.assertRaises(ValueError):
            screen([r, dict(r, decision="confirmed_repair")], 60)

    def test_rules_from_fields(self):
        self.assertEqual(
            [row["rules_left"] for row in self.trace if row["context"] == "C9"][:4],
            [10, 5, 4, 2],
        )
        self.assertEqual(
            [row["rules_left"] for row in self.trace if row["context"] == "C7"][:4],
            [10, 5, 2, 1],
        )
        self.assertEqual(self.info["C4"]["compatible"], [1, 2, 3])
        self.assertEqual(self.info["C9"]["compatible"], [1, 2])

    def test_history_loss(self):
        self.assertEqual(sum(s["kind"] == "unique" for s in self.info.values()), 6)
        for other in self.controls.values():
            self.assertFalse(any(s["kind"] == "unique" for s in other["by_context"].values()))

    def test_exact_scope_selection(self):
        records = [
            r
            for r in self.model["partitions"]
            if r["revision"] == "v1" and r["probability"] > 0
        ]
        self.assertEqual([r["exact"] for r in records], ["8000/8003", "3/8003"])
        for spec in self.info.values():
            self.assertAlmostEqual(sum(spec["probabilities"]), 1)
        self.assertEqual(self.info["C8"]["top"], [3])
        self.assertGreater(self.info["C8"]["weight"], 0.999)

    def test_unseen_cannot_pass(self):
        spec = self.info["C8"]
        self.assertFalse(spec["episodes"])
        self.assertEqual(apply_rule(spec, set(language())), "REVIEW")
        self.assertEqual(apply_rule(spec, set()), "REVIEW")

    def test_policy_revisions_are_separate(self):
        ctx = load(DATA / "contexts.json")
        local = {k: set(v["compatible"]) for k, v in self.info.items()}
        a, _ = posterior(ctx, local)
        local["C7"] = {1}
        b, _ = posterior(ctx, local)
        self.assertEqual(a["C9"], b["C9"])
        self.assertNotEqual(a["C7"], b["C7"])

    def test_ordinary_clarification(self):
        for judgment in (True, False):
            changed = clarify(self.model, "C9", 2, judgment, "test only")["by_context"]
            self.assertEqual(changed["C9"]["compatible"], [1 + int(judgment)])
            self.assertTrue(all(v == changed[k] for k, v in self.info.items() if k != "C9"))

    def test_bad_assumptions(self):
        for key, d, a, n in [
            ("C8", 2, False, "test"),
            ("C9", True, True, "test"),
            ("C9", 2, 1, "test"),
            ("C9", 2, True, ""),
        ]:
            with self.assertRaises(ValueError):
                clarify(self.model, key, d, a, n)

    def test_quarantine(self):
        summaries = clarify(self.model, "C7", 2, False, "conflicting evidence")["by_context"]
        self.assertEqual(summaries["C7"]["kind"], "conflict")
        self.assertEqual(apply_rule(summaries["C7"], set(language())), "REVIEW")
        self.assertEqual(summaries["C1"]["kind"], "unique")

    def test_interval_without_menu(self):
        self.assertEqual(fit_interval([(8, "a", True), (9, "b", False)])["upper"], 8)
        self.assertEqual(fit_interval([(5, "a", True), (4, "b", False)])["status"], "conflict")
        self.assertEqual(fit_interval([(1, "a", True)])["upper"], "")
        self.assertEqual(fit_interval([])["status"], "no evidence")

    def test_alignment(self):
        with np.load(DATA / "anchors.npz") as f:
            x = f["anchor"][23, 0]
        self.assertEqual(movement(x, move(x, 4)), 4)
        self.assertEqual(movement(x, np.roll(x, 9, axis=1)), 9)
        self.assertIsNone(movement(x, np.roll(x, -1, axis=1)))
        cut = x.copy()
        cut[:, 112:] = 0
        self.assertIsNone(movement(x, cut))


class Queue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = load(F / "model.json")
        cls.meta = load(F / "summary.json")
        cls.events = queue(22645)
        cls.report, cls.n = summary(cls.events, cls.model)
        cls.items = list(assignments(22645, cls.model))

    def test_distinct_examples(self):
        self.assertEqual(len(self.events), 8285)
        self.assertEqual(len(queue(22500)), 8248)
        self.assertEqual(self.meta["means"]["cases"], 530251 / 64)
        self.assertNotIn(22645, load(DATA / "queues.json")["benchmarks"])

    def test_all_pending(self):
        self.assertEqual(len(set(i["case_id"] for i in self.items)), 8285)
        self.assertTrue(all(r["case_result"] == "PENDING" for r in self.items))

    def test_no_false_bindings(self):
        for row in self.items:
            if row["stage"].endswith("_bound"):
                self.assertNotEqual(row["profile"], "")
            if row["stage"].endswith("_missing"):
                self.assertEqual(row["profile"], "")
                self.assertTrue(row["draft_id"].endswith("-pending"))
            if row["stage"] in ("no_history", "local_only"):
                self.assertFalse(row["draft_id"])

    def test_library(self):
        mapping = load(F / "example_library.json")
        self.assertEqual(len(mapping), 871 + 72)
        self.assertEqual(sum(v["case_count"] for v in mapping.values()), 6845)
        for row in self.items:
            if row["draft_id"]:
                value = mapping[row["draft_id"]]
                self.assertEqual(value["scope"], row["scope"])
                self.assertEqual(value["profile"], row["profile"])
                self.assertEqual(value["tests"], row["required"])

    def test_all_counts(self):
        tally = Counter(row["stage"] for row in self.items)
        self.assertEqual(
            dict(tally),
            dict(
                unique_bound=1796,
                partial_bound=584,
                unique_missing=3376,
                partial_missing=1089,
                local_only=500,
                no_history=940,
            ),
        )
        for k, v in tally.items():
            self.assertEqual(v, self.report[k])

    def test_64_different_queues(self):
        rows = csvread(F / "all_queues.csv")
        self.assertEqual(len(set(r["seed"] for r in rows)), 64)
        self.assertEqual({(r["ask"], r["offset"]) for r in rows}, {("C9", "2")})
        self.assertTrue(all(int(r["local_only"]) == 500 for r in rows))
        self.assertEqual(sum(int(r["gain_bound"]) for r in rows) / 64, 304.625)

    def test_active_choice(self):
        options = possible_questions(self.model, self.n)
        self.assertEqual(
            [(q["scope"], q["right_px"], q["guaranteed_bound"]) for q in options],
            [("C9", 2, 269), ("C4", 2, 0), ("C4", 3, 0)],
        )
        self.assertGreater(options[1]["expected_bound"], options[0]["expected_bound"])

    def test_two_alternatives(self):
        for answer in (True, False):
            other = clarify(self.model, "C9", 2, answer, "simulation")
            d, _ = summary(self.events, other)
            self.assertEqual(d["unique_bound"], 2065)
            self.assertEqual(d["unique_any_profile"], 5172 + 864)
            self.assertEqual(d["templates_with_unknown_profile"], 4465)
            self.assertEqual(d["local_only"], 500)

    def test_planning_without_later_results(self):
        with TemporaryDirectory() as d:
            data = Path(d) / "data"
            data.mkdir()
            for path in DATA.iterdir():
                if path.name.startswith("later"):
                    continue
                shutil.copyfile(path, data / path.name)
            dest = Path(d) / "book"
            prepare(dest, data)
            self.assertEqual(load(dest / "freeze.json"), load(F / "freeze.json"))
            verify(dest)
            (dest / "model.json").write_text("changed")
            with self.assertRaises(ValueError):
                verify(dest)


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = Book.read()
        cls.refs, cls.bank = committed_outputs(F, DATA)
        cls.scores = load(ROOT / "results/summary.json")
        cls.records = csvread(ROOT / "results/graded.csv")

    def case(self, num, kind):
        row = self.book.rows[num]
        return demo_fields(self.bank, row, kind), self.book.scope_for_fixture(row)

    def test_distinct_history_inputs(self):
        old = {r["input"] for r in csvread(DATA / "episodes.csv")}
        self.assertTrue(old.isdisjoint(self.book.config["inputs"]))

    def test_same_measurements(self):
        for num, value in [(9139, "FAIL"), (7048, "PASS"), (1420, "REVIEW"), (8110, "REVIEW")]:
            fields, scope = self.case(num, "right_2")
            self.assertEqual(self.book.check(num, fields, scope), value)
            self.assertTrue(
                all(
                    np.array_equal(x, y)
                    for x, y in zip(fields.values(), self.bank["right_2"][3])
                )
            )

    def test_missing_or_different_scope(self):
        fields, scope = self.case(7048, "right_2")
        for other in (
            None,
            self.case(9139, "right_2")[1],
            dict(scope, cairo="other"),
            dict(scope, profile={}),
        ):
            self.assertEqual(self.book.check(7048, fields, other), "REVIEW")
        self.assertEqual(self.book.check(123456, fields, scope), "REVIEW")

    def test_incomplete(self):
        fields, scope = self.case(7048, "right_2")
        for other in (
            None,
            {},
            dict(fields, D=None),
            dict(fields, D=fields["D"][1:]),
            dict(fields, A=np.zeros((40, 200))),
        ):
            self.assertEqual(self.book.check(7048, other, scope), "REVIEW")
        fields.pop("C")
        self.assertEqual(self.book.check(7048, fields, scope), "REVIEW")

    def test_unknown_or_local(self):
        for stage in ("unique_missing", "partial_missing", "local_only", "no_history"):
            num = next(n for n, r in self.book.rows.items() if r["stage"] == stage)
            fields, scope = self.case(num, "restored")
            self.assertEqual(self.book.check(num, fields, scope), "REVIEW")

    def test_partial_can_evaluate_shared_obligations(self):
        for variant, want in [
            ("restored", "PASS"),
            ("right_1", "PASS"),
            ("right_2", "REVIEW"),
            ("right_3", "FAIL"),
            ("wrong_digits", "FAIL"),
        ]:
            self.assertEqual(self.book.check(1420, *self.case(1420, variant)), want)

    def test_one_bad_amount(self):
        fields, scope = self.case(7048, "restored")
        fields["D"] = self.bank["wrong_digits"][3, 3]
        self.assertEqual(self.book.check(7048, fields, scope), "FAIL")

    def test_two_scoring_implementations(self):
        atlas = acceptances(self.refs, self.bank)
        limits = load(ROOT / "fixture/audit_truth.json")["limits"]
        for row in self.records:
            self.assertEqual(grade(atlas, row, limits[row["scope"]]), row["desired"])
            if row["initial"] != "REVIEW":
                self.assertEqual(row["initial"], row["desired"])

    def test_rates(self):
        self.assertEqual(len(self.records), 9 * 7 * 24 * 4)
        self.assertEqual(self.scores["algorithms"]["initial"]["decided"], 5088)
        self.assertEqual(self.scores["algorithms"]["with_clarification"]["decided"], 5184)
        self.assertEqual(self.scores["algorithms"]["exact"]["false_fail"], 1056)

    def test_invisible_exception(self):
        errors = [r for r in self.records if r["top95"] == "PASS" and r["desired"] == "FAIL"]
        self.assertEqual(len(errors), 192)
        self.assertEqual({r["scope"] for r in errors}, {"C8"})
        self.assertEqual({r["variant"] for r in errors}, {"right_2", "right_3"})
        self.assertEqual(self.scores["no_exception"]["false_pass"], 0)

    def test_unmarked_revision_is_a_failure_mode(self):
        self.assertEqual(self.scores["if_requirement_changed_silently"]["false_pass"], 192)
        self.assertEqual(self.scores["algorithms"]["stale_revision"]["false_pass"], 192)


class Incremental(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = load(F / "model.json")
        cls.rows = list(assignments(22645, cls.model))
        cls.table = index(cls.rows)

    def test_both_answers_match_rebuilding_every_row(self):
        for accepted in (True, False):
            model, edits = delta(self.model, self.table, "C9", 2, accepted)
            self.assertEqual(len(edits), 864)
            self.assertEqual({r["scope"] for r in edits}, {"C9"})
            self.assertTrue(all(r["case_result"] == "PENDING" for r in edits))
            by_id = {r["case_id"]: r for r in self.rows}
            by_id.update({r["case_id"]: r for r in edits})
            self.assertEqual(list(by_id.values()), list(assignments(22645, model)))

    def test_other_answer_can_be_uninformative(self):
        _, changes = delta(self.model, self.table, "C4", 2, True)
        self.assertTrue(all(r["stage"].startswith("partial") for r in changes))
        _, changes = delta(self.model, self.table, "C4", 2, False)
        self.assertEqual(sum(r["stage"] == "unique_bound" for r in changes), 315)

    def test_repeated_known_answer_has_no_impact(self):
        _, changes = delta(self.model, self.table, "C9", 1, True)
        self.assertFalse(changes)

    def test_internal_conflict_stops_changes(self):
        with self.assertRaises(ValueError):
            delta(self.model, self.table, "C9", 1, False)

    def test_inputs_are_preserved(self):
        snapshot = load(F / "model.json")
        delta(self.model, self.table, "C9", 2, False)
        self.assertEqual(self.model, snapshot)
        self.assertEqual(self.rows, list(assignments(22645, self.model)))

    def test_readable_case_export(self):
        rows = list(records())
        self.assertEqual(len(rows), 8285)
        self.assertEqual(sum(bool(r["template"]) for r in rows), 6845)
        self.assertEqual(sum(r["C9_if_no_max_px"] == 1 for r in rows), 864)
        for row in rows:
            self.assertEqual(row["case_result"], "PENDING")
            if not row["template"]:
                self.assertFalse(row["possible_max_right_px"])
                self.assertFalse(row["C9_if_yes_max_px"])
                self.assertFalse(row["C9_if_no_max_px"])


if __name__ == "__main__":
    unittest.main()
