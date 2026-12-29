"""Independent checks of the simulated authority and evidence constraints."""

from collections import Counter
from dataclasses import replace
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from check import LIMITS, REPLY, Packet, Ruling, Record, assess, interval
from scenarios import stamp, witness, examples, reviewed, contract, change_rule
from ledger import FOCAL, SOURCE, ALL, SAME, ROOT, cell, load, verify_archived, describe, uses
from extract import read_csv, store


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = load()
        cls.known = [r for r in cls.rows if r.needs]
        cls.baseline = reviewed()
        cls.inputs = examples()


class Source(Base):
    def test_only_an_answer(self):
        r = assess(self.inputs["reply_only"])
        self.assertEqual(r.local, LIMITS)
        self.assertFalse(r.covered)

    def test_copy_tree_no_vote(self):
        r = assess(self.inputs["hundred_copies"])
        self.assertEqual(r.skipped, 100)
        self.assertEqual(r.local, LIMITS)
        self.assertFalse(r.covered)

    def test_acceptance_is_lower_bound(self):
        r = assess(self.inputs["positive_only"])
        self.assertEqual(r.local, {1, 2, 3, 4})
        self.assertFalse(r.covered)

    def test_either_boundary_can_disprove(self):
        for value, expected in [(0, {0}), (2, {2, 3, 4}), (4, {2, 3, 4})]:
            r = assess(change_rule(self.baseline, SOURCE, value))
            self.assertEqual(r.status, "LOCAL_CONTRADICTION")
            self.assertEqual(r.local, expected)

    def test_contradictory_approvals(self):
        facts = (Ruling(stamp("one"), SOURCE, 1, False), Ruling(stamp("two"), SOURCE, 2, True))
        r = assess(Packet(ALL, contract(), facts))
        self.assertEqual(r.status, "LOCAL_CONFLICT")
        self.assertFalse(r.covered)

    def test_arbitrary_monotone_constraints(self):
        # 3 states per movement value, brute force all 243 partial observations.
        for votes in product((None, True, False), repeat=5):
            facts = [
                Ruling(stamp(str(d)), SOURCE, d, y)
                for d, y in enumerate(votes)
                if y is not None
            ]
            thresholds = {
                j
                for j in range(5)
                if all(y is None or y == (d <= j) for d, y in enumerate(votes))
            }
            self.assertEqual(interval(facts), thresholds)

    def test_multiple_independent_copies(self):
        a = assess(self.baseline)
        dup = replace(self.baseline, rulings=self.baseline.rulings * 3)
        b = assess(dup)
        self.assertEqual(a.dependencies, b.dependencies)
        self.assertEqual(b.skipped, 2 * len(self.baseline.rulings))

    def test_same_identifier_changed(self):
        facts = self.baseline.rulings
        r = assess(replace(self.baseline, rulings=facts + (replace(facts[0], allowed=False),)))
        self.assertEqual(r.status, "RECORD_CONFLICT")

    def test_reversed_order(self):
        for packet in self.inputs.values():
            self.assertEqual(
                assess(packet), assess(replace(packet, rulings=tuple(reversed(packet.rulings))))
            )

    def test_malformed_observation(self):
        left, other = witness(SOURCE)
        for change in [
            dict(move=True),
            dict(subject="outside"),
            dict(move=5),
            dict(allowed=1),
            dict(subject=[]),
            dict(record=stamp(" ", root="known")),
        ]:
            r = assess(Packet(ALL, contract(), (replace(left, **change), other)))
            self.assertEqual(r.status, "MALFORMED_RULING")

    def test_derived_claim(self):
        p = replace(self.baseline, roots=frozenset({REPLY, "review-" + SOURCE}))
        self.assertEqual(assess(p).status, "LOCAL_UNRESOLVED")

    def test_unaddressable_sources(self):
        left, right = witness(SOURCE)
        for changes in [
            dict(available=41),
            dict(until=40),
            dict(approved=1),
            dict(valid=False),
            dict(version="v2"),
            dict(roots=frozenset()),
        ]:
            r = assess(
                Packet(
                    ALL,
                    contract(),
                    (replace(left, record=replace(left.record, **changes)), right),
                )
            )
            self.assertEqual(r.status, "LOCAL_UNRESOLVED")
            self.assertEqual(r.skipped, 1)


class Scope(Base):
    def test_declared_local(self):
        for key, reason in [
            ("first_only", "FIRST_ONLY"),
            ("ambiguous_scope", "UNSPECIFIED_SCOPE"),
        ]:
            r = assess(self.inputs[key])
            self.assertEqual(r.local, {1})
            self.assertEqual(r.status, reason)
            self.assertFalse(r.ids(self.rows))

    def test_wrong_scope_with_same_setup(self):
        r = assess(self.inputs["same_setup_exception"])
        self.assertEqual(r.status, "SCOPE_CHALLENGE")
        self.assertEqual(r.challenged, (FOCAL,))
        self.assertFalse(r.covered)

    def test_wrong_scope_with_other_setup(self):
        r = assess(self.inputs["other_setup_exception"])
        self.assertEqual(r.status, "SCOPE_CHALLENGE")
        self.assertEqual(r.challenged, ("P01-A",))
        self.assertFalse(r.covered)

    def test_grant_required(self):
        for key in ["no_policy", "expired_policy", "policy_disagrees", "copied_policy"]:
            self.assertFalse(assess(self.inputs[key]).covered)

    def test_cannot_copy_original_ruling(self):
        r = assess(self.inputs["copied_target"])
        self.assertFalse(r.covered)
        self.assertEqual(r.status, "NO_INDEPENDENT_TARGET")

    def test_cannot_copy_policy(self):
        peer = witness(FOCAL, root="current-requirement")
        self.assertFalse(assess(Packet(ALL, contract(), witness(SOURCE) + peer)).covered)

    def test_grant_and_ruling_identifier_collision(self):
        p = self.baseline
        duplicate = replace(
            p.mandate, record=Record(p.rulings[0].record.name, frozenset({"new"}))
        )
        self.assertFalse(assess(replace(p, mandate=duplicate)).covered)

    def test_validity_window(self):
        self.assertTrue(assess(replace(self.baseline, day=10)).covered)
        self.assertTrue(assess(replace(self.baseline, day=89)).covered)
        for t in (90, 9, 0, 35.0, True):
            self.assertFalse(assess(replace(self.baseline, day=t)).covered)

    def test_malformed_claim(self):
        for changes in [
            dict(stated=ALL - {FOCAL}),
            dict(stated={"bad"}),
            dict(limit=True),
            dict(limit=-1),
            dict(limit=1.0),
            dict(roots=frozenset()),
            dict(version="screen-billing-card-v2"),
        ]:
            self.assertFalse(assess(replace(self.baseline, **changes)).covered)

    def test_one_record_cannot_be_two_roles(self):
        item = replace(contract(), record=stamp("borrowed", root="review-" + SOURCE))
        self.assertEqual(
            assess(replace(self.baseline, mandate=item)).status, "DEPENDENT_POLICY"
        )

    def test_both_authority_and_scope_only_narrow(self):
        for p in [
            replace(self.baseline, stated=SAME),
            self.inputs["narrow_policy"],
            self.inputs["profile_with_other_exception"],
        ]:
            self.assertEqual(assess(p).covered, SAME)
        self.assertFalse(assess(replace(self.baseline, mandate=contract(ALL - SAME))).covered)

    def test_sparse_evidence_never_expands(self):
        rng = Random(71)
        for _ in range(60):
            a, b, c = [
                frozenset({FOCAL} | {k for k in sorted(ALL) if rng.random() < 0.69})
                for i in range(3)
            ]
            r = assess(replace(reviewed(a, b), mandate=contract(c)))
            self.assertEqual(r.covered, a & b & c)
            expected = {
                x.number
                for x in self.known
                if all(cell(x.profile, t) in (a & b & c) for t in x.amounts)
            }
            self.assertEqual(r.ids(self.known), expected)


class Queue(Base):
    def test_inputs(self):
        data = describe(self.rows)
        self.assertEqual(
            (data["known"], data["missing"], data["local_exclusions"], data["other_scopes"]),
            (330, 610, 65, 7280),
        )
        self.assertEqual(
            (data["cells"], data["amount_requests"], data["known_profiles"]), (75, 550, 21)
        )
        self.assertEqual(
            (data["profile_rows"], data["same_branches"], data["requires_a"], data["only_a"]),
            (15, 1, 10, 5),
        )
        self.assertEqual(verify_archived(), 192)

    def test_corrupt_input(self):
        rows = read_csv(ROOT / "input/queue.csv")
        with TemporaryDirectory() as d:
            for entry in [
                rows[0],
                dict(rows[0], case_id=11_000, profile=25),
                dict(rows[0], case_id=12000, amounts="ABX"),
                dict(rows[0], case_id=12001, context="C2"),
            ]:
                store(Path(d) / "queue.csv", rows[:4] + [entry])
                with self.assertRaises(ValueError):
                    load(Path(d))

    def test_can_only_cover_known(self):
        s = assess(self.baseline)
        ids = s.ids(self.rows)
        self.assertEqual(len(ids), 330)
        self.assertTrue(
            all(
                (c.number in ids)
                == (c.context == "C8" and not c.local and c.profile is not None)
                for c in self.rows
            )
        )

    def test_complete_amounts(self):
        s = assess(self.inputs["single_amount"])
        self.assertEqual(len(s.ids(self.rows)), 5)
        self.assertEqual(Counter(s.explain(c) for c in self.rows)["PARTIAL"], 5)
        self.assertEqual(len(assess(self.inputs["profile_only"]).ids(self.rows)), 15)

    def test_selective_withdrawal(self):
        r = assess(self.inputs["withdraw_one_ruling"])
        dropped = assess(self.baseline).ids(self.rows) - r.ids(self.rows)
        self.assertEqual(len(dropped), 46)
        self.assertEqual(
            dropped, {c.number for c in self.known if c.profile == 0 and "A" in c.amounts}
        )

    def test_new_contradiction_holds_all(self):
        self.assertFalse(assess(self.inputs["contradiction_arrives"]).ids(self.rows))

    def test_all_ids(self):
        rows = read_csv(ROOT / "results/case_impact.csv")
        self.assertEqual(len(rows), 8285)
        self.assertEqual([int(x["case_id"]) for x in rows], [c.number for c in self.rows])
        self.assertEqual({r["case_status"] for r in rows}, {"PENDING"})
        self.assertEqual(sum(int(r["lost_draft"]) for r in rows), 46)
        self.assertFalse(
            any(
                x[mode] == "DRAFT_LIMIT"
                for x in rows
                for mode in ["reply_only", "first_repair_only", "wrong_at_origin"]
            )
        )

    def test_minimum_complete_set(self):
        need = uses(self.rows)
        self.assertEqual(len(need), 75)
        self.assertEqual(
            assess(reviewed(targets=need)).ids(self.rows), assess(self.baseline).ids(self.rows)
        )
        for key, loss in need.items():
            partial = assess(reviewed(targets=set(need) - {key}))
            self.assertEqual(len(partial.ids(self.known)), 330 - loss)

    def test_exhaustive_withdrawals(self):
        rows = read_csv(ROOT / "results/withdrawals.csv")
        self.assertEqual(len(rows), 150)
        for r in rows:
            cases = {int(x) for x in r["affected_case_ids"].split()}
            self.assertEqual(cases, {x.number for x in self.known if r["cell"] in x.needs})
            self.assertEqual(330, len(cases) + int(r["retained"]))


if __name__ == "__main__":
    unittest.main()
