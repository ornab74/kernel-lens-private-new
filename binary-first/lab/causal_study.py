"""Compare conditional and parallel machine bits on disjoint, longer functions."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import bits
import bitstudy
import bitwriter
import causal
from depth import DepthIndex
import learn
from pixels import OPS, STOP, catalog, require, split, table


def future(previous):
    exclude = set(catalog(4))
    for y, seq in catalog(4).items():
        if len(seq) == 4:
            exclude.update(y.translate(op.response) for op in OPS)
    require(len(exclude) == 616367 and not exclude.intersection(previous), "catalogue changed")
    exclude.update(previous)
    selected = {}
    counter = 0
    while len(selected) < bitstudy.N:
        data = sha256(f"proof-causal-six-v1/{counter}".encode()).digest()
        counter += 1
        seq = tuple(v % 30 for v in data if v < 240)[:6]
        if len(seq) == 6:
            target = table(seq[:3]).translate(table(seq[3:]))
            if target not in exclude:
                selected.setdefault(target, None)
    return list(selected), {"draws": counter, "excluded": len(exclude)}


def overlap(rows):
    n = len(rows["causal"])
    results = {}
    for label, values in rows.items():
        diff = bitstudy.paired(rows["causal"], values)
        joint = Counter(zip(rows["causal"], values, strict=True))
        results[label] = {"causal_only": diff["raw_only"], "other_only": diff["original_only"],
                          "both": joint[True, True], "neither": joint[False, False],
                          "difference": diff["difference"], "interval": diff["interval"]}
        require(joint.total() == n, "row count")
    return results


def run(verify):
    baseline = json.loads((bits.DATA/"bit-score.json").read_bytes())
    model, record = causal.load()
    require(record["code"] == causal.provenance(), "changed causal model")
    parallel, old = bits.load()
    independent, first = learn.load()
    require(baseline["original_weights"] == first["weights_sha256"] and
            baseline["bit_weights"] == old["weights_sha256"], "different models")
    train, held = split()
    require(learn.signature(train) == record["training_sha256"], "different partition")
    previous, _ = bitstudy.six_targets()
    require(baseline["targets"]["six_sha256"] == learn.digest(b"".join(previous)), "changed earlier six")
    require(baseline["targets"]["four_sha256"] == learn.digest(b"".join(held)), "changed earlier four")
    functions, gen = future(previous)
    print("New targets", gen, flush=True)
    require(len(set(functions)) == bitstudy.N and not set(previous) & set(functions), "shared targets")
    stats, rows, known = {}, {}, {}
    index = DepthIndex()
    with TemporaryDirectory() as d:
        program = Path(d)/"filter"
        def check(name, group):
            stats[name], rows[name] = bitstudy.evaluate(program, functions, group, index)
            print("Fresh", name, stats[name]["counts"], flush=True)
        check("causal", causal.rollout(model, functions, prefix_only=True))
        for kind in ("raw", "constrained"):
            check(kind, bitwriter.rollout(parallel, functions, kind, 3, True))
        first_three = np.argmax(learn.predict(independent, functions), axis=2)[:, :3]
        check("original", [bitstudy.prefix(tuple(int(i) for i in row if i != STOP), y)
                           for row, y in zip(first_three, functions, strict=True)])
        for name, group in bitstudy.orders(index, functions):
            if name == "transitions":
                check(name, group)
        for name, targets, db in (("four", list(held), None), ("six", previous, index)):
            proposals = causal.rollout(model, targets, prefix_only=db is not None)
            known[name], _ = bitstudy.evaluate(program, targets, proposals, db)
            print("Diagnostic", name, known[name]["counts"], flush=True)
    paired = overlap(rows)
    print("Causal minus parallel raw", paired["raw"])
    code = ("causal_study.py", "bitstudy.py", "learn.py", "proof.py",
            "backward.py", "depth.py", "raster.py", "results/bit-score.json")
    data = {"observations": stats, "comparisons": paired, "diagnostics": known,
            "primary_pass": paired["raw"]["interval"][0] > 0,
            "fresh": {**gen, "target_sha256": learn.digest(b"".join(functions))},
            "old": baseline["targets"], "weights_sha256": record["weights_sha256"],
            "code": {f: learn.digest((bits.HERE/f).read_bytes()) for f in code}}
    learn.publish(bits.DATA/"causal-score.json", data, verify)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    run(**vars(parser.parse_args()))
