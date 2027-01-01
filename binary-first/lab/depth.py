"""Frozen four-step priority model, new five-step functions, shared backward search."""

import argparse
from hashlib import sha256
from pathlib import Path
from statistics import mean
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from backward import changes, index, members
import learn
from pixels import DOMAIN, catalog, cost, native, require, table
from raster import SLOT, header, stub
from reason import describe


CASES = 4096
ORDERS = ("short", "transitions", "neural")


def targets():
    seen = catalog(4)
    selected = {}
    counter = 0
    while len(selected) < CASES:
        buf = sha256(f"proof-depth-v1/{counter}".encode()).digest()
        counter += 1
        seq = tuple(x % 30 for x in buf if x < 240)[:5]
        if len(seq) < 5:
            continue
        y = table(seq[:2]).translate(table(seq[2:]))
        if y not in seen:
            selected.setdefault(y, None)
    return list(selected), counter


class DepthIndex:
    def __init__(self):
        self.left = index()
        self.counts = [sum(1 for _ in changes(v)) for v in self.left.curves]
        self.suffix = sorted(catalog(3), key=lambda y: cost(catalog(3)[y]))
        self.code = [catalog(3)[y] for y in self.suffix]
        self.domain = (1 << len(self.suffix))-1
        self.ranges = [0]*256
        self.match = [[0]*256 for _ in range(256)]
        for k, values in enumerate(self.suffix):
            bit = 1 << k
            for y in set(values):
                self.ranges[y] |= bit
            for x, y in enumerate(values):
                self.match[x][y] |= bit

    def options(self, response, scores):
        left, right = self.left.all, self.domain
        for i in changes(response):
            left &= self.left.varies[i]
        for b in set(response):
            right &= self.ranges[b]
        short = list(members(left))
        a, b = scores[:2].tolist()

        def priority(i):
            first, second = (self.left.code[i]+(30, 30))[:2]
            return -(a[first]+b[second])

        return {"short": short, "transitions": sorted(short, key=self.counts.__getitem__),
                "neural": sorted(short, key=priority)}, right

    def solve(self, target, order, compatible):
        checks = 0
        for p in order:
            prefix = self.left.curves[p]
            right = compatible
            while right:
                n = (right & -right).bit_length()-1
                attempt = prefix.translate(self.suffix[n])
                checks += 1
                if attempt == target:
                    return self.left.code[p]+self.code[n], checks
                witness = next(x for x, (a, b) in enumerate(zip(attempt, target)) if a != b)
                right &= self.match[prefix[witness]][target[witness]]
        raise ValueError("No solution for a reachable five-fragment target")


def emit(sequence, target):
    require(len(sequence) == 5 and table(sequence[:2]).translate(table(sequence[2:])) == target,
            "invalid five-fragment completion")
    body = b"\x89\xf8"+native(sequence[:2])+native(sequence[2:])+b"\xc3"
    return header(SLOT+len(body))+stub()+body


def comparison(learned, other):
    differences = np.subtract(other, learned)
    rng = np.random.Generator(np.random.PCG64(30230))
    draws = np.concatenate([differences[rng.integers(0, CASES, (100, CASES))].mean(axis=1)
                            for _ in range(100)])
    return {"neural_wins": int((differences > 0).sum()), "ties": int((differences == 0).sum()),
            "neural_losses": int((differences < 0).sum()),
            "mean_reduction": float(np.mean(differences)),
            "mean_ratio": mean(other)/mean(learned),
            "paired_interval": np.sort(draws)[[249, 9749]].tolist()}


def run(verify):
    params, frozen = learn.load()
    require(frozen["weights_sha256"] == "77e9f7dea049d51613311c283b81f692845e7ea0f75d5e44b55297fa7d47a800",
            "different decoder")
    functions, draws = targets()
    scores = learn.predict(params, functions)
    db = DepthIndex()
    counts = {k: [] for k in ORDERS}
    digests = sha256()
    checked = 0
    with TemporaryDirectory() as d:
        path = Path(d)/"five"
        for i, y in enumerate(functions):
            orders, mask = db.options(y, scores[i])
            for policy in ORDERS:
                answer, attempts = db.solve(y, orders[policy], mask)
                counts[policy].append(attempts)
                result = emit(answer, y)
                if policy == "neural":
                    path.write_bytes(result)
                    path.chmod(0o700)
                    data = DOMAIN*32+bytes(reversed(DOMAIN[:1+i % 255]))
                    child = subprocess.run([path], capture_output=True, input=data, timeout=10)
                    require(child.returncode == 0 and not child.stderr and child.stdout == data.translate(y),
                            f"wrong native result for {i}")
                    checked += len(data)
                    digests.update(sha256(result).digest()+sha256(child.stdout).digest())
            if (i+1) % 512 == 0:
                print(i+1, "length-five functions", flush=True)
    summary = {"strategies": {k: describe(rows) for k, rows in counts.items()},
               "paired": {k: comparison(counts["neural"], counts[k]) for k in ORDERS[:-1]},
               "functions": len(functions), "draws": draws, "outputs_checked": checked,
               "prefix_count": len(db.left.code), "suffix_count": len(db.code),
               "all_neural_means_lower": all(mean(counts["neural"]) < mean(counts[k]) for k in ORDERS[:-1])}
    report = {"summary": summary, "completed_proposals": counts, "image_output_digest": digests.hexdigest(),
              "model_sha256": frozen["weights_sha256"], "targets_sha256": learn.digest(b"".join(functions)),
              "sources": {f: learn.digest((Path(__file__).parent/f).read_bytes()) for f in
                          ("DEPTH.md", "depth.py", "backward.py", "reason.py", "learn.py", "pixels.py",
                           "raster.py")}}
    learn.publish(learn.DATA/"depth.json", report, verify)
    print(summary)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    run(**vars(cli.parse_args()))
