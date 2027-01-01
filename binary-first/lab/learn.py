"""Learn a distribution over native codewords from the 256 responses of a pixel function."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import time

import numpy as np

import pixels
from pixels import OPS, STEPS, STOP, native, require, split, table


HERE = Path(__file__).resolve().parent
DATA = HERE/"results"
SEED = 280712
EPOCHS, BATCH = 45, 512
WIDTHS = (512, 192, 192, STEPS*(STOP+1))
KT = (1, 16, 64)


def digest(raw):
    return sha256(raw).hexdigest()


def publish(path, value, verify=False):
    raw = value if isinstance(value, bytes) else (json.dumps(value, sort_keys=True, indent=2)+"\n").encode()
    if verify or path.exists():
        require(path.read_bytes() == raw, "mismatched artifact "+str(path))
    else:
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as out:
            out.write(raw)


def signature(dataset):
    h = sha256()
    for y, ops in dataset.items():
        h.update(y+bytes(ops).ljust(STEPS, bytes([STOP])))
    return h.hexdigest()


def registration(train):
    return {"schema": 1, "seed": SEED, "epochs": EPOCHS, "batch": BATCH, "widths": list(WIDTHS),
            "beam": list(KT), "training_functions": len(train), "training_digest": signature(train),
            "alphabet": [op.code.hex() for op in OPS]+[""],
            "code": {p.name: digest(p.read_bytes()) for p in
                     (Path(__file__), Path(pixels.__file__), HERE/"PLAN.md")}}


def features(curves):
    values = np.frombuffer(b"".join(curves), dtype=np.uint8).reshape(-1, 256).astype(np.float32)
    # The derivative identifies saturation, direction, quantization steps and transitions.
    delta = np.diff(values, axis=1, prepend=values[:, :1])
    return np.column_stack([(values-127.5)/127.5, np.sign(delta)*np.sqrt(abs(delta))*.5])


def targets(rows):
    return np.array([list(seq)+[STOP]*(STEPS-len(seq)) for seq in rows], dtype=np.int32)


def init(rng):
    params = []
    for a, b in zip(WIDTHS, WIDTHS[1:]):
        params.extend([(rng.standard_normal((a, b))*(2/a)**.5).astype(np.float32),
                       np.zeros(b, np.float32)])
    return params


def train_model(dataset):
    rng = np.random.Generator(np.random.PCG64(SEED))
    x = features(dataset)
    y = targets(dataset.values())
    params = init(rng)
    first, second = [[np.zeros_like(p) for p in params] for _ in range(2)]
    stats, update = [], 0
    for epoch in range(EPOCHS):
        order = rng.permutation(len(x))
        lr = .00018+.00162*(.5+.5*np.cos(np.pi*epoch/(EPOCHS-1)))
        nll = correct = 0.
        for start in range(0, len(x), BATCH):
            idx = order[start:start+BATCH]
            labels = y[idx].ravel()
            w, b, v, c, u, d = params
            first_layer = np.maximum(x[idx]@w+b, 0)
            second_layer = np.maximum(first_layer@v+c, 0)
            logits = (second_layer@u+d).reshape(-1, STOP+1)
            prob = np.exp(logits-logits.max(axis=1, keepdims=True))
            prob /= prob.sum(axis=1, keepdims=True)
            positions = (np.arange(len(labels)), labels)
            nll -= float(np.log(np.maximum(1e-30, prob[positions])).sum())
            correct += int(np.count_nonzero(labels == np.argmax(prob, axis=1)))
            prob[positions] -= 1
            error = prob.reshape(len(idx), -1)/len(labels)
            err2 = (error@u.T)*(second_layer > 0)
            err1 = (err2@v.T)*(first_layer > 0)
            gradients = (x[idx].T@err1, err1.sum(axis=0), first_layer.T@err2, err2.sum(axis=0),
                         second_layer.T@error, error.sum(axis=0))
            update += 1
            for p, g, m, s in zip(params, gradients, first, second):
                m *= .9
                m += .1*g
                s *= .999
                s += .001*g*g
                p -= (lr/(1-.9**update))*m/(np.sqrt(s/(1-.999**update))+1e-8)
        loss = nll/y.size
        require(np.isfinite(loss), "nonfinite training loss")
        stats.append({"epoch": epoch+1, "nats_per_token": round(loss, 7),
                      "token_accuracy": round(correct/y.size, 7)})
        if epoch == 0 or (epoch+1) % 5 == 0:
            print("Training", stats[-1], flush=True)
    prior = np.stack([np.bincount(column, minlength=STOP+1) for column in y.T])
    return params, prior, stats


def serialize(params):
    return b"".join(p.astype("<f4").tobytes() for p in params)


def deserialize(data):
    params = []
    raw = np.frombuffer(data, dtype="<f4")
    cursor = 0
    for a, b in zip(WIDTHS, WIDTHS[1:]):
        params.extend((raw[cursor:cursor+a*b].reshape(a, b), raw[cursor+a*b:cursor+a*b+b]))
        cursor += a*b+b
    require(cursor == len(raw) and np.isfinite(raw).all(), "invalid network weights")
    return params


def freeze(folder):
    require(not (folder/"accuracy.json").exists(), "holdout results already exist")
    train, _ = split()
    started = time.perf_counter()
    params, prior, stats = train_model(train)
    seconds = time.perf_counter()-started
    raw = serialize(params)
    record = {**registration(train), "weights_sha256": digest(raw), "parameters": len(raw)//4,
              "numpy": np.__version__, "position_counts": prior.tolist(), "curve": stats,
              "elapsed_training_seconds": round(seconds, 3)}
    publish(folder/"model.f32", raw)
    publish(folder/"training.json", record)
    print("Frozen", record["weights_sha256"], record["parameters"], "weights in", seconds, "s")


def load(folder=DATA):
    raw = (folder/"model.f32").read_bytes()
    record = json.loads((folder/"training.json").read_bytes())
    require(digest(raw) == record["weights_sha256"] and record["alphabet"] ==
            [op.code.hex() for op in OPS]+[""], "unmatched model or vocabulary")
    return deserialize(raw), record


def predict(params, curves):
    w, b, v, c, u, d = params
    # Accumulate in double precision and use bounded integer ranking scores for replay.
    x = features(curves).astype(np.float64)
    z = np.maximum(0, x@w+b)
    z = np.maximum(0, z@v+c)
    return np.rint((z@u+d)*1000).astype(np.int64).reshape(len(x), STEPS, STOP+1)


def top(scores, k):
    """K highest joint log scores under the parallel heads. Deterministic ties."""
    require(scores.ndim == 3 and scores.shape[1:] == (STEPS, STOP+1) and
            1 <= k <= 64, "wrong model output shape or beam")
    n = scores.shape[0]
    best = np.zeros((n, 1), dtype=np.int64)
    paths = np.zeros_like(best)
    radix = STOP+1
    for head in scores.transpose((1, 0, 2)):
        full = (best[:, :, None]+head[:, None, :]).reshape(n, -1)
        index = np.argsort(-full, axis=1, kind="stable")[:, :k]
        best = np.take_along_axis(full, index, axis=1)
        paths = np.take_along_axis(paths, index//radix, axis=1)*radix + index%radix
    return np.stack([paths//radix**i % radix for i in reversed(range(STEPS))], axis=-1)


def candidates(row):
    for ids in row.tolist():
        yield tuple(i for i in ids if i != STOP)


def choose(response, row):
    for rank, seq in enumerate(candidates(row), 1):
        if table(seq) == response:
            return rank, seq
    return None, None


def score(folder=DATA, verify=False):
    params, record = load(folder)
    train, test = split()
    require(all(record[k] == v for k, v in registration(train).items()), "changed training protocol")
    require(not train.keys() & test.keys(), "semantic leak")
    curves = list(test)
    labels = targets(test.values())
    logits = predict(params, curves)
    prior = np.asarray(record["position_counts"])
    frequency = np.rint(1000*np.log((prior+1)/(len(train)+STOP+1))).astype(np.int64)
    common = top(frequency[None, :, :], KT[-1])[0]
    baseline = {}
    for i, seq in enumerate(candidates(common), 1):
        baseline.setdefault(table(seq), i)
    hist = Counter()
    h = sha256()
    for start in range(0, len(test), 256):
        rows = top(logits[start:start+256], KT[-1])
        for response, row in zip(curves[start:start+len(rows)], rows):
            rank, seq = choose(response, row)
            hist[rank or 0] += 1
            h.update(response+bytes([rank or 0])+native(seq or ()))
    report = {"population": pixels.population(), "held_out_digest": signature(test),
              "training_sha256": digest((folder/"training.json").read_bytes()),
              "response_and_choice_sha256": h.hexdigest(), "misses": hist[0],
              "top1_token_accuracy": np.mean(labels == logits.argmax(axis=2), axis=0).tolist(),
              "neural": {str(k): sum(hist[j] for j in range(1, k+1)) for k in KT},
              "position_frequency": {
                  str(k): sum(baseline.get(y, 1000) <= k for y in curves) for k in KT}}
    publish(folder/"accuracy.json", report, verify)
    print(report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("train", "score", "verify"))
    parser.add_argument("--folder", type=Path, default=DATA)
    args = parser.parse_args()
    if args.stage == "train":
        freeze(args.folder)
    else:
        score(args.folder, args.stage == "verify")
