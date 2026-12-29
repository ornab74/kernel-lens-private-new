"""Validate the inference, one-field design and the limits of the demonstration."""

import shutil
import unittest
from collections import Counter, defaultdict
from copy import deepcopy
from fractions import Fraction
from math import ceil, log, log2
from pathlib import Path
from tempfile import TemporaryDirectory

from advice import Snapshot, prepare
from audit import decision
from belief import (
    INPUT,
    ROOT,
    entropy,
    flags,
    histogram,
    history,
    holdouts,
    loadrows,
    marginal,
    partition_posterior,
    read,
    worlds,
)
from choice import Question, impacts, partitions, preview
from consequences import update


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Snapshot.load()
        cls.d = cls.s.data
        cls.h = cls.s.allowed
        cls.q = Question("C8", "limit")


class History(Base):
    def test_prior_set_sizes(self):
        self.assertEqual([len(v) for v in self.h.values()], [1, 1, 1, 3, 1, 1, 1, 20, 2])
        self.assertEqual(sum(map(len, self.s.ids.values())), 64)
        self.assertEqual(self.s.ids["C8"], [])

    def test_future_is_excluded(self):
        d = deepcopy(self.d)
        d["episodes"].append(dict(available=61, scope="C8", applicable=[1], family="future"))
        self.assertEqual(history(d)[0], self.h)

    def test_duplicates_do_not_vote(self):
        d = deepcopy(self.d)
        d["episodes"] *= 3
        self.assertEqual(history(d), history(self.d))

    def test_contradictions(self):
        d = deepcopy(self.d)
        d["episodes"].append(dict(d["episodes"][0], applicable=[19]))
        with self.assertRaises(ValueError):
            history(d)
        d["episodes"][-1].update(scope="C1", family="fresh")
        with self.assertRaises(ValueError):
            history(d)

    def test_no_duplicate_rule_names(self):
        d = deepcopy(self.d)
        d["rules"].append(dict(d["rules"][-1]))
        with self.assertRaises(ValueError):
            history(d)

    def test_posterior_over_partitions(self):
        revs = partition_posterior(self.d, self.h)
        self.assertEqual(
            [v for _, v, _ in revs["v1"]], [Fraction(8000, 8003), Fraction(3, 8003)]
        )
        self.assertEqual(len(revs["v2"]), 8)

    def test_no_local_mass(self):
        p = marginal(self.d, self.h)
        self.assertEqual(p["C8"][3], Fraction(8000, 8003) + Fraction(3, 8003 * 20))
        self.assertEqual(p["C4"][1], Fraction(8001, 8003))
        self.assertEqual(p["C9"][1], Fraction(1, 2))

    def test_flags(self):
        out = {v["scope"]: v for v in flags(self.d, self.h, self.s.ids)}
        self.assertEqual([k for k, r in out.items() if r["alarm"]], ["C4", "C8"])
        self.assertEqual(out["C8"]["unshared_mass"], 0.05)
        self.assertEqual(out["C4"]["unshared_mass"], 1 / 3)
        self.assertEqual(out["C7"]["drop_without_sharing"], 0)

    def test_no_validation_for_top_bin(self):
        trials = holdouts(self.d)
        self.assertEqual(len(trials), 8)
        self.assertLess(max(v["top_mass"] for v in trials), 0.9996)
        self.assertEqual(ceil(log(0.05) / log(0.9996)), 7488)

    def test_joint_matches_exact_marginal(self):
        scopes, p = worlds(self.d, self.h)
        self.assertEqual(len(p), 120)
        self.assertEqual(sum(p.values()), 1)
        a = marginal(self.d, self.h)
        for i, k in enumerate(scopes):
            for j in self.h[k]:
                self.assertEqual(sum(v for w, v in p.items() if w[i] == j), a[k][j])

    def test_all_120_witnesses(self):
        scopes, p = worlds(self.d, self.h)
        for world in p:
            for event in self.d["episodes"]:
                self.assertIn(world[scopes.index(event["scope"])], event["applicable"])
        self.assertEqual(Counter(x[7] for x in p), Counter({i: 6 for i in range(20)}))


class Selection(Base):
    def test_counts(self):
        self.assertEqual(len(self.s.cases), 8285)
        self.assertEqual(sum(c["local"] for c in self.s.demand.values()), 500)
        self.assertEqual(
            self.s.demand["C8"], dict(shared=940, branches=112, known=330, local=65)
        )

    def test_duplicate_case_rejected(self):
        with self.assertRaises(ValueError):
            histogram(self.s.cases + [self.s.cases[0]])

    def test_ranking(self):
        ranked = self.s.ranking()
        self.assertEqual(len(ranked), 12)
        self.assertEqual([r["question"] for r in ranked[:2]], ["C8-limit", "C4-limit"])
        self.assertAlmostEqual(ranked[0]["score"], 940 * log2(5))
        self.assertAlmostEqual(ranked[1]["score"], 809 * log2(3))

    def test_exhaustive_objective_all_questions(self):
        # Recompute by filtering the full joint, with no bucket-size shortcut.
        scopes, p = worlds(self.d, self.h)
        for row in self.s.ranking():
            q = Question(row["scope"], row["field"])
            groups = defaultdict(list)
            for world in p:
                label = q.answer(self.d["rules"][world[scopes.index(q.scope)]])
                groups[label].append(world)
            gains = []
            for group in groups.values():
                reduced = [len({z[i] for z in group}) for i in range(len(scopes))]
                gains.append(
                    sum(
                        self.s.demand[k]["shared"] * log2(len(self.h[k]) / reduced[i])
                        for i, k in enumerate(scopes)
                    )
                )
            self.assertAlmostEqual(min(gains), row["score"])

    def test_conditional_entropy_via_exhaustion(self):
        scopes, joint = worlds(self.d, self.h)
        p = marginal(self.d, self.h)
        for row in self.s.ranking(mode="posterior"):
            q = Question(row["scope"], row["field"])
            result = 0.0
            for k in scopes:
                e = entropy(p[k].values())
                for options in partitions(q, self.d, self.h).values():
                    entries = Counter()
                    for world, mass in joint.items():
                        if world[scopes.index(q.scope)] in options:
                            entries[world[scopes.index(k)]] += mass
                    z = sum(entries.values())
                    e -= float(z) * entropy(v / z for v in entries.values())
                result += self.s.demand[k]["shared"] * e
            self.assertAlmostEqual(result, row["score"], places=8)

    def test_original_answer(self):
        old = self.s.top(mode="old")
        self.assertEqual(old["question"], "C9-at_least_2")
        self.assertEqual(old["unique_and_setup_gain"], 269)
        self.assertEqual(self.s.top(mode="movement_yes_no")["question"], old["question"])
        self.assertEqual(self.s.top(mode="posterior")["question"], old["question"])

    def test_complete_movement_reply(self):
        r = impacts(self.q, self.d, self.h)
        self.assertEqual((r["options"], r["worst_remaining"]), (5, 4))
        self.assertEqual(r["min_rules_completed"], 0)
        self.assertEqual(
            len({frozenset(v) for v in partitions(self.q, self.d, self.h).values()}), 5
        )

    def test_counting_disputed_decisions(self):
        first = self.s.top(mode="decisions")
        self.assertEqual(first["question"], "C8-limit")
        self.assertEqual(first["disputed_facts"], 6)
        self.assertEqual(first["min_facts_resolved"], 4)
        self.assertEqual(first["score"], 940 * 4)
        self.assertEqual(self.s.top(mode="decisions", access={"C4"})["score"], 809 * 2)
        self.assertEqual(self.s.top(mode="decisions", access={"C9"})["score"], 864)

    def test_ambiguous_case_witness(self):
        # Two candidate rules agree on every past review in the named scope.
        # For a complete, correct amount they disagree exactly at +2 and +3.
        self.assertTrue({1, 3} <= self.h["C8"])
        self.assertEqual(self.h["C7"], {3})
        differences = []
        for j in (1, 2, 3, 4):
            q = Question("C8", f"at_least_{j}")
            if q.answer(self.d["rules"][1]) != q.answer(self.d["rules"][3]):
                differences.append(j)
        self.assertEqual(differences, [2, 3])

    def test_repeated_cases_do_not_increase_belief(self):
        before = marginal(self.d, self.h)
        counts = {k: {unit: 2 * x for unit, x in d.items()} for k, d in self.s.demand.items()}
        self.assertEqual(self.s.top(counts)["score"], self.s.top()["score"] * 2)
        self.assertEqual(before, marginal(self.d, self.h))

    def test_scope_or_role(self):
        self.assertEqual(self.s.top(access={"C9"})["question"], "C9-at_least_2")
        self.assertIsNone(self.s.top(access={"C1", "C2"}))
        self.assertIsNone(self.s.top(access=set()))
        self.assertEqual(self.s.top(access={"C4", "C9"})["question"], "C4-limit")

    def test_usefulness_threshold(self):
        def rates(r):
            return {q["question"]: r for q in self.s.ranking() if q["scope"] == "C8"}

        self.assertEqual(self.s.top(probability=rates(0.58))["question"], "C4-limit")
        self.assertEqual(self.s.top(probability=rates(0.59))["question"], "C8-limit")
        self.assertEqual(self.s.top(cost={"C8-limit": 1.71})["question"], "C4-limit")
        self.assertEqual(self.s.top(cost={"C8-limit": 1.70})["question"], "C8-limit")

    def test_bad_values(self):
        for opt in [
            dict(mode="x"),
            dict(cost={"C8-limit": 0}),
            dict(dimension="row"),
            dict(mix=-1),
            dict(probability={"C4-limit": 1.1}),
        ]:
            with self.assertRaises(ValueError):
                self.s.top(**opt)

    def test_extrapolation_mixture(self):
        self.assertEqual(self.s.top(mode="posterior", mix=0.14)["question"], "C9-at_least_2")
        self.assertEqual(self.s.top(mode="posterior", mix=0.15)["question"], "C8-limit")
        labels = {r["question"]: r["score"] for r in self.s.ranking(mode="uniform")}
        for candidate in self.s.ranking(mode="posterior", mix=1.0):
            self.assertAlmostEqual(labels[candidate["question"]], candidate["score"])

    def test_volume_alternatives(self):
        for key in ("shared", "branches", "known"):
            self.assertEqual(self.s.top(dimension=key)["question"], "C8-limit")


class Reply(Base):
    def simulate(self, answer, auth=True, scope=True):
        return preview(self.q, answer, self.d, self.h, self.s.cases, auth, scope)

    def test_each_limit_one_field_only(self):
        for d in range(5):
            change = self.simulate(str(d))
            impacted = set(change["impacted"])
            self.assertEqual(len(impacted), 940)
            self.assertEqual(change["remaining"], [d, d + 5, d + 10, d + 15])
            self.assertTrue(
                all(
                    r["scope"] == "C8" and r["local"] == "0"
                    for r in self.s.cases
                    if int(r["case_id"]) in impacted
                )
            )

    def test_no_response_no_assumptions(self):
        for answer in ("unknown", "varies", "other", "unsure", "5", "-1", "", None, {}, []):
            change = self.simulate(answer)
            self.assertEqual(change["impacted"], [])
            self.assertEqual(len(change["remaining"]), 20)

    def test_scope_without_authority(self):
        for who, where in [
            (True, False),
            (False, True),
            (False, False),
            ("yes", True),
            (True, 1),
        ]:
            self.assertFalse(self.simulate("1", who, where)["impacted"])

    def test_unchanged_alternative(self):
        updated, effects = update(self.s, self.q, "3")
        self.assertEqual(effects["C4"]["after"], 3)
        self.assertGreater(effects["C4"]["top_mass_after"], effects["C4"]["mass_before"])
        self.assertEqual(effects["C4"]["kind"], "belief only")
        self.assertEqual(len(updated["C8"]), 4)

    def test_broken_link(self):
        updated, effects = update(self.s, self.q, "1")
        self.assertEqual(effects["C8"]["old_mode_mass_after"], 0)
        self.assertEqual(effects["C8"]["top_mass_after"], 0.25)
        self.assertEqual(effects["C4"]["top_mass_after"], 1 / 3)
        self.assertEqual(effects["C4"]["case_count"], 809)
        self.assertEqual(effects["C4"]["kind"], "belief only")
        self.assertEqual(updated["C4"], self.h["C4"])
        self.assertEqual(effects["C9"]["kind"], "unchanged")

    def test_conditional_probability_matches_refit(self):
        scopes, joint = worlds(self.d, self.h)
        for q in [Question(r["scope"], r["field"]) for r in self.s.ranking()]:
            for reply, selection in partitions(q, self.d, self.h).items():
                update_h, _ = update(self.s, q, reply)
                new = marginal(self.d, update_h)
                smaller = {
                    z: p for z, p in joint.items() if z[scopes.index(q.scope)] in selection
                }
                z = sum(smaller.values())
                for i, key in enumerate(scopes):
                    ref = Counter()
                    for world, p in smaller.items():
                        ref[world[i]] += p / z
                    self.assertEqual(new[key], ref)


class Replay(Base):
    def test_no_later_data_needed(self):
        with TemporaryDirectory() as temp:
            p = Path(temp)
            shutil.copytree(INPUT, p / "input")
            out = prepare(p / "plan", p / "input")
            self.assertEqual(out["name"], "C8-limit")
            for f in (ROOT / "plan").iterdir():
                self.assertEqual((p / "plan" / f.name).read_bytes(), f.read_bytes())

    def test_holdout_rates(self):
        scores = read(ROOT / "checks" / "summary.json")
        self.assertEqual(scores["metrics"]["desired"]["naive"]["false_pass"], 192)
        self.assertEqual(scores["metrics"]["without_exception"]["naive"]["false_pass"], 0)
        self.assertEqual(scores["metrics"]["silent_change"]["guarded"]["false_pass"], 192)
        self.assertEqual(scores["metrics"]["desired"]["hypothetical_answer"]["false_pass"], 0)
        self.assertEqual(scores["flips"], 192)

    def test_counterexamples(self):
        subset = loadrows(ROOT / "checks" / "mistakes.csv")
        self.assertEqual([int(r["misclassified"]) for r in subset], [96, 96])
        self.assertTrue(all(r["after_answer"] == "FAIL" for r in subset))
        self.assertEqual(decision([], 2), "REVIEW")
        self.assertEqual(decision([1, 3], 2), "REVIEW")

    def test_all_rows_audited(self):
        rows = loadrows(ROOT / "checks" / "impact.csv")
        self.assertEqual(len({r["case_id"] for r in rows}), 8285)
        self.assertEqual({r["status"] for r in rows}, {"PENDING"})
        self.assertEqual(
            Counter(r["impact"] for r in rows),
            {"unchanged": 6036, "direct clause": 940, "local only": 500, "belief only": 809},
        )

    def test_case_evidence_boundary(self):
        rows = loadrows(ROOT / "checks" / "impact.csv")
        for r in rows:
            if r["impact"] == "local only":
                self.assertEqual(r["largest_rule_mass_after"], "")
                self.assertEqual(r["local_rules_after"], "")
            if r["requirement_added"]:
                self.assertEqual(r["scope"], "C8")
                self.assertEqual(r["local_rules_after"], "4")
                self.assertEqual(r["largest_rule_mass_after"], "0.25")
            if r["impact"] == "belief only":
                self.assertEqual(r["scope"], "C4")
                self.assertFalse(r["requirement_added"])
                self.assertEqual(r["local_rules_before"], r["local_rules_after"])
                self.assertAlmostEqual(float(r["largest_rule_mass_after"]), 1 / 3)
        self.assertEqual(sum(bool(r["requirement_added"]) for r in rows), 940)

    def test_benchmark_counts(self):
        stats = read(ROOT / "plan" / "summary.json")["benchmark"]
        self.assertEqual(stats["robust"], {"C8-limit": 63, "C4-limit": 1})
        self.assertEqual(stats["nominal"], {"C9-at_least_2": 64})


if __name__ == "__main__":
    unittest.main()
