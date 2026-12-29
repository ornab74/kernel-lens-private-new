"""Counterfactual revision of beliefs. Content authority stays local."""

from collections import Counter

from belief import entropy, marginal, partition_posterior, table
from choice import Question, partitions


def update(s, q, response):
    # A trusted answer to one field restricts precisely one support set.
    choices = partitions(q, s.data, s.allowed)
    if response not in choices:
        raise ValueError("No applicable, in-language answer")
    narrowed = dict(s.allowed)
    narrowed[q.scope] = frozenset(choices[response])
    prior = marginal(s.data, s.allowed)
    after = marginal(s.data, narrowed)
    effect = {}
    for k in sorted(s.ids):
        group = s.demand[k]
        p = prior[k]
        r = after[k]
        winner = min(j for j, w in p.items() if w == max(p.values()))
        category = "direct clause" if k == q.scope else "belief only" if p != r else "unchanged"
        effect[k] = dict(
            scope=k,
            kind=category,
            case_count=group["shared"],
            before=len(s.allowed[k]),
            after=len(narrowed[k]),
            mode_before=winner,
            mass_before=float(p[winner]),
            old_mode_mass_after=float(r[winner]),
            top_mass_after=float(max(r.values())),
            prior_entropy=entropy(p.values()),
            next_entropy=entropy(r.values()),
        )
    return narrowed, effect


def trace(s, question, path):
    q = Question(question["scope"], question["field"])
    details = []
    decisions = []
    for answer in partitions(q, s.data, s.allowed):
        after, effects = update(s, q, answer)
        details.extend(dict(answer=answer, **v) for v in effects.values())
        for version, options in partition_posterior(s.data, after).items():
            for features, p, _ in options:
                decisions.append(
                    dict(
                        answer=answer,
                        revision=version,
                        features="+".join(features) or "none",
                        probability=float(p),
                        mass=str(p),
                    )
                )
    table(path / "conditional_scores.csv", details)
    table(path / "conditional_sharing.csv", decisions)


def audit_scope(s, q, answer, path):
    _, impact = update(s, q, answer)
    counts = Counter()
    rows = []
    contexts = {item["key"]: item for item in s.data["contexts"]}
    for case in s.cases:
        k = case["scope"]
        scope = contexts[k]
        local = bool(int(case["local"]))
        action = "local only" if local else impact[k]["kind"]
        counts[action] += 1
        note = {
            "local only": "Keep with local review",
            "unchanged": "No change from this answer",
            "direct clause": "Limit only. Other requirements unconfirmed",
            "belief only": "Recheck transfer. No requirement changed",
        }[action]
        rows.append(
            dict(
                case_id=case["case_id"],
                branch=case["branch"],
                scope=k,
                revision=scope["revision"],
                medium=scope["medium"],
                layout=scope["layout"],
                feed=scope["feed"],
                setup_known=int(case["known_setup"]),
                simulated_question=q.name,
                simulated_answer_px=answer,
                impact=action,
                local_rules_before="" if local else impact[k]["before"],
                local_rules_after="" if local else impact[k]["after"],
                largest_rule_mass_before="" if local else impact[k]["mass_before"],
                largest_rule_mass_after="" if local else impact[k]["top_mass_after"],
                requirement_added="maximum right shift" if action == "direct clause" else "",
                interpretation=note,
                status="PENDING",
            )
        )
    table(path / "impact.csv", rows)
    return dict(counts)
