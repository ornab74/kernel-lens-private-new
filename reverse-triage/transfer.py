"""A small Bayesian decision example for the invoice layout regression.

All probabilities and loss units here are assumed for illustration. The
experiment in study.py does not rely on this model. Outcomes are used to
plan ordinary review only. There is no transition to a verified case state.
"""
import itertools
import json

import numpy as np

from exact import risk, value


def forecast(prior, likelihood, conditional):
    """A single common observation revises N planning probabilities.

    prior[k] is the current probability of shared regime k.
    likelihood[y,k] is the probability of observing y in that regime.
    conditional[i,k] gives a separate branch's review need in that regime.
    Assumes the branch outcome and the observation are independent given k.
    Each row of 'predictions' is a case, each column a possible observation.
    """
    p, l, b = (np.asarray(x, dtype=float) for x in (prior, likelihood, conditional))
    if (p.ndim != 1 or l.ndim != 2 or b.ndim != 2 or
            len(p) != l.shape[1] or len(p) != b.shape[1] or
            not all(np.all((x >= 0) & (x <= 1)) for x in (p, l, b)) or
            not np.isclose(p.sum(), 1.) or not np.allclose(l.sum(axis=0), 1.)):
        raise ValueError("Invalid conditional model")
    joint = l * p
    probability = joint.sum(axis=1)
    if np.any(probability == 0):
        raise ValueError("Omit impossible observations before conditioning")
    posterior = joint / probability[:, None]
    return probability, posterior, b @ p, b @ posterior.T


def invoice_example():
    # z=1 denotes a shared renderer family sensitive to font width.
    prior = np.array([.8, .2])
    clipping = np.array([.05, .90])
    other = np.array([.10, .80])
    # The second row is an unrelated control. Its probability is invariant.
    py, post, before, after = forecast(prior, [1-clipping, clipping],
                                       [other, [.24, .24]])
    normal_cost, urgent_cost = 10., 4.
    # A standard review path incurs delay cost only when early help is needed.
    # An expedited slot always costs 4 units. Both paths still verify locally.
    before_risk = np.minimum(normal_cost*before, urgent_cost)
    after_risk = np.minimum(normal_cost*after, urgent_cost) @ py
    # Independently verify by summing over eight possible worlds.
    worlds = list(itertools.product([0, 1], repeat=3))
    p = [prior[z] * (clipping[z] if e else 1-clipping[z])
         * (other[z] if y else 1-other[z]) for z, e, y in worlds]
    losses = [[[normal_cost*y, urgent_cost]] for _, _, y in worlds]
    observed = [[e] for _, e, _ in worlds]
    np.testing.assert_allclose(risk(p, losses, observed), before_risk[0])
    np.testing.assert_allclose(risk(p, losses, observed, [0]), after_risk[0])
    np.testing.assert_allclose(value(p, losses, observed, [0]),
                               before_risk[0] - after_risk[0])
    return {
        "prior_chance_sensitive": prior[1],
        "chance_clipped": py[1],
        "posterior_sensitive_if_clipped": post[1, 1],
        "posterior_sensitive_if_intact": post[0, 1],
        "prior_need": before[0], "need_if_clipped": after[0, 1],
        "need_if_intact": after[0, 0], "control": after[1].tolist(),
        "prior_risk": before_risk[0], "risk_with_observation": after_risk[0],
        "value": before_risk[0] - after_risk[0],
    }


if __name__ == "__main__":
    print(json.dumps(invoice_example(), indent=2))
