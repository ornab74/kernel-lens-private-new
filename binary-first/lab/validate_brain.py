"""Check the runtime-free neural ELF against the frozen Python implementation."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import bits
import brain
import causal
import learn
from pixels import DOMAIN, require, split
import proof
import raster


def classify(target):
    p = subprocess.run([brain.PROGRAM], input=target, capture_output=True, timeout=12, env={})
    require(not p.stderr, "unexpected generator diagnostics")
    return p.returncode, p.stdout


def run(verify):
    data = brain.PROGRAM.read_bytes()
    require(data == brain.build(), "native file differs from literal reconstruction")
    model, info = causal.load()
    score = json.loads((bits.DATA/"causal-score.json").read_bytes())
    targets = list(split()[1])
    require(score["weights_sha256"] == info["weights_sha256"] and
            score["old"]["four_sha256"] == learn.digest(b"".join(targets)), "wrong cohort")
    for bad in (b"", DOMAIN[:1], DOMAIN[:255], DOMAIN+b"?", DOMAIN*2):
        require(classify(bad) == (1, b""), "input length failure")
    controls = [DOMAIN, DOMAIN[::-1], bytes(2*min(i, 255-i) for i in DOMAIN),
                bytes(256), b"\xff"*256]
    counts, mismatches, batches = Counter(), [], []
    outputs = 0
    with TemporaryDirectory() as tmp:
        app = Path(tmp)/"filter"
        for offset in range(0, len(targets), 256):
            batch = targets[offset:offset+256]
            predictions = causal.rollout(model, batch)
            digest = sha256()
            for i, (y, item) in enumerate(zip(batch, predictions, strict=True), offset):
                expected = (0, causal.accepted(item, y)) if item.status == "exact" else (2, b"")
                status, raw = classify(y)
                if (status, raw) != expected:
                    mismatches.append({"index": i, "expected": expected[0], "native": status,
                                       "expected_file": learn.digest(expected[1]),
                                       "native_file": learn.digest(raw)})
                digest.update(y+str(status).encode()+sha256(raw).digest())
                if status == 2 and not raw:
                    counts["refused"] += 1
                elif status == 0:
                    kind, _, response = raster.lift(raw)
                    require(kind == "scalar" and response == y, "unexpected machine bytes")
                    app.write_bytes(raw)
                    app.chmod(0o700)
                    outputs += proof.verify_process(app, y)
                    counts["executed"] += 1
                else:
                    counts["error"] += 1
            batches.append({"offset": offset, "cases": len(batch), "sha256": digest.hexdigest()})
            if len(batches) % 10 == 0:
                print(offset+len(batch), "neural processes,", dict(counts), flush=True)
        for y, result in zip(controls, causal.rollout(model, controls), strict=True):
            wanted = (0, causal.accepted(result, y)) if result.status == "exact" else (2, b"")
            require(classify(y) == wanted, "different control prediction")
    require(counts.total() == len(targets), "incomplete replay")
    if not mismatches:
        require(counts["executed"] == score["diagnostics"]["four"]["native_runs"],
                "different earlier count")
    record = {"model_bytes": len(data), "entry_bytes": len(brain.machine(brain.constants()[1])),
              "program_sha256": learn.digest(data), "weights_sha256": info["weights_sha256"],
              "tested": len(targets), "native": dict(counts), "different": mismatches,
              "child_output_bytes": outputs, "bad_lengths": 5, "other_controls": len(controls),
              "batches": batches, "code": {name: learn.digest((bits.HERE/name).read_bytes())
              for name in ("brain.py", "BRAIN.md", "validate_brain.py", "proof.py", "raster.py",
                           "causal.py", "results/causal-score.json")}}
    learn.publish(bits.DATA/"brain.json", record, verify)
    print(dict(counts), "mismatches", len(mismatches), "output bytes", outputs)
    require(not mismatches and not counts["error"], "native disagreement retained")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    run(**vars(cli.parse_args()))
