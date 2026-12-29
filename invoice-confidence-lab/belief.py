"""Exact, finite review model for the bundled synthetic invoice history."""

import csv
import json
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations, product
from math import fsum, log2, prod
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "input"
FEATURES = ("medium", "layout", "feed")
PARTITIONS = tuple(c for i in range(4) for c in combinations(FEATURES, i))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def loadrows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def table(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def history(data, omitted=()):
    rows = data["episodes"]
    pool = frozenset(range(len(data["rules"])))
    contexts = {row["key"]: row for row in data["contexts"]}
    if len(contexts) != len(data["contexts"]):
        raise ValueError("Repeated scope")
    if len({json.dumps(r, sort_keys=True) for r in data["rules"]}) != len(pool):
        raise ValueError("Duplicate rule description")
    eligible = {k: pool for k in contexts}
    trace = defaultdict(list)
    seen = {}
    for event in rows:
        k = event["scope"]
        if event["available"] > data["cut"] or k in omitted:
            continue
        if event["family"] in seen:
            if seen[event["family"]] != event:
                raise ValueError("Conflicting family records")
            continue
        if k not in contexts or not set(event["applicable"]) <= pool:
            raise ValueError("Scope or rule mismatch")
        seen[event["family"]] = event
        trace[k].append(event["family"])
        eligible[k] &= frozenset(event["applicable"])
    if any(not h for h in eligible.values()):
        raise ValueError("Contradictory records. Reconcile before selecting a question.")
    return eligible, {k: trace[k] for k in eligible}


def partition_posterior(data, allowed):
    # A revision is always a boundary. Within each revision all eight
    # candidate attribute subsets have equal prior mass.
    results = {}
    for rev in sorted({s["revision"] for s in data["contexts"]}):
        rows = [s for s in data["contexts"] if s["revision"] == rev]
        nb = len(data["rules"])
        alternatives = []
        for cols in PARTITIONS:
            members = defaultdict(list)
            for s in rows:
                members[tuple(s[c] for c in cols)].append(s["key"])
            groups = []
            prob = Fraction(1, len(PARTITIONS))
            for keys in members.values():
                compatible = frozenset.intersection(*(allowed[k] for k in keys))
                prob *= Fraction(len(compatible), nb)
                groups.append((keys, tuple(sorted(compatible))))
            if prob:
                alternatives.append((cols, prob, groups))
        norm = sum(p for _, p, _ in alternatives)
        if not norm:
            raise ValueError("No explanation in the rule family")
        results[rev] = [(cols, p / norm, g) for cols, p, g in alternatives]
    return results


def marginal(data, allowed):
    probs = {k: Counter() for k in allowed}
    for alternatives in partition_posterior(data, allowed).values():
        for _, mass, groups in alternatives:
            for keys, possible in groups:
                for k in keys:
                    for i in possible:
                        probs[k][i] += mass / len(possible)
    return probs


def worlds(data, allowed):
    """Return one probability per distinct assignment, even under overlapping explanations."""
    scopes = tuple(sorted(allowed))
    if prod(len(v) for v in allowed.values()) > 200000:
        raise ValueError("The small replay enumerates only the bundled history")
    joint = {(): Fraction(1)}
    for alternatives in partition_posterior(data, allowed).values():
        revision = Counter()
        for _, mass, groups in alternatives:
            choices = [v for _, v in groups]
            amount = mass / prod(map(len, choices))
            for selected in product(*choices):
                assignment = tuple(
                    sorted((name, i) for i, (keys, _) in zip(selected, groups) for name in keys)
                )
                revision[assignment] += amount
        joint = {a + b: p * q for a, p in joint.items() for b, q in revision.items()}
    out = {tuple(dict(s)[k] for k in scopes): w for s, w in joint.items()}
    # The maximally split explanation is always supported. Thus every
    # Cartesian combination of locally possible rules really is feasible.
    if len(out) != prod(len(v) for v in allowed.values()) or sum(out.values()) != 1:
        raise ArithmeticError("Joint support is incomplete")
    return scopes, out


def flags(data, allowed, ids):
    probs = marginal(data, allowed)
    rows = []
    for k, values in probs.items():
        high = max(values.values())
        tied = sorted(i for i, p in values.items() if p == high)
        expected = Fraction(1, len(allowed[k]))
        reason = "direct support"
        if not ids[k]:
            reason = "no local reviews"
        elif len(allowed[k]) > 1:
            reason = "unresolved locally"
        caps = sorted({data["rules"][i]["max_right_px"] for i in allowed[k]})
        rows.append(
            dict(
                scope=k,
                episodes=len(ids[k]),
                compatible=len(allowed[k]),
                top_rules=" ".join(map(str, tied)),
                top_mass=float(high),
                exact_mass=str(high),
                unshared_mass=float(expected),
                drop_without_sharing=float(high - expected),
                different_limits=" ".join(map(str, caps)),
                reason=reason,
                alarm=int(high >= Fraction(95, 100) and len(allowed[k]) > 1),
            )
        )
    return rows


def holdouts(data):
    observed, ids = history(data)
    rows = []
    for k in sorted(observed):
        if not ids[k]:
            continue
        held, _ = history(data, (k,))
        prob = marginal(data, held)[k]
        high = max(prob.values())
        winners = [i for i, p in prob.items() if p == high]
        if len(winners) != 1:
            grade = "tied"
        elif winners[0] not in observed[k]:
            grade = "contradicted"
        elif len(observed[k]) > 1:
            grade = "compatible but unconfirmed"
        else:
            grade = "confirmed within language"
        rows.append(
            dict(
                held_out=k,
                withheld_families=len(ids[k]),
                top_mass=float(high),
                tied_policies=len(winners),
                test=grade,
            )
        )
    return rows


def histogram(rows):
    counts = defaultdict(Counter)
    ids = set()
    branches = {}
    for row in rows:
        num = int(row["case_id"])
        if num in ids:
            raise ValueError("Duplicate case")
        ids.add(num)
        k = row["scope"]
        branch = int(row["branch"])
        if branches.setdefault(branch, k) != k:
            raise ValueError("Conflicting branch scope")
        counter = counts[k]
        if int(row["local"]):
            counter["local"] += 1
            continue
        counter["shared"] += 1
        counter["known"] += int(row["known_setup"])
        counter[("branch", branch)] = 1
    return {
        k: dict(
            shared=c["shared"],
            known=c["known"],
            local=c["local"],
            branches=sum(1 for col in c if isinstance(col, tuple)),
        )
        for k, c in sorted(counts.items())
    }


def entropy(distribution):
    return -fsum(float(v) * log2(float(v)) for v in distribution if v > 0)
