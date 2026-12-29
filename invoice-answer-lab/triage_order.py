"""Small fitted categorical model for requesting independent invoice reviews.

The training unit is one fully audited decision family. A source mismatch
and an exception elsewhere are different labels. Neither score has the
ability to issue an approval. The objects returned are risk estimates and a
ranked sequence of records to consult if all prior comparisons agreed.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import fsum
from statistics import mean


@dataclass(frozen=True)
class Family:
    family: int
    basis: str
    cue: str
    origin_limit: int
    exceptions: frozenset[str]

    @property
    def wrong(self):
        return self.origin_limit != 1


@dataclass(frozen=True)
class Forecast:
    local_risk: float
    scope_risk_if_local_ok: float
    checks: tuple[str, ...]
    support: tuple[int, ...]
    disagreement: tuple[float, ...]


def unique(rows):
    items = {}
    for row in rows:
        if row.family in items and items[row.family] != row:
            raise ValueError("Contradictory family")
        items[row.family] = row
    return list(items.values())


def smooth(rows, attribute, ref, strength):
    # The global rate is shrunk toward 1/2 by one observation of each label.
    # Empty or novel groups fall back to the pooled rate for ranking alone.
    if not rows:
        return ref
    count = sum(bool(getattr(r, attribute)) for r in rows)
    return (count + strength * ref) / (len(rows) + strength)


class Fitted:
    def __init__(self, history):
        self.rows = unique(history)
        clean = [x for x in self.rows if not x.wrong]
        if not clean:
            raise ValueError("Need independently confirmed source decisions")
        self.clean = clean
        self.p = (sum(x.wrong for x in self.rows) + 1) / (len(self.rows) + 2)
        self.v = (sum(bool(x.exceptions) for x in clean) + 1) / (len(clean) + 2)
        self.by_basis = defaultdict(list)
        self.by_cue = defaultdict(list)
        for r in self.rows:
            self.by_basis[r.basis].append(r)
            if not r.wrong:
                self.by_cue[r.cue].append(r)

    def predict(self, basis, strength):
        history = self.by_basis.get(basis, [])
        eligible = [r for r in history if not r.wrong]
        return (
            smooth(history, "wrong", self.p, strength),
            smooth(eligible, "exceptions", self.v, strength),
        )

    def tune(self, validation):
        val = unique(validation)
        if min(r.family for r in val) <= max(r.family for r in self.rows):
            raise ValueError("Validation overlaps training")

        def loss(s):
            table = {b: self.predict(b, s) for b in sorted({r.basis for r in val})}
            return (
                mean((table[r.basis][0] - r.wrong) ** 2 for r in val)
                + mean(
                    (table[r.basis][1] - bool(r.exceptions)) ** 2 for r in val if not r.wrong
                )
            ) / 2

        return min((0, 1, 3, 10, 30, 100, 300), key=loss)

    def forecast(self, basis, cue, demand, strength, steps=5):
        if not (0 < steps <= len(demand)):
            raise ValueError("Invalid number of target comparisons")
        p, risk = self.predict(basis, strength)
        # The cue ranks locations, pooled across bases. Condition at the
        # family level so that correlated confirmations do not vote again.
        cohort = self.by_cue.get(cue, [])
        reference = self.clean
        choices = []
        supports = []
        estimates = []
        for _ in range(steps):
            counts = Counter(k for h in cohort for k in h.exceptions)
            pool = Counter(k for h in reference for k in h.exceptions)
            options = {}
            for k in sorted(demand):
                if k in choices:
                    continue
                pooled = (pool[k] + 1) / (len(reference) + 2)
                # A fixed modest shrinkage for selecting a record, distinct
                # from the validation-selected smoothing on the two risks.
                options[k] = (counts[k] + 10 * pooled) / (len(cohort) + 10)
            winner = min(options, key=lambda k: (-options[k], -demand[k], k))
            choices.append(winner)
            supports.append(len(cohort))
            estimates.append(options[winner])
            cohort = [h for h in cohort if winner not in h.exceptions]
            reference = [h for h in reference if winner not in h.exceptions]
        return Forecast(p, risk, tuple(choices), tuple(supports), tuple(estimates))


def scores(trials, predictions):
    v = unique(trials)
    valid = [r for r in v if not r.wrong]

    def risk(row):
        return predictions[(row.basis, row.cue)]

    local = fsum((risk(r).local_risk - int(r.wrong)) ** 2 for r in v) / len(v)
    scope = fsum(
        (risk(r).scope_risk_if_local_ok - int(bool(r.exceptions))) ** 2 for r in valid
    ) / len(valid)
    return dict(
        families=len(v),
        wrong_local=len(v) - len(valid),
        local_correct=len(valid),
        too_broad=sum(bool(r.exceptions) for r in valid),
        local_brier=round(local, 6),
        conditional_scope_brier=round(scope, 6),
    )
