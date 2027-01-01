"""Evaluate backward completion and library identification without changing the neural score."""

import argparse
from collections import Counter
from hashlib import sha256
from statistics import mean, median

import numpy as np

from backward import index, substitute
from learn import DATA, load, predict, publish, top, candidates
from pixels import STEPS, catalog, native, require, split, table


def describe(arr):
    return {"mean": round(mean(arr), 6), "median": median(arr),
            "p95": sorted(arr)[(95*len(arr)+99)//100-1], "worst": max(arr)}


def compare(test, logits):
    db = index()
    totals = {"short_first": [], "neural_order": []}
    evidence = sha256()
    for i, target in enumerate(test):
        for k, scores in zip(totals, (None, logits[i])):
            seq, tried, evaluated = db.solve(target, scores)
            require(seq is not None and table(seq) == target, "missed reachable behavior")
            evidence.update(target+native(seq))
            totals[k].append((tried, evaluated))
    return {"responses": len(test), "choice_sha256": evidence.hexdigest(),
            "index_size": len(db.curves), "order": {
                k: {"prefixes": describe([v[0] for v in t]), "proposals": describe([v[1] for v in t])}
                for k, t in totals.items()}}


def repair(test, logits):
    totals = Counter()
    for start in range(0, len(test), 256):
        guesses = top(logits[start:start+256], 1)
        for y, ids in zip(test[start:start+256], guesses):
            seq, = candidates(ids)
            if table(seq) == y:
                totals["first_guess"] += 1
            elif substitute(seq, y) is not None:
                totals["repaired_with_one_substitution"] += 1
            else:
                totals["miss"] += 1
    return dict(totals)


class Probe:
    """Greedy point queries inside a known finite library. All responses remain available."""

    def __init__(self):
        self.curves = np.frombuffer(b"".join(catalog(STEPS)), np.uint8).reshape(-1, 256)
        self.begin = self.next(self.curves)

    @staticmethod
    def next(obs):
        sizes = []
        for column in obs.T:
            counts = np.bincount(column, minlength=256)
            sizes.append(counts@counts)
        return int(np.argmin(sizes))

    def identify(self, target, order=None):
        obs = self.curves
        for i in range(256):
            pos = order[i] if order is not None else (self.next(obs) if i else self.begin)
            obs = obs[obs[:, pos] == target[pos]]
            if len(obs) == 1:
                require(obs[0].tobytes() == target, "probe ambiguity")
                return i+1
        raise ValueError("unknown function")


def probes(test):
    selected = sorted(test, key=lambda r: sha256(r).digest())[:64]
    data = Probe()
    orders = {"adaptive": None,
              "even": sorted(range(256), key=lambda x: f"{x:08b}"[::-1]),
              "sequential": list(range(256))}
    return {"first_greedy_pixel": data.begin, "cases": len(selected),
            "library": len(data.curves),
            "probes": {name: describe([data.identify(t, order) for t in selected])
                       for name, order in orders.items()}}


def run(verify):
    params, info = load()
    test = list(split()[1])
    scores = predict(params, test)
    result = {"weights_sha256": info["weights_sha256"],
              "backward": compare(test, scores), "repair": repair(test, scores),
              "queries": probes(test)}
    publish(DATA/"backward.json", result, verify)
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    run(**vars(parser.parse_args()))
