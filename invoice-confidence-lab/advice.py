"""Generate a hypothetical invoice review question without future policy labels."""

import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import ceil, log
from pathlib import Path

from belief import (
    INPUT,
    flags,
    histogram,
    history,
    holdouts,
    loadrows,
    read,
    save,
    table,
    worlds,
)
from choice import (
    Question,
    fit_questions,
    partitions,
    pick,
    preview,
    rank,
    score_bounds,
)
from consequences import trace


@dataclass
class Snapshot:
    data: dict
    allowed: dict
    ids: dict
    cases: list
    demand: dict
    cache: tuple

    @classmethod
    def load(cls, source=INPUT):
        data = read(source / "evidence.json")
        allowed, ids = history(data)
        cases = loadrows(source / "pending.csv")
        return cls(data, allowed, ids, cases, histogram(cases), fit_questions(data, allowed))

    def ranking(self, **kwargs):
        return rank(self.data, self.allowed, self.demand, self.cache, **kwargs)

    def top(self, custom=None, **kwargs):
        return pick(
            self.data,
            self.allowed,
            self.demand if custom is None else custom,
            self.cache,
            **kwargs,
        )


def benchmark(s, source):
    groups = defaultdict(dict)
    for row in loadrows(source / "other_queues.csv"):
        k = row["scope"]
        cols = {name: int(row[name]) for name in ("shared", "known", "branches")}
        if int(row["example"]):
            assert all(s.demand[k][c] == v for c, v in cols.items())
            continue
        groups[int(row["queue"])][k] = cols
    rows = []
    for seed, demand in sorted(groups.items()):
        winner = s.top(demand)
        model = s.top(demand, mode="posterior")
        rows.append(
            dict(
                seed=seed,
                robust=winner["question"],
                nominal=model["question"],
                robust_reach=winner["cases"],
                nominal_reach=model["cases"],
                branches=s.top(demand, dimension="branches")["question"],
                profile_only=s.top(demand, dimension="known")["question"],
                movement_only=s.top(demand, mode="movement_yes_no")["question"],
                previous_objective=s.top(demand, mode="old")["question"],
            )
        )
    return rows


def alternatives(s):
    rows = []
    for weight in [0, 0.01, 0.05, 0.10, 0.14, 0.15, 0.2, 0.25, 0.50, 0.75, 1.0]:
        r = s.ranking(mode="posterior", mix=weight)
        scores = {e["question"]: e["score"] for e in r}
        rows.append(
            dict(
                unshared_weight=weight,
                top=r[0]["question"],
                billing_v1=scores["C8-limit"],
                paper_v1=scores["C4-limit"],
                orders_v2=scores["C9-at_least_2"],
            )
        )
    return rows


def all_responses(s, ranking):
    rows = []
    for r in ranking:
        q = Question(r["scope"], r["field"])
        for a in list(partitions(q, s.data, s.allowed)) + ["varies", "other", "unknown"]:
            answer = preview(q, a, s.data, s.allowed, s.cases, True, True)
            rules = answer["remaining"]
            rows.append(
                dict(
                    question=q.name,
                    answer=a,
                    status=answer["status"],
                    affected=len(answer["impacted"]),
                    rules_left=len(rules),
                    surviving_ids=" ".join(map(str, rules)),
                    pending=len(s.cases),
                )
            )
    return rows


def prepare(dest, source=INPUT):
    dest.mkdir(parents=True, exist_ok=False)
    s = Snapshot.load(source)
    alerts = flags(s.data, s.allowed, s.ids)
    folds = holdouts(s.data)
    ranked = s.ranking()
    chosen = ranked[0]
    trace(s, chosen, dest)
    q = Question(chosen["scope"], chosen["field"])
    next_best = next(z for z in ranked if z["scope"] != chosen["scope"])
    table(dest / "question_ranking.csv", ranked)
    table(dest / "warnings.csv", alerts)
    table(dest / "holdouts.csv", folds)
    table(dest / "responses.csv", all_responses(s, ranked))
    table(dest / "sensitivity.csv", alternatives(s))
    backtest = benchmark(s, source)
    table(dest / "benchmarks.csv", backtest)
    scopes, assignments = worlds(s.data, s.allowed)
    table(
        dest / "worlds.csv",
        [
            dict(world=i + 1, **dict(zip(scopes, world)), mass=str(prob))
            for i, (world, prob) in enumerate(sorted(assignments.items()))
        ],
    )
    rows = []
    for r in s.cases:
        affected = q.scope == r["scope"] and not int(r["local"])
        decision = (
            "local evidence"
            if int(r["local"])
            else ("movement clause only" if affected else "outside question")
        )
        available = len(s.allowed[r["scope"]])
        rows.append(
            dict(
                **r,
                action=decision,
                eligible=int(affected),
                prior_candidates=available if not int(r["local"]) else "",
                worst_remaining=(chosen["worst_remaining"] if affected else available)
                if not int(r["local"])
                else "",
                case_status="PENDING",
            )
        )
    table(dest / "case_scope.csv", rows)
    sensitivity = score_bounds(s.data, s.allowed, s.demand, s.cache)
    old = s.top(mode="old")
    expected = s.top(mode="posterior")
    summary = dict(
        synthetic=True,
        illustration=22645,
        pending=len(rows),
        no_share=sum(int(r["local"]) for r in rows),
        name=q.name,
        wording=chosen["prompt"],
        applicable=chosen["cases"],
        branches=chosen["branches"],
        known=chosen["setups"],
        possibilities_before=chosen["before"],
        possibilities_after=chosen["worst_remaining"],
        first_choice=chosen["score"],
        second_choice=next_best["question"],
        second_score=next_best["score"],
        minimum_relative_answer_rate=next_best["score"] / chosen["score"],
        maximum_relative_cost=chosen["score"] / next_best["score"],
        policy_worlds=len(assignments),
        informative_questions=len(ranked),
        no_history_contexts=[x["scope"] for x in alerts if not x["episodes"]],
        evidence_families=sum(len(v) for v in s.ids.values()),
        high_score_warnings=[x["scope"] for x in alerts if x["alarm"]],
        max_holdout=max(row["top_mass"] for row in folds),
        n_at_9996=sum(row["top_mass"] >= 0.9996 for row in folds),
        zero_error_iid_example=ceil(log(0.05) / log(0.9996)),
        original_model_question=expected["question"],
        original_model_score=expected["score"],
        original_model_score_on_chosen=chosen["original_or_mixed_total"],
        counting_disputed_facts=s.top(mode="decisions")["question"],
        facts_resolved=chosen["min_facts_resolved"],
        movement_binary_only=s.top(mode="movement_yes_no")["question"],
        old_question=old["question"],
        old_unique_known=old["unique_and_setup_gain"],
        known_only=s.top(dimension="known")["question"],
        branches_only=s.top(dimension="branches")["question"],
        switches=sensitivity,
        benchmark={
            name: dict(Counter(r[name] for r in backtest))
            for name in (
                "robust",
                "nominal",
                "branches",
                "profile_only",
                "movement_only",
                "previous_objective",
            )
        },
    )
    save(dest / "summary.json", summary)
    return summary


if __name__ == "__main__":
    print(prepare(Path(sys.argv[1])))
