"""Exact signed linear response and its transpose, using only the standard library."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from heapq import heapify, heappop, heappush
from math import isfinite
from typing import Iterable, Mapping, Union


Scalar = Union[int, float, Fraction]
Inputs = Mapping[str, Scalar]
Vector = dict[str, Fraction]
Link = tuple[str, str]
ZERO = Fraction(0)


def _rational(value: Scalar) -> Fraction:
    if type(value) is float and isfinite(value):
        return Fraction(str(value))
    if type(value) in (int, Fraction):
        return Fraction(value)
    raise ValueError("expected a finite int, float or Fraction")


class FeedbackError(ValueError):
    """Absolute convergence of the signed transfer model could not be certified."""


@dataclass(frozen=True)
class Observation:
    """One scalar output, its source contributions and signed factor effects."""

    value: Fraction
    sensitivity: Vector
    contributions: Vector
    effects: Vector

    @property
    def radius(self) -> Fraction:
        return sum(map(abs, self.effects.values()), ZERO)

    @property
    def interval(self) -> tuple[Fraction, Fraction]:
        return self.value - self.radius, self.value + self.radius

    def rank(self, costs: Inputs | None = None) -> list[tuple[str, Fraction]]:
        """Rank perfect measurements by output radius removed per unit cost."""
        if costs is not None and costs.keys() != self.effects.keys():
            raise ValueError("supply exactly one cost per uncertainty factor")
        scores = []
        for name, effect in self.effects.items():
            cost = _rational(costs[name]) if costs is not None else 1
            if cost <= 0:
                raise ValueError("measurement costs must be positive")
            if effect:
                scores.append((name, abs(effect) / cost))
        return sorted(scores, key=lambda item: (-item[1], item[0]))


@dataclass(frozen=True)
class Change:
    """Finite and first-order node changes, plus an exact output decomposition."""

    delta: Vector
    first_order: Vector
    output_delta: Fraction
    first_order_output: Fraction
    by_source: Vector
    by_link: dict[Link, Fraction]


def _dot(weights, values):
    return sum((weight * values[v] for v, weight in weights.items()), ZERO)


@dataclass(frozen=True)
class _Pivot:
    node: str
    scale: Fraction
    parents: Vector
    children: Vector


def _factor(nodes, gains):
    """Eliminate each node once, carrying a nonnegative envelope in parallel.

    For a walk through pivot v, all repeats of the loop at v sum to
    1 / (1 - loop). The second channel bounds absolute walk weights, including
    paths whose signed sum cancels. This certificate needs no numerical epsilon.
    """
    incoming = {v: set() for v in nodes}
    outgoing = {v: {} for v in nodes}
    for (src, dst), gain in gains.items():
        incoming[dst].add(src)
        outgoing[src][dst] = (gain, abs(gain))

    # Prefer sources and sinks, then pivots with few possible new links.
    def cost(v):
        loop = int(v in incoming[v])
        return (len(incoming[v]) - loop) * (len(outgoing[v]) - loop)

    queue = [(cost(v), v) for v in nodes]
    heapify(queue)
    while queue:
        size, v = heappop(queue)
        if v not in incoming or size != cost(v):
            continue
        children = outgoing.pop(v)
        loop, bound = children.pop(v, (ZERO, ZERO))
        if bound >= 1:
            raise FeedbackError(f"cannot certify summable feedback at {v!r} (bound >= 1)")
        scale = 1 / (1 - loop)
        limit = 1 / (1 - bound)
        parents = {u: outgoing[u].pop(v) for u in incoming.pop(v) if u != v}
        for w in children:
            incoming[w].remove(v)
        for u, (a, a_max) in parents.items():
            for w, (b, b_max) in children.items():
                c, c_max = outgoing[u].get(w, (ZERO, ZERO))
                outgoing[u][w] = (c + a * scale * b, c_max + a_max * limit * b_max)
                incoming[w].add(u)
        for neighbor in parents.keys() | children.keys():
            heappush(queue, (cost(neighbor), neighbor))
        yield _Pivot(v, scale, {k: a for k, (a, _) in parents.items() if a},
                     {k: a for k, (a, _) in children.items() if a})


class LinearField:
    """A snapshot of additive coefficients A[dst, src] for x = b + A x."""

    def __init__(self, nodes: Iterable[str], links: Iterable[tuple[str, str, Scalar]]):
        self.nodes = tuple(sorted(nodes))
        self._keys = frozenset(self.nodes)
        if len(self.nodes) != len(self._keys):
            raise ValueError("duplicate node")
        totals = {}
        for src, dst, weight in links:
            if src not in self._keys or dst not in self._keys:
                raise KeyError((src, dst))
            key = (src, dst)
            totals[key] = totals.get(key, ZERO) + _rational(weight)
        self._gains = {k: v for k, v in totals.items() if v}
        self._steps = tuple(_factor(self.nodes, self._gains))

    def _vector(self, values: Inputs) -> Vector:
        for v in values:
            if v not in self._keys:
                raise KeyError(v)
        return {v: _rational(value) for v, value in values.items()}

    def _apply(self, values: Inputs, transpose: bool) -> Vector:
        x = dict.fromkeys(self.nodes, ZERO)
        x.update(self._vector(values))
        for step in self._steps:
            x[step.node] *= step.scale
            targets = step.parents if transpose else step.children
            for v, weight in targets.items():
                x[v] += weight * x[step.node]
        for step in reversed(self._steps):
            sources = step.children if transpose else step.parents
            if sources:
                x[step.node] += step.scale * sum(a * x[u] for u, a in sources.items())
        return x

    def solve(self, seeds: Inputs) -> Vector:
        """Return the signed sum of all walks from simultaneous source changes."""
        return self._apply(seeds, False)

    def adjoint(self, objective: Inputs) -> Vector:
        """Return the derivative of the weighted output with respect to every seed."""
        return self._apply(objective, True)

    def observe(self, seeds: Inputs, objective: Inputs, *,
                factors: Mapping[str, Inputs] | None = None) -> Observation:
        """Project a box of source perturbations through one adjoint solve.

        A factor shifts all its listed nodes together. Distinct factors can
        range independently from -1 to +1. Coefficients remain fixed.
        """
        sensitivity = self.adjoint(objective)
        contributions = {v: sensitivity[v] * b for v, b in self._vector(seeds).items()}
        effects = {name: _dot(self._vector(direction), sensitivity)
                   for name, direction in (factors or {}).items()}
        return Observation(sum(contributions.values(), ZERO), sensitivity, contributions, effects)

    def compare(self, updated: LinearField, before: Inputs, after: Inputs,
                objective: Inputs) -> Change:
        """Propagate a simultaneous input and coefficient change on aligned nodes.

        The finite response uses the updated graph to transport the local
        change db + dA x_old. The first-order estimate uses the old graph.
        """
        if self.nodes != updated.nodes:
            raise ValueError("align node identities before comparing fields")
        old, new = self._vector(before), self._vector(after)
        x = self.solve(old)
        weights = self._vector(objective)
        adjoint = updated.adjoint(weights)
        local = {v: new.get(v, ZERO) - old.get(v, ZERO) for v in sorted(old.keys() | new.keys())}
        by_source = {v: adjoint[v] * d for v, d in local.items() if d}
        by_link = {}
        for link in sorted(self._gains.keys() | updated._gains.keys()):
            d = updated._gains.get(link, ZERO) - self._gains.get(link, ZERO)
            if d:
                u, v = link
                impulse = d * x[u]
                local[v] = local.get(v, ZERO) + impulse
                by_link[link] = adjoint[v] * impulse
        delta = updated.solve(local)
        first = self.solve(local)
        return Change(delta, first, _dot(weights, delta), _dot(weights, first),
                      by_source, by_link)
