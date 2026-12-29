"""Retrospective. Run after the question has been chosen. Uses no new binaries."""

import sys
from collections import Counter
from pathlib import Path

from advice import Snapshot
from belief import ROOT, loadrows, read, save, table
from choice import Question, partitions
from consequences import audit_scope


def decision(support, votes):
    if not support:
        return "REVIEW"
    verdicts = {bool(votes & (1 << i)) for i in support}
    if len(verdicts) > 1:
        return "REVIEW"
    return "PASS" if True in verdicts else "FAIL"


def measure(rows, key, truth):
    counts = Counter()
    for row in rows:
        outcome = row[key]
        if outcome == "REVIEW":
            counts["review"] += 1
        elif outcome == row[truth]:
            counts["correct"] += 1
        elif outcome == "PASS":
            counts["false_pass"] += 1
        elif outcome == "FAIL":
            counts["false_fail"] += 1
        else:
            raise ValueError("Unknown value")
    return {k: counts[k] for k in ("correct", "false_pass", "false_fail", "review")}


def run(plan, target, records=ROOT / "retrospective", source=ROOT / "input"):
    target.mkdir(parents=True, exist_ok=False)
    s = Snapshot.load(source)
    choice = read(plan / "summary.json")
    row = loadrows(plan / "question_ranking.csv")[0]
    q = Question(row["scope"], row["field"])
    assert q.name == choice["name"] == s.top()["question"]
    diagnostics = {r["scope"]: r for r in loadrows(plan / "warnings.csv")}
    cases = {
        (r["profile"], r["amount"], r["output"]): int(r["acceptance_mask"])
        for r in loadrows(records / "image_votes.csv")
    }
    truth = read(records / "variants.json")
    scenarios = ["desired", "without_exception", "silent_change"]
    limits = {key: dict(truth["limits"]) for key in scenarios}
    limits["without_exception"].update(truth["unchanged_alternative"])
    limits["silent_change"].update(truth["unannounced_change"])
    votes = []
    for event in loadrows(records / "scores.csv"):
        k = event["scope"]
        d = diagnostics[k]
        top = list(map(int, d["top_rules"].split()))
        bitmask = cases[event["profile"], event["invoice"], event["variant"]]
        forecast = decision(top, bitmask) if float(d["top_mass"]) >= 0.95 else "REVIEW"
        only_history = decision(s.allowed[k], bitmask) if s.ids[k] else "REVIEW"
        exposure = decision(s.allowed[k], bitmask)
        # A fresh disclosure of one approved limit says nothing about the two
        # other rule dimensions. This is a comparison of hypothetical votes.
        released = {}
        for scenario in scenarios:
            if k != q.scope:
                next_vote = only_history
            else:
                actual = q.answer(
                    dict(
                        max_right_px=limits[scenario][k],
                        comparison="full image",
                        preview_permitted=False,
                    )
                )
                ids = partitions(q, s.data, s.allowed).get(actual, ())
                next_vote = decision(ids, bitmask)
            released["answer_" + scenario] = next_vote
        votes.append(
            dict(
                **event,
                naive=forecast,
                guarded=only_history,
                all_compatible=exposure,
                **released,
            )
        )
    tests = Counter()
    for r in votes:
        if r["naive"] == "PASS" and r["desired"] == "FAIL":
            tests[r["scope"], r["variant"], r["answer_desired"]] += 1
    group = []
    for k in sorted(s.allowed):
        part = [r for r in votes if r["scope"] == k]
        conf = diagnostics[k]
        predicted = list(map(int, conf["top_rules"].split()))
        truth_id = next(
            i
            for i, rule in enumerate(s.data["rules"])
            if rule
            == dict(
                max_right_px=limits["desired"][k],
                comparison="full image",
                preview_permitted=False,
            )
        )
        grade = (
            "top correct"
            if predicted == [truth_id]
            else "tied"
            if truth_id in predicted
            else "top wrong"
        )
        group.append(
            dict(
                scope=k,
                raw=float(conf["top_mass"]),
                warning=int(conf["alarm"]),
                audit=grade,
                naive_false_pass=measure(part, "naive", "desired")["false_pass"],
                guarded_false_pass=measure(part, "guarded", "desired")["false_pass"],
                guarded_if_silent=measure(part, "guarded", "silent_change")["false_pass"],
            )
        )
    table(target / "context_check.csv", group)
    details = [
        dict(scope=k, variant=t, after_answer=z, misclassified=n)
        for (k, t, z), n in sorted(tests.items())
    ]
    table(target / "mistakes.csv", details)
    subset = [r for r in votes if r["scope"] == q.scope]
    direct = Counter()
    for r in subset:
        if r["all_compatible"] == "REVIEW" and r["answer_desired"] != "REVIEW":
            direct[r["variant"]] += 1
    metrics = {}
    for name in scenarios:
        metrics[name] = dict(
            naive=measure(votes, "naive", name),
            guarded=measure(votes, "guarded", name),
            hypothetical_answer=measure(votes, "answer_" + name, name),
        )
    # Evaluate all five possible caps using the same votes. No value was used
    # by the ranking algorithm to choose an incident or a question.
    possibilities = []
    for answer, ids in partitions(q, s.data, s.allowed).items():
        counts = Counter()
        for (h, t, variant), mask in cases.items():
            before = decision(s.allowed[q.scope], mask)
            after = decision(ids, mask)
            if before == "REVIEW" and after != "REVIEW":
                counts["settled"] += 1
            if after == "REVIEW":
                counts["unknown"] += 1
        possibilities.append(
            dict(
                answer=answer,
                possible_rules=len(ids),
                resolved_previously_split_votes=counts["settled"],
                undecided=counts["unknown"],
            )
        )
    table(target / "possible_answers.csv", possibilities)
    result = dict(
        impact=audit_scope(s, q, str(truth["limits"][q.scope]), target),
        selected=q.name,
        profile_amount_variants=len(cases),
        comparisons=len(votes),
        exception=truth["limits"][q.scope],
        alternative=limits["without_exception"][q.scope],
        flips=sum(r["desired"] != r["without_exception"] for r in votes),
        metrics=metrics,
        changed_by_answer=direct,
        exposed_failures=details,
    )
    save(target / "summary.json", result)
    return result


if __name__ == "__main__":
    print(run(Path(sys.argv[1]), Path(sys.argv[2])))
