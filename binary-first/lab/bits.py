"""Learn to emit one raw eight-byte slot from a partial input-output relation."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np

import learn
from pixels import DOMAIN, OPS, STEPS, STOP, require, split


HERE = Path(__file__).resolve().parent
DATA = HERE/"results"
WIDTHS = (772, 224, 160, 64)
SEED, EPOCHS, BATCH = 560821, 48, 1024
WORDS = tuple(op.code.ljust(8, b"\0") for op in OPS)+(bytes(8),)
require(len(set(WORDS)) == STOP+1 and all(word.rstrip(b"\0") == op.code
        for word, op in zip(WORDS, OPS)), "not a unique right-padded alphabet")
BITS = np.unpackbits(np.frombuffer(b"".join(WORDS), dtype=np.uint8).reshape(-1, 8),
                     axis=1).astype(np.float32)


def relation(current, targets, step):
    """Encode partial functions of intermediate intensity. No unknown is an observation."""
    require(len(current) == len(targets) and 0 <= step < STEPS, "bad relation")
    n = len(current)
    x = np.frombuffer(b"".join(current), np.uint8).reshape(n, 256)
    y = np.frombuffer(b"".join(targets), np.uint8).reshape(n, 256)
    observed = np.full((n, 256), -1, dtype=np.int16)
    rows = np.arange(n)[:, None]
    observed[rows, x] = y
    require(np.array_equal(observed[rows, x], y), "prefix lost information")
    known = observed >= 0
    earlier = np.maximum.accumulate(np.where(known, np.arange(256), -1), axis=1)
    positions = np.maximum(earlier, known.argmax(axis=1, keepdims=True))
    filled = observed[rows, positions].astype(np.float32)
    require((filled >= 0).all(), "undefined imputation")
    delta = np.diff(filled, prepend=filled[:, :1], axis=1)
    result = np.empty((n, WIDTHS[0]), np.float32)
    result[:, :256] = (filled-127.5)/127.5
    result[:, 256:512] = np.sign(delta)*np.sqrt(abs(delta))*.5
    result[:, 512:768] = known
    result[:, 768:] = 0
    result[:, 768+step] = 4
    return result


def examples(train):
    n = sum(min(len(seq)+1, STEPS) for seq in train.values())
    features = np.empty((n, WIDTHS[0]), np.float32)
    labels = np.empty(n, np.uint8)
    end = 0
    for step in range(STEPS):
        x, y, ids = [], [], []
        for target, seq in train.items():
            if len(seq) < step:
                continue
            prefix = DOMAIN
            for i in seq[:step]:
                prefix = prefix.translate(OPS[i].response)
            x.append(prefix)
            y.append(target)
            ids.append(seq[step] if len(seq) > step else STOP)
        for a in range(0, len(ids), BATCH):
            b = min(a+BATCH, len(ids))
            features[end:end+b-a] = relation(x[a:b], y[a:b], step)
            labels[end:end+b-a] = ids[a:b]
            end += b-a
    require(end == n, "training examples missing")
    return features, labels


def train_network(x, y):
    rng = np.random.Generator(np.random.PCG64(SEED))
    params = []
    for a, b in zip(WIDTHS, WIDTHS[1:]):
        scale = np.sqrt((.04 if b == 64 else 2)/a)
        params += [(rng.standard_normal((a, b))*scale).astype(np.float32), np.zeros(b, np.float32)]
    first, second = [[np.zeros_like(p) for p in params] for _ in range(2)]
    step, history = 0, []
    for epoch in range(EPOCHS):
        order = rng.permutation(len(x))
        rate = .00013+.00177*(.5+.5*np.cos(np.pi*epoch/(EPOCHS-1)))
        total = 0.
        right = nearest = 0
        for i in range(0, len(x), BATCH):
            idx = order[i:i+BATCH]
            data, ids = x[idx], y[idx]
            goal = BITS[ids]
            w, b, v, c, u, d = params
            h = np.maximum(data@w+b, 0)
            z = np.maximum(h@v+c, 0)
            logits = z@u+d
            score = logits@BITS.T
            right += np.count_nonzero(np.all((logits > 0) == goal, axis=1))
            nearest += np.count_nonzero(np.argmax(score, axis=1) == ids)
            prob = np.exp(score-score.max(axis=1, keepdims=True))
            prob /= prob.sum(axis=1, keepdims=True)
            rows = (np.arange(len(ids)), ids)
            # Bernoulli loss, averaged over bytes, plus the permitted-word loss.
            absolute = np.exp(-np.abs(logits))
            total += float((np.maximum(0, logits)-logits*goal+np.log1p(absolute)).sum()/8)
            total -= float(np.log(np.maximum(prob[rows], 1e-30)).sum())
            prob[rows] -= 1
            logistic = np.where(logits >= 0, 1, absolute)/(1+absolute)
            err = ((logistic-goal)/8 + prob@BITS)/len(ids)
            ez = (err@u.T)*(z > 0)
            eh = (ez@v.T)*(h > 0)
            grads = (data.T@eh, eh.sum(axis=0), h.T@ez, ez.sum(axis=0), z.T@err, err.sum(axis=0))
            step += 1
            for p, g, m, s in zip(params, grads, first, second):
                m *= .9
                m += .1*g
                s *= .999
                s += .001*g*g
                p -= (rate/(1-.9**step))*m/(np.sqrt(s/(1-.999**step))+1e-8)
        require(np.isfinite(total), "non-finite loss")
        history.append({"epoch": epoch+1, "loss": round(total/len(x), 7),
                        "raw_word": int(right), "constrained_word": int(nearest)})
        if epoch == 0 or (epoch+1) % 4 == 0:
            print(history[-1], flush=True)
    return params, history


def protocol(train):
    return {"version": 1, "widths": list(WIDTHS), "seed": SEED, "epochs": EPOCHS,
            "training_count": len(train), "training_sha256": learn.signature(train),
            "alphabet": [slot.hex() for slot in WORDS], "batch": BATCH,
            "code": {n: learn.digest((HERE/n).read_bytes()) for n in
                     ("BITS.md", "bits.py", "pixels.py", "learn.py")}}


def freeze(folder):
    require(not any((folder/f).exists() for f in ("bits.json", "bits.f32", "bit-score.json")),
            "use a fresh folder for training")
    train, _ = split()
    record = protocol(train)
    require(record["training_sha256"] == json.loads((DATA/"training.json").read_bytes())["training_digest"],
            "training partition changed")
    start = perf_counter()
    x, y = examples(train)
    ready = perf_counter()
    print("Training relations", x.shape, flush=True)
    params, curve = train_network(x, y)
    end = perf_counter()
    raw = learn.serialize(params)
    record.update(relations=len(y), history=curve, weights_sha256=sha256(raw).hexdigest(),
                  weights=len(raw)//4, numpy=np.__version__, training_seconds=round(end-ready, 4),
                  feature_seconds=round(ready-start, 4))
    learn.publish(folder/"bits.f32", raw)
    learn.publish(folder/"bits.json", record)
    print("Frozen", record["weights_sha256"], record["weights"], "parameters", round(end-start, 3), "s")


def load(folder=DATA):
    record = json.loads((folder/"bits.json").read_bytes())
    raw = (folder/"bits.f32").read_bytes()
    require(sha256(raw).hexdigest() == record["weights_sha256"] and
            record["alphabet"] == [slot.hex() for slot in WORDS] and
            list(WIDTHS) == record["widths"], "incompatible model")
    params, start = [], 0
    values = np.frombuffer(raw, dtype="<f4").astype(np.float64)
    for a, b in zip(WIDTHS, WIDTHS[1:]):
        params.extend([values[start:start+a*b].reshape(a, b), values[start+a*b:start+a*b+b]])
        start += a*b+b
    require(start == len(values) and np.isfinite(values).all(), "invalid weights")
    return params, record


def predict(params, current, target, step):
    w, b, v, c, u, d = params
    x = relation(current, target, step).astype(np.float64)
    z = np.maximum(0, x@w+b)
    z = np.maximum(0, z@v+c)
    return np.rint((z@u+d)*1000000).astype(np.int64)


def pack(prediction, mode):
    require(mode in ("raw", "constrained") and prediction.ndim == 2 and prediction.shape[1] == 64,
            "invalid bit prediction")
    if mode == "constrained":
        scores = prediction @ BITS.T.astype(np.int64)
        return [WORDS[i] for i in np.argmax(scores, axis=1)]
    return [v.tobytes() for v in np.packbits(prediction > 0, axis=1)]


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["train", "check"])
    cli.add_argument("--folder", type=Path, default=DATA)
    opts = cli.parse_args()
    if opts.action == "train":
        freeze(opts.folder)
    else:
        _, model = load(opts.folder)
        require(all(model[k] == v for k, v in protocol(split()[0]).items()), "changed protocol")
        print("Verified", model["weights_sha256"])
