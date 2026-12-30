# Field calculus reference

This directory contains a minimal executable calculus for propagating a repair
perturbation through a typed binary execution field. It is intentionally a
reference model, not a claim that static graph propagation proves kernel
correctness.

## Core objects

An `ExecutionField` contains typed nodes and directed edges. Nodes represent
control, data, memory, synchronization, privilege, protocol, or observable
regions. Edges carry a relation, a gain, and a certainty. A `Perturbation` is a
local change such as `guard tightened`, `allocation size changed`, or `lock
ordering changed`.

For an edge $e=(u,v)$ with gain $g_e$ and certainty $c_e$, a path
$p=(v_0,\ldots,v_n)$ receives

$$
M(p)=M_0\prod_{e\in p}g_e,
\qquad
C(p)=C_0\prod_{e\in p}c_e.
$$

The implementation retains the strongest impact per node and prunes paths
below a configurable magnitude cutoff. Cycles are bounded by a depth limit.
This is a practical approximation to a fixed-point calculation; the bound is
explicit so the result never masquerades as an exhaustive proof.

## Running it

```bash
cd hyperscale
python3 -m unittest -v test_field_calculus.py
```

## Next research steps

1. Populate nodes and edges from ELF symbols, DWARF mappings, CFG/SSA data, and
   sanitizer traces.
2. Replace scalar gain with interval or distribution-valued transfer functions.
3. Add schedule and allocator-state dimensions for concurrency and lifetime.
4. Compare predicted impacts with fresh execution traces and calibrate edge
   certainty from residual error.
5. Use the impact frontier to select the next regression test by expected
   information gain.

The important invariant is that every propagated impact retains its path,
confidence, and source explanation. A model may prioritize an experiment, but
only independently replayed evidence can approve a repair.
