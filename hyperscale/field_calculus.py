"""Rank individual paths or compile a signed linear response model."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from fractions import Fraction
from math import isfinite
from typing import Dict, Iterable, List, Tuple

if __package__:
    from .field_response import LinearField
else:
    from field_response import LinearField


def _check(value, name, upper=None):
    if (type(value) not in (int, float, Fraction)
            or isinstance(value, float) and not isfinite(value)
            or value < 0 or upper is not None and value > upper):
        limits = "nonnegative" if upper is None else f"in [0, {upper}]"
        raise ValueError(f"{name} must be finite and {limits}")


class Layer(str, Enum):
    CONTROL = "control"
    DATA = "data"
    MEMORY = "memory"
    SYNC = "sync"
    PRIVILEGE = "privilege"
    PROTOCOL = "protocol"
    OBSERVABLE = "observable"


@dataclass(frozen=True)
class Perturbation:
    """A local change and its confidence before propagation."""

    source: str
    kind: str
    magnitude: float = 1.0
    confidence: float = 1.0
    explanation: str = ""

    def __post_init__(self):
        _check(self.magnitude, "magnitude")
        _check(self.confidence, "confidence", 1)

    def scaled(self, factor: float, confidence: float) -> "Perturbation":
        _check(factor, "factor")
        _check(confidence, "confidence", 1)
        return Perturbation(
            self.source,
            self.kind,
            self.magnitude * factor,
            self.confidence * confidence,
            self.explanation,
        )


@dataclass(frozen=True)
class Edge:
    target: str
    relation: str
    gain: float = 1.0
    certainty: float = 1.0
    sign: int = 1

    def __post_init__(self):
        _check(self.gain, "gain")
        _check(self.certainty, "certainty", 1)
        if type(self.sign) is not int or self.sign not in (-1, 1):
            raise ValueError("sign must be -1 or 1")


@dataclass
class FieldNode:
    node_id: str
    layer: Layer
    label: str
    edges: List[Edge] = field(default_factory=list)


@dataclass(frozen=True)
class Impact:
    node_id: str
    layer: Layer
    magnitude: float
    confidence: float
    path: Tuple[str, ...]
    explanation: str
    relations: Tuple[str, ...] = ()
    sign: int = 1


def _pareto(paths):
    """Retain each tradeoff once. Prefer shorter, then lexical witnesses."""
    best_confidence = -1
    ordered = sorted(paths, key=lambda p: (
        -p.magnitude, -p.confidence, len(p.path), p.path, p.relations, p.sign
    ))
    for path in ordered:
        if path.confidence > best_confidence:
            yield path
            best_confidence = path.confidence


class ExecutionField:
    """A directed, typed field with bounded perturbation propagation."""

    def __init__(self) -> None:
        self.nodes: Dict[str, FieldNode] = {}

    def add_node(self, node_id: str, layer: Layer, label: str) -> None:
        if node_id in self.nodes:
            raise ValueError(f"duplicate node: {node_id}")
        self.nodes[node_id] = FieldNode(node_id, layer, label)

    def connect(self, source: str, target: str, relation: str,
                gain: float = 1.0, certainty: float = 1.0, *, sign: int = 1) -> None:
        if source not in self.nodes or target not in self.nodes:
            raise KeyError("edges require existing nodes")
        self.nodes[source].edges.append(Edge(target, relation, gain, certainty, sign))

    def linear(self) -> LinearField:
        """Snapshot additive transfers. Certainty is solely a path score."""
        return LinearField(self.nodes, (
            (source, edge.target, edge.sign * edge.gain)
            for source, node in self.nodes.items() for edge in node.edges
        ))

    def propagate(self, seed: Perturbation, max_depth: int = 12,
                  cutoff: float = 1e-3) -> List[Impact]:
        """Return one witness per node, maximizing magnitude then confidence."""
        best = {}
        for impact in self.frontier(seed, max_depth, cutoff):
            best.setdefault(impact.node_id, impact)
        return list(best.values())

    def frontier(self, seed: Perturbation, max_depth: int = 12,
                 cutoff: float = 1e-3) -> List[Impact]:
        """Return nondominated magnitude/confidence pairs over bounded walks.

        Process a whole depth together. A deeper path must never suppress the
        continuation of a shallower path that has more hops left.
        The cutoff applies at every prefix, including the seed.
        """
        if seed.source not in self.nodes:
            raise KeyError(seed.source)
        if type(max_depth) is not int or max_depth < 0:
            raise ValueError("max_depth must be a nonnegative integer")
        _check(cutoff, "cutoff")
        if seed.magnitude < cutoff:
            return []
        source = self.nodes[seed.source]
        reason = f"{seed.kind} ({seed.explanation})" if seed.explanation else seed.kind
        first = Impact(seed.source, source.layer, seed.magnitude, seed.confidence,
                       (seed.source,), f"{reason} propagated to {source.label}")
        kept = {seed.source: [first]}
        active = [first]
        for depth in range(1, max_depth + 1):
            candidates = {}
            for impact in active:
                for edge in self.nodes[impact.node_id].edges:
                    magnitude = impact.magnitude * edge.gain
                    _check(magnitude, "propagated magnitude")
                    if magnitude < cutoff:
                        continue
                    node = self.nodes[edge.target]
                    candidates.setdefault(edge.target, []).append(Impact(
                        edge.target, node.layer, magnitude,
                        impact.confidence * edge.certainty,
                        impact.path + (edge.target,), f"{reason} propagated to {node.label}",
                        impact.relations + (edge.relation,), impact.sign * edge.sign,
                    ))
            active = []
            for target, arrivals in candidates.items():
                kept[target] = list(_pareto(kept.get(target, []) + arrivals))
                active.extend(p for p in kept[target] if len(p.path) == depth + 1)
            if not active:
                break
        return sorted((p for paths in kept.values() for p in paths),
                      key=lambda p: (-p.magnitude, p.node_id, -p.confidence))

    def summarize(self, impacts: Iterable[Impact]) -> Dict[Layer, float]:
        """Aggregate impact energy by semantic layer."""
        totals: Dict[Layer, float] = {layer: 0.0 for layer in Layer}
        for impact in impacts:
            totals[impact.layer] += impact.magnitude * impact.confidence
        return totals
