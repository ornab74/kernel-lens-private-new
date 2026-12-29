"""A finite Bayesian learner for synthetic invoice review histories only.

Reads the 'before' and 'after' fields jointly. The audit set, the later build
and the generator of simulated dispositions are outside the learning path.
"""

import hashlib
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations

import numpy as np

from previous_rules import answers, language
from shared import DATA, csvread, load

RULES = language()
UNIVERSE = frozenset(range(len(RULES)))
DISPOSITIONS = {
    "confirmed_repair": (False, True),
    "approved_variation": (True, True),
    "confirmed_regression": (True, False),
}
ATTRIBUTES = ("medium", "layout", "feed")
SUBSETS = tuple(k for i in range(4) for k in combinations(ATTRIBUTES, i))


def screen(ledger, cutoff):
    """One attributed outcome per repair family. Stop on conflicting copies."""
    byline = {}
    counts = Counter()
    for r in sorted(ledger, key=lambda x: (int(x["known_on"]), x["lineage"])):
        counts["records"] += 1
        if int(r["known_on"]) > cutoff or int(r["opened"]) > cutoff:
            counts["later"] += 1
            continue
        if r["decision"] not in DISPOSITIONS:
            counts["unattributed"] += 1
            continue
        key = r["lineage"]
        if key in byline:
            if any(
                r[k] != byline[key][k]
                for k in ("scope", "decision", "record", "profile", "input")
            ):
                raise ValueError("Reconcile conflicting copies of " + key)
            counts["copies"] += 1
            continue
        byline[key] = r
    counts["retained"] = len(byline)
    return list(byline.values()), dict(counts)


def observed(rows, source):
    results = []
    for r in rows:
        ref, left, right = source[int(r["record"])]
        yes1 = answers(ref, left)
        yes2 = answers(ref, right)
        results.append((r, yes1, yes2))
    return results


def eligible(row, positive_only=False):
    info, yes1, yes2 = row
    required = DISPOSITIONS[info["decision"]]
    return {
        i
        for i, h in enumerate(RULES)
        if all(
            ((h in group) == answer)
            for group, answer in zip((yes1, yes2), required)
            if (answer or not positive_only)
        )
    }


def evidence(contexts, measurements, positive_only=False, exclude=()):
    alive = {c["key"]: set(UNIVERSE) for c in contexts}
    evidence_ids = defaultdict(list)
    trace = []
    for measurement in measurements:
        r = measurement[0]
        if r["decision"] in exclude:
            continue
        key = r["scope"]
        fits = eligible(measurement, positive_only)
        before = len(alive[key])
        alive[key] &= fits
        evidence_ids[key].append(r["lineage"])
        trace.append(
            dict(
                lineage=r["lineage"],
                context=key,
                decision=r["decision"],
                known_on=int(r["known_on"]),
                input=r["input"],
                consistent_with_episode=len(fits),
                rules_before=before,
                rules_left=len(alive[key]),
                surviving_rule_ids=" ".join(map(str, sorted(alive[key]))),
            )
        )
    return alive, evidence_ids, trace


def posterior(contexts, local, subsets=SUBSETS):
    """Exact marginalization over all eight metadata partitions in a revision.

    For each partition choose a uniform rule independently per group.
    A clean labeled history is possible for a group under n of the 20 rules.
    The group's likelihood is n/20, regardless of its case count.
    """
    dist = {c["key"]: [Fraction(0) for _ in RULES] for c in contexts}
    explain = []
    for revision in sorted({c["revision"] for c in contexts}):
        # An inconsistent label set cannot support any transfer.
        # Quarantine that context rather than rejecting unrelated histories.
        items = [c for c in contexts if c["revision"] == revision and local[c["key"]]]
        if not items:
            continue
        candidates = []
        for attrs in subsets:
            groups = {}
            keys = {}
            for c in items:
                key = tuple(c[k] for k in attrs)
                keys[c["key"]] = key
                groups.setdefault(key, set(UNIVERSE)).intersection_update(local[c["key"]])
            mass = Fraction(1, len(subsets))
            for group in groups.values():
                mass *= Fraction(len(group), len(RULES))
            candidates.append((attrs, mass, groups, keys))
        z = sum((v[1] for v in candidates), Fraction(0))
        for attrs, mass, groups, keys in candidates:
            weight = mass / z if z else Fraction(0)
            explain.append(
                dict(
                    revision=revision,
                    features="+".join(attrs) or "none",
                    probability=float(weight),
                    exact=str(weight),
                )
            )
            if weight:
                for key, g in keys.items():
                    for i in groups[g]:
                        dist[key][i] += weight / len(groups[g])
    return dist, explain


def compile_model(contexts, local, ids):
    dist, parts = posterior(contexts, local)
    records = {}
    for c in contexts:
        name = c["key"]
        mass = dist[name]
        winners = [i for i, m in enumerate(mass) if m == max(mass) and m > 0]
        # A strong ranking alone has no authority to narrow a rule.
        if not winners or not local[name]:
            label = "conflict"
        elif not ids.get(name):
            label = "no history"
        elif len(local[name]) == 1:
            label = "unique"
        else:
            label = "partial"
        records[name] = dict(
            context=c,
            kind=label,
            episodes=sorted(ids.get(name, [])),
            compatible=sorted(local[name]),
            top=winners,
            weight=float(max(mass)),
            probabilities=list(map(float, mass)),
        )
    return dict(
        rule_language=[r.as_dict() for r in RULES], by_context=records, partitions=parts
    )


def clarify(model, key, distance, accepted, source):
    """A product decision covering ONE entire named scope. A build cannot call this."""
    if (
        type(accepted) is not bool
        or type(distance) is not int
        or distance not in range(1, 5)
        or not source
    ):
        raise ValueError("Need a scoped, explicit judgment for a whole-pixel move")
    entries = model["by_context"]
    if entries[key]["kind"] not in ("partial", "unique"):
        raise ValueError("No trusted starting history for the proposed clarification")
    local = {k: set(c["compatible"]) for k, c in entries.items()}
    ids = {k: c["episodes"][:] for k, c in entries.items()}
    local[key] = {i for i in local[key] if (RULES[i].max_right_px >= distance) == accepted}
    ids[key].append(source)
    return compile_model([v["context"] for v in entries.values()], local, ids)


def training(data=DATA):
    meta = load(data / "history_info.json")
    contexts = load(data / "contexts.json")
    good, counts = screen(csvread(data / "episodes.csv"), meta["cutoff"])
    with np.load(data / "episodes.npz", allow_pickle=False) as bundle:
        src = bundle["pairs"]
    if hashlib.sha256(src.tobytes()).hexdigest() != meta["input_digest"]:
        raise ValueError("Historical measurements differ")
    pairs = observed(good, src)
    alive, ids, trace = evidence(contexts, pairs)
    results = compile_model(contexts, alive, ids)
    controls = {}
    for name, positives, omit in [
        ("only_approvals", True, ()),
        ("no_regressions", False, ("confirmed_regression",)),
        ("no_repairs", False, ("confirmed_repair",)),
    ]:
        x, lines, _ = evidence(contexts, pairs, positives, omit)
        controls[name] = compile_model(contexts, x, lines)
    return results, counts, trace, controls
