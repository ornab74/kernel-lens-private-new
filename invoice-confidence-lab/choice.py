"""Choose one invoice requirement question. All answers are hypothetical."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import fsum, isfinite, log2

from belief import entropy, worlds

FIELDS = (
    "limit",
    "comparison",
    "preview",
    "at_least_1",
    "at_least_2",
    "at_least_3",
    "at_least_4",
)


@dataclass(frozen=True)
class Question:
    scope: str
    field: str

    @property
    def name(self):
        return self.scope + "-" + self.field

    def answer(self, rule):
        if self.field == "limit":
            return str(rule["max_right_px"])
        if self.field == "comparison":
            return rule["comparison"]
        if self.field == "preview":
            return "yes" if rule["preview_permitted"] else "no"
        if self.field.startswith("at_least_") and self.field in FIELDS:
            return "yes" if rule["max_right_px"] >= int(self.field[-1]) else "no"
        raise ValueError("Unknown invoice question")


def question_text(q, data):
    c = next(r for r in data["contexts"] if r["key"] == q.scope)
    where = dict(medium=c["medium"], layout=c["layout"], feed=c["feed"])
    kind = "on-screen" if where["medium"] == "screen" else "printed"
    label = "order" if where["feed"] == "orders" else "billing"
    address = f"{c['revision']} {kind} {label} {where['layout']}s"
    if q.field == "limit":
        return f"For {address}, what is the largest rightward shift in pixels allowed for a complete, correct total across the supported fonts and sizes?"
    if q.field == "comparison":
        return f"For {address}, must the full rendering match or are matching layout summaries sufficient?"
    if q.field == "preview":
        return f"For {address}, is a cropped preview acceptable?"
    d = int(q.field[-1])
    return (
        f"For {address}, may a complete, correct total move {d} pixel"
        + ("" if d == 1 else "s")
        + " to the right?"
    )


def partitions(q, data, allowed):
    result = defaultdict(set)
    for i in sorted(allowed[q.scope]):
        result[q.answer(data["rules"][i])].add(i)
    return dict(result)


def candidates(data, allowed):
    return [
        q
        for k in sorted(allowed)
        for f in FIELDS
        if len(partitions(q := Question(k, f), data, allowed)) > 1
    ]


def impacts(q, data, allowed):
    buckets = partitions(q, data, allowed)
    size = len(allowed[q.scope])
    counts = [len(v) for v in buckets.values()]

    # An alternate objective counts distinct unresolved decisions in this
    # rule language. A change in how many times a rule is encoded cannot
    # affect these six yes/no questions.
    def disputed(ids):
        return sum(
            len({Question(q.scope, field).answer(data["rules"][i]) for i in ids}) > 1
            for field in FIELDS
            if field != "limit"
        )

    gaps = disputed(allowed[q.scope])
    worst_gaps = max(disputed(ids) for ids in buckets.values())
    return dict(
        options=len(counts),
        before=size,
        worst_remaining=max(counts),
        min_reduction=log2(size / max(counts)),
        mean_uniform=entropy(n / size for n in counts),
        min_rules_completed=int(max(counts) == 1),
        disputed_facts=gaps,
        min_facts_resolved=gaps - worst_gaps,
    )


def fit_questions(data, allowed):
    scopes, joint = worlds(data, allowed)
    active = {key: i for i, key in enumerate(scopes) if len(allowed[key]) > 1}
    # Cache joint frequencies of each answer with each still-uncertain local rule.
    questions = candidates(data, allowed)
    cache = {}
    for q in questions:
        stats = {}
        for other, i in active.items():
            tab = defaultdict(lambda: [0.0, 0])
            for assignment, mass in joint.items():
                answer = q.answer(data["rules"][assignment[active[q.scope]]])
                cell = tab[answer, assignment[i]]
                cell[0] += float(mass)
                cell[1] += 1
            stats[other] = dict(tab)
        cache[q] = stats
    return cache, len(joint)


def mi(table, size, alpha=0.0):
    # alpha trades the fitted distribution for a local, uniform reference
    # distribution. It is a sensitivity parameter, not an estimated error rate.
    if not 0 <= alpha <= 1:
        raise ValueError("Mixture must be in [0,1]")
    left = Counter()
    right = Counter()
    entries = []
    for (y, z), (p, m) in table.items():
        weight = (1 - alpha) * p + alpha * m / size
        left[y] += weight
        right[z] += weight
        entries.append((y, z, weight))
    info = fsum(w * log2(w / (left[y] * right[z])) for y, z, w in entries if w > 0)
    return 0.0 if abs(info) < 1e-12 else info


def rank(
    data,
    allowed,
    pop,
    cache,
    mode="robust",
    mix=0.0,
    access=None,
    probability=None,
    cost=None,
    dimension="shared",
):
    if mode not in ("robust", "posterior", "uniform", "old", "movement_yes_no", "decisions"):
        raise ValueError("Unknown objective")
    if dimension not in ("shared", "known", "branches"):
        raise ValueError("Unsupported impact unit")
    tables, size = cache
    result = []
    for q, tab in tables.items():
        if access is not None and q.scope not in access:
            continue
        if mode in ("old", "movement_yes_no") and not q.field.startswith("at_least"):
            continue
        if mode == "old" and len(allowed[q.scope]) == len(data["rules"]):
            continue
        p = (probability or {}).get(q.name, 1.0)
        c = (cost or {}).get(q.name, 1.0)
        if not 0 <= p <= 1 or not isfinite(c) or c <= 0:
            raise ValueError("Bad answer probability or cost")
        group = pop[q.scope]
        n = group[dimension]
        effects = impacts(q, data, allowed)
        info = {other: mi(stats, size, mix) for other, stats in tab.items()}
        local_info = n * info[q.scope]
        total = fsum(pop[k][dimension] * v for k, v in info.items())
        robust = n * effects["min_reduction"]
        decisions = n * effects["min_facts_resolved"]
        expected = n * effects["mean_uniform"]
        ready = effects["min_rules_completed"] * group["known"]
        score = (
            {
                "robust": robust,
                "posterior": total,
                "uniform": expected,
                "decisions": decisions,
                "old": ready,
                "movement_yes_no": robust,
            }[mode]
            * p
            / c
        )
        result.append(
            dict(
                question=q.name,
                scope=q.scope,
                field=q.field,
                cases=group["shared"],
                setups=group["known"],
                branches=group["branches"],
                **effects,
                score=score,
                guaranteed_specificity=robust,
                guaranteed_decision_count=decisions,
                uniform_expected=expected,
                original_or_mixed_total=total,
                local_information=local_info,
                indirect_model_information=total - local_info,
                unique_and_setup_gain=ready,
                answer_probability=p,
                cost=c,
                prompt=question_text(q, data),
            )
        )
    # The one numeric question and the single yes/no split are equivalent
    # whenever only two adjacent caps remain. Prefer the binary wording then.
    return sorted(
        result, key=lambda r: (-round(r["score"], 9), r["field"] == "limit", r["question"])
    )


def pick(*args, **kwargs):
    ranking = rank(*args, **kwargs)
    if not ranking or ranking[0]["score"] <= 0:
        return None
    return ranking[0]


def score_bounds(data, allowed, pop, cache):
    # Explore sensitivity, without assuming monotonicity. Refine each change
    # of winner on a grid. Only the supplementary illustration uses this grid.
    def winner(x):
        return pick(data, allowed, pop, cache, "posterior", mix=x)["question"]

    switches = []
    before = winner(0.0)
    for j in range(1, 201):
        after = winner(j / 200)
        if after != before:
            lo, hi = (j - 1) / 200, j / 200
            for _ in range(42):
                mid = (lo + hi) / 2
                if winner(mid) == before:
                    lo = mid
                else:
                    hi = mid
            switches.append(dict(before=before, after=after, mix=(lo + hi) / 2))
        before = after
    return switches


def preview(q, answer, data, allowed, rows, verified=False, all_setups=False):
    """Planning overlay. Never alter the underlying eligibility or case result."""
    split = partitions(q, data, allowed)
    if isinstance(answer, str):
        answer = answer.strip().lower()
    if verified is not True or all_setups is not True:
        return dict(
            status="scope not confirmed", impacted=[], remaining=sorted(allowed[q.scope])
        )
    if answer in ("unknown", "varies", "other", "unsure", "outside", "skip", None):
        return dict(
            status="requires separate review", impacted=[], remaining=sorted(allowed[q.scope])
        )
    if not isinstance(answer, str) or answer not in split:
        return dict(
            status="incompatible or outside language",
            impacted=[],
            remaining=sorted(allowed[q.scope]),
        )
    if len(split) == 1:
        return dict(status="already implied", impacted=[], remaining=sorted(allowed[q.scope]))
    matched = [
        int(r["case_id"]) for r in rows if r["scope"] == q.scope and int(r["local"]) == 0
    ]
    return dict(status="simulation only", impacted=matched, remaining=sorted(split[answer]))
