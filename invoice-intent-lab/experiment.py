"""Independent audit of frozen drafts on seven later variants of the invoice."""

import hashlib
import sys
from pathlib import Path

import numpy as np

from drafts import queue, summary, verify
from learn import clarify
from previous_rules import answers
from runtime import Book, apply_rule, decide_ids, demo_fields
from shared import DATA, ROOT, csvwrite, load, save


def tally(records, method, target="desired"):
    counts = dict(
        total=len(records), correct_pass=0, correct_fail=0, false_pass=0, false_fail=0, review=0
    )
    for r in records:
        test = r[method]
        if test == "REVIEW":
            counts["review"] += 1
        else:
            counts[("correct_" if test == r[target] else "false_") + test.lower()] += 1
    counts["decided"] = len(records) - counts["review"]
    return counts


def committed_outputs(frozen, data):
    verify(frozen)
    with np.load(frozen / "anchors.npz", allow_pickle=False) as f:
        refs = f["anchor"]
    with np.load(data / "later.npz", allow_pickle=False) as f:
        future = dict(f)
    for row in load(data / "later.json"):
        assert hashlib.sha256(future[row["variant"]].tobytes()).hexdigest() == row["digest"]
    assert np.array_equal(future["restored"], refs)
    assert all(
        np.array_equal(np.roll(refs, i, axis=3), future["right_" + str(i)]) for i in range(1, 5)
    )
    return refs, future


def before_grading(model, controls, refs, future):
    predictions = []
    for h in range(24):
        for j, letter in enumerate("ABCD"):
            template = refs[h, j]
            for kind, outputs in future.items():
                plane = outputs[h, j]
                allowed = answers(template, plane)
                strict = "PASS" if np.array_equal(template, plane) else "FAIL"
                for key, spec in model["by_context"].items():
                    scoped = apply_rule(spec, allowed)
                    eager = (
                        decide_ids(spec["top"], allowed) if spec["weight"] >= 0.95 else "REVIEW"
                    )
                    prev = (
                        apply_rule(model["by_context"]["C7"], allowed)
                        if key == "C9"
                        else scoped
                    )
                    rec = dict(
                        scope=key,
                        profile=h,
                        invoice=letter,
                        variant=kind,
                        initial=scoped,
                        top95=eager,
                        exact=strict,
                        stale_revision=prev,
                    )
                    for test, m in controls.items():
                        rec[test] = apply_rule(m["by_context"][key], allowed)
                    predictions.append(rec)
    return predictions


def acceptances(refs, future):
    # Score with direct pixel comparison for each allowed translation.
    # Different implementation from the fitted rule language.
    grids = np.zeros((5,) + refs.shape, dtype=np.uint8)
    grids[0] = refs
    for shift in range(1, 5):
        grids[shift, :, :, :, shift:] = refs[:, :, :, :-shift]
    atlas = {}
    for kind, values in future.items():
        match = (grids == values[None]).all(axis=(3, 4))
        atlas[kind] = np.maximum.accumulate(match, axis=0)
    return atlas


def grade(atlas, row, limit):
    return (
        "PASS"
        if atlas[row["variant"]][limit, int(row["profile"]), "ABCD".index(row["invoice"])]
        else "FAIL"
    )


def retest(before, after, rows):
    base, _ = summary(rows, before)
    next_, _ = summary(rows, after)
    return dict(
        fully_bound_before=base["unique_bound"],
        fully_bound_after=next_["unique_bound"],
        more_bound=next_["unique_bound"] - base["unique_bound"],
        more_unique=next_["unique_any_profile"] - base["unique_any_profile"],
        missing_profile=base["templates_with_unknown_profile"],
        local_before=base["local_only"],
        local_after=next_["local_only"],
    )


def run(frozen, dest, data=DATA):
    dest.mkdir(exist_ok=False, parents=True)
    refs, bank = committed_outputs(frozen, data)
    model = load(frozen / "model.json")
    controls = load(frozen / "ablations.json")
    methods = ["initial", "top95", "exact", "stale_revision", *controls.keys()]
    predictions = before_grading(model, controls, refs, bank)
    csvwrite(dest / "predictions.csv", predictions)
    # Only now use the separate policy file and the hypothetical additional answer.
    truth = load(ROOT / "fixture/audit_truth.json")
    limits = truth["limits"]
    decision = truth["simulated_decision"]
    chosen = load(frozen / "summary.json")["example"]
    assert (chosen["ask"], chosen["offset"]) == (decision["scope"], decision["right_px"])
    updated = clarify(
        model, decision["scope"], decision["right_px"], decision["accepted"], decision["source"]
    )
    alternative = clarify(
        model, decision["scope"], decision["right_px"], True, "opposite simulated policy"
    )
    atlas = acceptances(refs, bank)
    rows = []
    for r in predictions:
        key = r["scope"]
        choice = limits[key]
        alternative_policy = truth["unchanged_alternative"].get(key, choice)
        drift = truth["unannounced_change"].get(key, choice)
        after = r["initial"]
        if key == decision["scope"]:
            h, j = r["profile"], "ABCD".index(r["invoice"])
            acceptable = answers(refs[h, j], bank[r["variant"]][h, j])
            after = apply_rule(updated["by_context"][key], acceptable)
        rows.append(
            dict(
                **r,
                desired=grade(atlas, r, choice),
                without_exception=grade(atlas, r, alternative_policy),
                silent_change=grade(atlas, r, drift),
                with_clarification=after,
            )
        )
    csvwrite(dest / "graded.csv", rows)
    per_scope = []
    for key, spec in model["by_context"].items():
        group = [r for r in rows if r["scope"] == key]
        per_scope.append(
            dict(
                **spec["context"],
                history_count=len(spec["episodes"]),
                grade=spec["kind"],
                model_mass=spec["weight"],
                most_likely=" ".join(map(str, spec["top"])),
                accepted_rule_id=limits[key],
                **tally(group, "initial"),
                top95_errors=sum(r["top95"] not in ("REVIEW", r["desired"]) for r in group),
            )
        )
    csvwrite(dest / "contexts.csv", per_scope)
    test = queue(chosen["seed"], data)
    result = dict(
        variants=len(bank),
        profiles=24,
        inputs=4,
        distinct_measurements=len(bank) * 24 * 4,
        policy_comparisons=len(rows),
        algorithms={k: tally(rows, k) for k in methods + ["with_clarification"]},
        no_exception=tally(rows, "top95", "without_exception"),
        if_requirement_changed_silently=tally(rows, "initial", "silent_change"),
        impact=retest(model, updated, test),
        opposite_impact=retest(model, alternative, test),
    )
    assert result["impact"] == result["opposite_impact"]
    book = Book.read(frozen)
    walkthrough = []
    for num in (9139, 7048, 8110, 1420):
        row = book.rows[num]
        assert row["required"] == "ABCD" and row["profile"] == "3"
        for kind in bank:
            fields = demo_fields(bank, row, kind)
            scope = book.scope_for_fixture(row)
            walkthrough.append(
                dict(
                    case=num,
                    context=row["scope"],
                    observed=kind,
                    initial=book.check(num, fields, scope),
                    if_accepted=book.check(num, fields, scope, alternative),
                    if_rejected=book.check(num, fields, scope, updated),
                )
            )
    csvwrite(dest / "same_outputs.csv", walkthrough)
    save(dest / "summary.json", result)
    return result


if __name__ == "__main__":
    print(run(Path(sys.argv[1]), Path(sys.argv[2])))
