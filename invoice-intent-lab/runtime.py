"""Execute learned layout predicates against recorded invoice outputs only."""

from dataclasses import dataclass

import numpy as np

from drafts import template_id, verify
from learn import clarify
from previous_rules import answers, language, verdict
from shared import ROOT, csvread, load

RULES = language()
ABSTAIN = "REVIEW"


def decide_ids(ids, allowed):
    if not ids or allowed is None:
        return ABSTAIN
    return verdict([RULES[j] for j in ids], allowed)


def apply_rule(entry, allowed):
    if entry is None or entry["kind"] not in ("unique", "partial"):
        return ABSTAIN
    return decide_ids(entry["compatible"], allowed)


@dataclass
class Book:
    model: dict
    refs: np.ndarray
    config: dict
    rows: dict
    catalog: dict

    @classmethod
    def read(cls, source=ROOT / "frozen", name="example"):
        if name not in ("saved", "example"):
            raise ValueError("Unknown example")
        verify(source)
        with np.load(source / "anchors.npz", allow_pickle=False) as f:
            refs = f["anchor"]
        learned = load(source / "model.json")
        if learned["rule_language"] != [rule.as_dict() for rule in RULES]:
            raise ValueError("Rule language changed")
        return cls(
            learned,
            refs,
            load(source / "scope.json"),
            {int(r["case_id"]): r for r in csvread(source / (name + ".csv"))},
            load(source / (name + "_library.json")),
        )

    def scope_for_fixture(self, row):
        """The offline exercise supplies this information independently."""
        if row["profile"] == "":
            return None
        i = int(row["profile"])
        return dict(
            policy=self.model["by_context"][row["scope"]]["context"].copy(),
            profile=self.config["profiles"][i].copy(),
            cairo=self.config["cairo"],
            input_totals={
                ch: self.config["inputs"]["ABCD".index(ch)] for ch in row["required"]
            },
        )

    def check(self, num, observed, scope, model=None):
        """Evaluate complete local examples. A verdict never updates the queue."""
        if type(num) is not int or num not in self.rows:
            return ABSTAIN
        row = self.rows[num]
        entry = self.catalog.get(row["draft_id"])
        if not entry or entry["status"] not in ("partial_bound", "unique_bound"):
            return ABSTAIN
        if scope is None or scope != self.scope_for_fixture(row):
            return ABSTAIN
        if not isinstance(observed, dict) or set(observed) != set(row["required"]):
            return ABSTAIN
        profile = int(row["profile"])
        correct = template_id(row["scope"], row["required"], profile)
        if correct != row["draft_id"]:
            return ABSTAIN
        env = self.model if model is None else model
        spec = env["by_context"].get(row["scope"])
        if spec is None or spec["context"] != scope["policy"]:
            return ABSTAIN
        if not set(spec["compatible"]) <= set(entry["rules"]):
            return ABSTAIN
        possible = set(RULES)
        for name, field in observed.items():
            if (
                not isinstance(field, np.ndarray)
                or field.dtype != np.uint8
                or field.shape != (40, 200)
            ):
                return ABSTAIN
            # All requested amounts must pass under the SAME policy.
            possible.intersection_update(answers(self.refs[profile, "ABCD".index(name)], field))
        return apply_rule(spec, possible)


def demo_fields(bank, row, kind):
    if row["profile"] == "":
        return {}
    return {key: bank[kind][int(row["profile"]), "ABCD".index(key)] for key in row["required"]}


def display(book, num, bank, decision=None):
    row = book.rows[num]
    spec = book.model["by_context"][row["scope"]]
    model = book.model
    if decision is not None:
        model = clarify(model, "C9", 2, decision, "simulated_C9_scope_review")
    print(
        "Case",
        num,
        "branch",
        row["branch_id"],
        "tests",
        row["required"],
        "profile",
        row["profile"] or "unknown",
    )
    print(*spec["context"].values(), row["stage"])
    print("History", row["evidence_lineages"] or "no central draft")
    if row["draft_id"]:
        ids = model["by_context"][row["scope"]]["compatible"]
        print("Possible right limits in pixels", *[RULES[i].max_right_px for i in ids])
    print("Recorded examples only. Case remains", row["case_result"])
    for kind in bank:
        answer = book.check(
            num, demo_fields(bank, row, kind), book.scope_for_fixture(row), model
        )
        print(" ", kind.ljust(12), answer)
    print()
