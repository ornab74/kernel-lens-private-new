"""Compare exact predicted changes with two builds of a small C filter."""

from __future__ import annotations

import json
import math
import subprocess
import tempfile
from hashlib import sha256
from pathlib import Path

if __package__:
    from .field_calculus import ExecutionField, Layer
else:
    from field_calculus import ExecutionField, Layer


SOURCE = Path(__file__).with_name("field_filter.c").resolve()
TOLERANCE = 1e-12


def model(revised):
    field = ExecutionField()
    field.add_node("left", Layer.DATA, "left channel")
    field.add_node("right", Layer.DATA, "right channel")
    field.add_node("out", Layer.OBSERVABLE, "difference")
    field.connect("right", "left", "feedback", 0.5 if revised else 0.25)
    field.connect("left", "right", "feedback", 0.25 if revised else 0.5,
                  sign=-1 if revised else 1)
    field.connect("left", "out", "add")
    field.connect("right", "out", "subtract", sign=-1)
    return field.linear()


def _run(binary, flags):
    subprocess.run(["cc", "-std=c11", "-O2", *flags, str(SOURCE), "-o", str(binary)],
                   check=True, timeout=30)
    digest = sha256(binary.read_bytes()).hexdigest()
    output = subprocess.check_output([str(binary)], text=True, timeout=30)
    rows = {}
    for line in output.splitlines():
        u, v, raw, clipped = line.split()
        key = int(u), int(v)
        values = float.fromhex(raw), float.fromhex(clipped)
        if key in rows or not all(map(math.isfinite, values)):
            raise ValueError("duplicate or nonfinite filter output")
        rows[key] = values
    return digest, rows


def verify():
    # Freeze the two basis responses before either executable runs.
    old, new = model(False), model(True)
    objective = {"out": 1}
    baseline = old.adjoint(objective)
    basis = [old.compare(new, {node: 1}, {node: 1}, objective)
             for node in ("left", "right")]
    with tempfile.TemporaryDirectory(dir=SOURCE.parent, prefix=".field-") as tmp:
        first, before = _run(Path(tmp) / "original", [])
        second, after = _run(Path(tmp) / "revised", ["-DREVISED"])
    if first == second or before.keys() != after.keys() or len(before) != 10_000:
        raise ValueError("expected two distinct builds and 10,000 paired inputs")

    def clip(value):
        return min(32, max(-32, value))

    worst_raw = worst_clipped = 0.0
    first_order_error = 0.0
    missed_clipping = 0
    for (u, v), (a, clipped_a) in before.items():
        if not (-50 <= u < 50 and -50 <= v < 50):
            raise ValueError("unexpected input")
        b, clipped_b = after[u, v]
        start = u * baseline["left"] + v * baseline["right"]
        delta = u * basis[0].output_delta + v * basis[1].output_delta
        approx = u * basis[0].first_order_output + v * basis[1].first_order_output
        end = start + delta
        worst_raw = max(worst_raw, abs(a - float(start)), abs(b - float(end)),
                        abs((b - a) - float(delta)))
        worst_clipped = max(worst_clipped, abs(clipped_a - float(clip(start))),
                            abs(clipped_b - float(clip(end))),
                            abs((clipped_b - clipped_a) - float(clip(end) - clip(start))))
        first_order_error += abs((b - a) - float(approx))
        missed_clipping += abs((clipped_b - clipped_a) - float(delta)) > TOLERANCE
    if max(worst_raw, worst_clipped) > TOLERANCE or not missed_clipping:
        raise ArithmeticError("prediction or clipping control failed")
    return {
        "original_sha256": first, "revised_sha256": second,
        "paired_inputs": len(before), "absolute_tolerance": TOLERANCE,
        "max_raw_error": worst_raw, "max_clipped_error": worst_clipped,
        "first_order_delta_mae": first_order_error / len(before),
        "mismatches_if_clipping_omitted": missed_clipping,
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
