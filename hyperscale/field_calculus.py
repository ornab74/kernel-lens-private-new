"""Typed perturbation propagation for binary execution fields.

This is a small, dependency-free reference implementation.  It is deliberately
conservative: propagation records uncertainty and never turns an inferred edge
into proof.  The graph can later be populated from ELF/CFG/SSA extraction.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Iterable, List, Tuple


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

    def scaled(self, factor: float, confidence: float) -> "Perturbation":
        return Perturbation(
            self.source,
            self.kind,
            self.magnitude * factor,
            min(self.confidence, confidence),
            self.explanation,
        )


@dataclass(frozen=True)
class Edge:
    target: str
    relation: str
    gain: float = 1.0
    certainty: float = 1.0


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


class ExecutionField:
    """A directed, typed field with bounded perturbation propagation."""

    def __init__(self) -> None:
        self.nodes: Dict[str, FieldNode] = {}

    def add_node(self, node_id: str, layer: Layer, label: str) -> None:
        if node_id in self.nodes:
            raise ValueError(f"duplicate node: {node_id}")
        self.nodes[node_id] = FieldNode(node_id, layer, label)

    def connect(self, source: str, target: str, relation: str,
                gain: float = 1.0, certainty: float = 1.0) -> None:
        if source not in self.nodes or target not in self.nodes:
            raise KeyError("edges require existing nodes")
        if gain < 0 or certainty < 0 or certainty > 1:
            raise ValueError("gain must be non-negative and certainty in [0,1]")
        self.nodes[source].edges.append(Edge(target, relation, gain, certainty))

    def propagate(self, seed: Perturbation, max_depth: int = 12,
                  cutoff: float = 1e-3) -> List[Impact]:
        """Propagate a perturbation, retaining path and epistemic confidence.

        A node is revisited when a stronger impact arrives.  Cycles are bounded
        by ``max_depth`` and low-energy paths are pruned by ``cutoff``.
        """
        if seed.source not in self.nodes:
            raise KeyError(seed.source)
        best: Dict[str, Impact] = {}
        work: List[Tuple[str, float, float, Tuple[str, ...], int]] = [
            (seed.source, seed.magnitude, seed.confidence, (seed.source,), 0)
        ]
        while work:
            node_id, magnitude, confidence, path, depth = work.pop(0)
            if magnitude < cutoff or depth > max_depth:
                continue
            node = self.nodes[node_id]
            current = best.get(node_id)
            if current and current.magnitude >= magnitude and current.confidence >= confidence:
                continue
            best[node_id] = Impact(
                node_id, node.layer, magnitude, confidence, path,
                f"{seed.kind} propagated to {node.label}"
            )
            for edge in node.edges:
                work.append((
                    edge.target,
                    magnitude * edge.gain,
                    confidence * edge.certainty,
                    path + (edge.target,),
                    depth + 1,
                ))
        return sorted(best.values(), key=lambda x: (-x.magnitude, x.node_id))

    def summarize(self, impacts: Iterable[Impact]) -> Dict[Layer, float]:
        """Aggregate impact energy by semantic layer."""
        totals: Dict[Layer, float] = {layer: 0.0 for layer in Layer}
        for impact in impacts:
            totals[impact.layer] += impact.magnitude * impact.confidence
        return totals
