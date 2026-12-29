"""Conditional generation of a new legal total for the local invoice example.

This module only sees old invoice measurements, profile descriptions and
previous digit compositions. No rendering, revised build or regression verdict
is needed for a draw. All randomness is explicit.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import re

import numpy as np

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "inputs"
TEMPLATE = re.compile(r"\$[1-9],[0-9]{3}\.[0-9]{2}")
ORDER = (5, 0, 1, 2, 3, 4)  # last cent, leading dollar digit, four other digits
DOMAINS = (np.arange(1, 10),) + (np.arange(10),) * 5
FEATURES = (0, 3)
RIDGE = 0.1


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def digits(amount):
    if not isinstance(amount, str) or TEMPLATE.fullmatch(amount) is None:
        raise ValueError("Expected one invoice total of the form $d,ddd.dd")
    return tuple(int(ch) for ch in amount if ch.isdigit())


def amount_from(seq):
    if len(seq) != 6 or any(not isinstance(d, (int, np.integer)) or
                            isinstance(d, bool) or d not in DOMAINS[i] for i, d in enumerate(seq)):
        raise ValueError("Expected six valid digits")
    s = "".join(map(str, seq))
    return f"${s[0]},{s[1:4]}.{s[4:]}"


def bag(amount):
    return "".join(map(str, sorted(digits(amount))))


def design(amounts):
    rows = []
    for a in amounts:
        seq = digits(a)
        rows.append(np.r_[np.bincount(seq, minlength=10), np.eye(10)[seq[-1]]])
    return np.stack(rows)


def check_target(value):
    a = np.asarray(value, float)
    if a.shape != (2,) or not np.isfinite(a).all() or not (0 < a[0] < 200 and 0 < a[1] < 8000):
        raise ValueError("Target must be a right edge and positive ink mass")
    return a


def hit(value, target):
    delta = np.abs(check_target(value) - check_target(target))
    return bool(delta[0] <= 1 and delta[1] <= 0.02 * target[1])


def training_data():
    meta = load(INPUT / "archive.json")
    pairs = np.load(INPUT / "fit.npy", allow_pickle=False)[:, :, FEATURES]
    if pairs.shape != (24, 36, 2) or not np.isfinite(pairs).all():
        raise ValueError("Invalid training observations")
    return meta, pairs, set(load(INPUT / "seen_bags.json"))


def old_data():
    meta, pairs, prior = training_data()
    goals = np.load(INPUT / "requests.npy", allow_pickle=False)[:, :, FEATURES]
    if goals.shape != (24, 12, 2) or not np.isfinite(goals).all():
        raise ValueError("Invalid target observations")
    return meta, pairs, goals, prior


@dataclass
class InvoiceModel:
    intercept: np.ndarray
    by_position: np.ndarray
    noise: np.ndarray

    def predict(self, amount):
        return self.intercept + self.by_position[np.arange(6), digits(amount)].sum(axis=0)

    def condition(self, target):
        """Approximate marginalization of as yet unfilled digit positions."""
        target = check_target(target)
        # Use measurement tolerances as a soft generation scale, not as a verdict.
        uncertainty = self.noise + np.diag([.5**2, (.01 * target[1])**2])
        suffix_mean = np.zeros(2)
        params = []
        for pos in reversed(ORDER):
            options = self.by_position[pos, DOMAINS[pos]]
            # This precision only concerns the OTHER slots remaining after pos.
            params.append((pos, options, suffix_mean.copy(), np.linalg.inv(uncertainty)))
            mean = options.mean(axis=0)
            suffix_mean = suffix_mean + mean
            diff = options - mean
            uncertainty = uncertainty + diff.T @ diff / len(options)
        return Sampler(target - self.intercept, tuple(reversed(params)))


def fit(amounts, observations):
    """Ridge regression for a single fixed font and size, with an unpenalized offset."""
    y = np.asarray(observations, float)
    if y.shape != (len(amounts), 2) or len(amounts) < 2 or not np.isfinite(y).all():
        raise ValueError("Expected one measured pair per amount")
    x = design(amounts)
    xc = x - x.mean(axis=0)
    yc = y - y.mean(axis=0)
    f = np.linalg.solve(xc.T @ xc + RIDGE * np.eye(x.shape[1]), xc.T)
    b = f @ yc
    offset = y.mean(axis=0) - x.mean(axis=0) @ b
    # Ridge leave-one-out errors on the 36 labeled training rows only.
    leverage = 1 / len(y) + (xc * f.T).sum(axis=1)
    loo = (yc - xc @ b) / (1 - leverage[:, None])
    noise = loo.T @ loo / len(y)
    effects = np.tile(b[:10], (6, 1, 1))
    effects[-1] += b[10:]
    return InvoiceModel(offset, effects, noise)


@dataclass
class Sampler:
    remaining: np.ndarray
    steps: tuple

    def draw(self, rng, trace=False):
        gap = self.remaining.copy()
        seq = [None] * 6
        record = []
        for pos, options, later, precision in self.steps:
            r = gap - later - options
            logs = -.5 * ((r @ precision) * r).sum(axis=1)
            weights = np.exp(logs - logs.max())
            probs = weights / weights.sum()
            k = int(rng.choice(len(options), p=probs))
            seq[pos] = int(DOMAINS[pos][k])
            gap -= options[k]
            if trace:
                record.append(dict(slot=pos + 1, chosen=seq[pos],
                                   partial="".join(str(z) if z is not None else "_" for z in seq),
                                   options=DOMAINS[pos].tolist(), probabilities=probs.tolist()))
        return amount_from(seq), record


class Uniform:
    def draw(self, rng, trace=False):
        if trace:
            raise ValueError("Digit probability traces are only stored for the model")
        return amount_from([int(rng.choice(dom)) for dom in DOMAINS]), []


def fresh(sampler, rng, seen, trace=False, cap=128):
    """Reject previous six-digit multisets before any actual layout work."""
    for index in range(1, cap + 1):
        amount, log = sampler.draw(rng, trace)
        if bag(amount) not in seen:
            return amount, index, log
    raise RuntimeError("No fresh proposal in the digital draw budget")


def seed(profile, request, replicate=0):
    return np.random.default_rng([512, profile, request, replicate])


def propose(model, sampler, target, rng, seen, limit=16, trace=False):
    """First fresh draw that meets the model estimate, or an explicit abstention.

    'limit' counts fresh amounts. No reference or candidate is rendered here.
    """
    if not isinstance(limit, int) or limit < 1:
        raise ValueError("Expected a positive draw budget")
    attempts = []
    for _ in range(limit):
        a, count, tokens = fresh(sampler, rng, seen, trace=trace)
        estimate = model.predict(a)
        ok = hit(estimate, target)
        attempts.append(dict(amount=a, draws=count, predicted=estimate.tolist(),
                             estimate_in_band=ok, digits=tokens))
        if ok:
            break
    return attempts
