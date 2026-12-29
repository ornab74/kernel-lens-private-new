"""Synthetic historical answers. No frequencies are empirical engineer error rates.

A family is one hypothetical invoice release with a proposed 1 px limit and
independent expected outcomes for its source and all requested target cells.
This is deliberately a transparent, learnable distribution. The drift block
breaks the association between a release note and the location of exceptions.
"""

from collections import defaultdict
from math import comb
from random import Random
from statistics import mean
from triage_order import Fitted, Family, scores
from ledger import save_json, write_rows

BASES = ("example", "recollection", "document cited")
# start inclusive, count, seed, shifted
BLOCKS = {
    "fit": (1, 4200, 32087, False),
    "validate": (4201, 1050, 32089, False),
    "later": (5251, 2100, 32099, False),
    "shifted": (7351, 2100, 32117, True),
}
K = (1, 3, 5)


def segments(demand):
    groups = defaultdict(set)
    for key in sorted(demand):
        p = int(key[1:3])
        for cue in [f"font-{p // 4}", f"size-{p % 4}", f"amount-{key[-1]}"]:
            groups[cue].add(key)
    return {name: frozenset(group) for name, group in sorted(groups.items())}


def varied(cue, demand, steps=5):
    """Start in the named segment. Then vary font, size and amount."""
    if not (0 < steps <= len(demand)):
        raise ValueError("Invalid sample size")
    groups = segments(demand)
    seen = set()
    order = []
    tags = {k: {g for g in groups if k in groups[g]} for k in demand}
    while len(order) < steps:
        candidates = groups[cue] if not order else set(demand) - set(order)
        x = min(candidates, key=lambda k: (-len(tags[k] - seen), -demand[k], k))
        order.append(x)
        seen.update(tags[x])
    return order


def generate(block, demand, *, repeat=0):
    start, n, seed, shift = BLOCKS[block]
    rng = Random(seed + repeat * 1_000_000)
    groups = segments(demand)
    keys = sorted(groups)
    cells = sorted(demand)
    for family in range(start, start + n):
        b = rng.randrange(len(BASES))
        cue = rng.choice(keys)
        local = (0.18, 0.08, 0.02)[b] if not shift else (0.23, 0.17, 0.13)[b]
        p = (0.55, 0.30, 0.15)[b] if not shift else (0.60, 0.50, 0.40)[b]
        origin = 1 if rng.random() >= local else rng.choice([0, 3])
        bad = frozenset()
        if origin == 1 and rng.random() < p:
            selector = rng.random()
            if selector < 0.08:
                bad = frozenset(cells)  # A true exception on the original incident alone.
            elif selector < (0.55 if shift else 0.23):
                bad = frozenset({rng.choice(cells)})  # Single exception anywhere.
            elif selector < 0.72 and not shift:
                bad = groups[cue]
            else:
                bad = groups[rng.choice(keys)]
        yield Family(family, BASES[b], cue, origin, bad)


def freeze(demand, dest):
    # No later outcomes available to this computation.
    fit = Fitted(generate("fit", demand))
    alpha = fit.tune(generate("validate", demand))
    profiles = segments(demand)
    plans = {}
    detail = []
    for cue in sorted(profiles):
        first = fit.forecast(BASES[0], cue, demand, alpha)
        for b in BASES:
            p, v = fit.predict(b, alpha)
            plans[b, cue] = type(first)(p, v, first.checks, first.support, first.disagreement)
        for j, k in enumerate(first.checks):
            detail.append(
                dict(
                    release_note=cue,
                    comparison_number=j + 1,
                    cell=k,
                    families_in_scope=first.support[j],
                    estimated_disagreement=round(first.disagreement[j], 6),
                    case_uses=demand[k],
                )
            )
    byvolume = sorted(demand, key=lambda k: (-demand[k], k))
    # Strong, transparent baseline. Check the most used combinations in
    # the named segment before moving to the rest of the queue.
    cue_first = {k: sorted(byvolume, key=lambda x: x not in g) for k, g in profiles.items()}
    write_rows(dest / "review_order.csv", detail)
    model = dict(
        train=BLOCKS["fit"][1],
        validation=BLOCKS["validate"][1],
        smoothing=alpha,
        rank_shrinkage=10,
        prior_local=round(fit.p, 6),
        prior_scope=round(fit.v, 6),
        risks={basis: [round(v, 6) for v in fit.predict(basis, alpha)] for basis in BASES},
    )
    save_json(dest / "model.json", model)
    return plans, byvolume, cue_first, fit.p, fit.v


def audit(demand, plans, big, cue_first, prior_wrong, prior_broad, dest):
    events = []
    output = {}
    rates = []
    diverse = {k: varied(k, demand) for k in segments(demand)}
    for block in ["later", "shifted"]:
        examples = list(generate(block, demand))
        marks = scores(examples, plans)
        ok = [r for r in examples if not r.wrong]
        exceptions = [r for r in ok if r.exceptions]
        marks["constant_local_brier"] = round(
            mean((prior_wrong - r.wrong) ** 2 for r in examples), 6
        )
        marks["constant_scope_brier"] = round(
            mean((prior_broad - bool(r.exceptions)) ** 2 for r in ok), 6
        )
        for b in BASES:
            batch = [r for r in examples if r.basis == b]
            local_ok = [r for r in batch if not r.wrong]
            pred = plans[b, batch[0].cue]
            rates.append(
                dict(
                    block=block,
                    basis=b,
                    independent_families=len(batch),
                    local_predicted=round(pred.local_risk, 5),
                    local_observed=round(mean(x.wrong for x in batch), 5),
                    local_ok=len(local_ok),
                    exceptions_predicted_given_local_ok=round(pred.scope_risk_if_local_ok, 5),
                    exceptions_observed_given_local_ok=round(
                        mean(bool(x.exceptions) for x in local_ok), 5
                    ),
                )
            )
        results = []
        for r in exceptions:
            sequence = plans[r.basis, r.cue].checks

            def stop(order):
                return next((j + 1 for j, k in enumerate(order[:5]) if k in r.exceptions), None)

            results.append(
                dict(
                    block=block,
                    family=r.family,
                    basis=r.basis,
                    cue=r.cue,
                    exceptions=len(r.exceptions),
                    ranked_hit=stop(sequence),
                    volume_hit=stop(big),
                    cue_hit=stop(cue_first[r.cue]),
                    varied_hit=stop(diverse[r.cue]),
                )
            )
        events.extend(results)
        for k in K:
            for strategy in ("ranked", "volume", "cue", "varied"):
                marks[f"{strategy}_{k}"] = sum(
                    (x[strategy + "_hit"] or 99) <= k for x in results
                )
            n = len(demand)
            marks[f"random_mean_{k}"] = round(
                sum(1 - comb(n - len(x.exceptions), k) / comb(n, k) for x in exceptions), 2
            )
        for strategy in ("ranked", "volume", "cue", "varied"):
            hits = marks[strategy + "_5"]
            marks[strategy + "_passes"] = len(ok) - hits
            marks[strategy + "_undetected"] = len(exceptions) - hits
            marks[strategy + "_residual_rate"] = round(
                (len(exceptions) - hits) / (len(ok) - hits), 6
            )
        marks["both_catch"] = sum(bool(x["ranked_hit"] and x["varied_hit"]) for x in results)
        marks["neither_catches"] = sum(
            not (x["ranked_hit"] or x["varied_hit"]) for x in results
        )
        marks["varied_only"] = marks["varied_5"] - marks["both_catch"]
        marks["ranked_only"] = marks["ranked_5"] - marks["both_catch"]
        output[block] = marks
    write_rows(dest / "exception_detection.csv", events)
    write_rows(dest / "observed_rates.csv", rates)
    save_json(dest / "model_audit.json", output)
    return output
