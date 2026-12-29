"""Small exact calculator to check the decision-theoretic objective.

This is an enumerator for teaching and validation, never the 10,000-row path.
The joint distribution can include correlation and evidence interactions.
"""
from __future__ import annotations

from collections import defaultdict
import numpy as np


def risk(probability, losses, observations, selected=()):
    """Bayes risk after observing a chosen subset of evidence columns.

    Each row is one possible world, including any observation noise.
    losses[world, case, action] already includes the case's policy weight.
    Actions are independent across cases in this small calculator.
    """
    p = np.asarray(probability, dtype=float)
    loss = np.asarray(losses, dtype=float)
    x = np.asarray(observations)
    if (p.ndim != 1 or loss.ndim != 3 or x.ndim != 2 or
            len(p) != len(loss) or len(p) != len(x)):
        raise ValueError("Expected one probability, loss matrix and observation vector per world")
    if not np.isclose(p.sum(), 1.0) or not np.all(p >= 0) or not np.all(np.isfinite(loss)):
        raise ValueError("Invalid probability distribution or loss")
    groups = defaultdict(lambda: np.zeros(loss.shape[1:], dtype=float))
    for w, prob in enumerate(p):
        key = tuple(x[w, j] for j in selected)
        groups[key] += prob * loss[w]
    # The sum in each group is already weighted by its observation probability.
    return float(sum(weighted.min(axis=1).sum() for weighted in groups.values()))


def value(probability, losses, observations, queries, pending=()):
    """Incremental EVSI, before the proposed jobs' opportunity costs."""
    p, loss, x = probability, losses, observations
    return (risk(p, loss, x, pending)
            - risk(p, loss, x, tuple(pending) + tuple(queries)))


def complementary_example():
    """Two register fields. Together they tell us if two build labels match."""
    rows = np.array([[0, 0], [0, 1], [1, 0], [1, 1]])
    p = np.full(4, .25)
    # Wrongly announcing either 'same' or 'different' costs one unit.
    same = rows[:, 0] == rows[:, 1]
    loss = np.column_stack((~same, same)).astype(float)[:, None, :]
    return {"prior_risk": risk(p, loss, rows),
            "first_field": value(p, loss, rows, [0]),
            "second_field": value(p, loss, rows, [1]),
            "both": value(p, loss, rows, [0, 1]),
            "second_if_first_pending": value(p, loss, rows, [1], pending=[0])}


if __name__ == "__main__":
    print(complementary_example())
