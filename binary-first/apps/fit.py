"""Fit an exact, effect-coded multi-output regression from full binary responses."""
from hashlib import sha256
from itertools import chain
from struct import pack

import access
import integer
import picture
import policy
import search
from language import FILE, LANGUAGE, choices, name, require


BUILD = {"find": search.build, "sort": integer.build, "http": access.build,
         "png": picture.build, "gate": policy.telemetry}


def sha(x):
    return sha256(x).hexdigest()


def fit(samples):
    """The training design has X'X = 16 I, with X in {-1,1}. Return 2*OLS."""
    inputs = list(samples)
    design = [(1, *(2*v-1 for v in key)) for key in inputs]
    n = len(inputs)
    require(n == 16 and all(sum(x[i]*x[j] for x in design) == n*(i == j)
                            for i in range(6) for j in range(6)), "nonorthogonal design")
    y = [samples[key] for key in inputs]
    weights = []
    for column in zip(*design):
        numerator = [2*sum(sign*b for sign, b in zip(column, values))
                     for values in zip(*y, strict=True)]
        require(all(k % n == 0 for k in numerator), "unrepresentable half-byte coefficient")
        weights.append([k//n for k in numerator])
    for bits, target in samples.items():
        require(predict(weights, bits) == target, "non-additive training response")
    return weights


def predict(weights, bits):
    x = (1, *(v*2-1 for v in bits))
    scores = [sum(a*b for a, b in zip(x, row, strict=True)) for row in zip(*weights, strict=True)]
    require(all(s % 2 == 0 and 0 <= s <= 510 for s in scores), "non-byte prediction")
    return bytes(s//2 for s in scores)


def matrix(weights):
    """Store six vectors of eight signed 16-bit coefficients per output tile."""
    n = len(weights[0])
    require(n % 8 == 0 and len(weights) == 6, "invalid matrix shape")
    return b"".join(pack("<8h", *w[i:i+8]) for i in range(0, n, 8) for w in weights)


def train():
    models, records = {}, {}
    for key in LANGUAGE:
        samples = {b: BUILD[key](b) for b in choices(0)}
        require(len(set(samples.values())) == 16, "repeated training output")
        coeffs = fit(samples)
        raw = matrix(coeffs)
        require(key == "gate" or len(coeffs[0]) == FILE, "bad training image length")
        models[key] = raw
        records[key] = {
            "labels": {name(key, b): sha(v) for b, v in samples.items()},
            "matrix_sha256": sha(raw),
            "size": len(coeffs[0]),
            "coefficients": len(raw)//2,
            "nonzero": sum(v != 0 for v in chain(*coeffs)),
            "variable_offsets": [i for i, col in enumerate(zip(*coeffs[1:])) if any(col)],
        }
    return models, records
