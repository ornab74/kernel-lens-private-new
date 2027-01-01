"""Learn successive x86-64 bits using a strictly causal masked output layer."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import perf_counter

import numpy as np

import bits
from bitwriter import Attempt, accepted, loses_information
import learn
from pixels import BY_BYTES, DOMAIN, OPS, STEPS, require, split
import proof


SEED, EPOCHS, BATCH = 101873, 36, 1024
PARENT = "7bd3435f5aba26ce23486a485d81fc146149ef60e50259a34b6d03f7ea450806"
DEGREES = np.array([0]*96+[j for j in range(64) for _ in range(7)])
WIDTH = len(DEGREES)
READ = np.arange(64)[:, None] < DEGREES
SEND = DEGREES[:, None] <= np.arange(64)
SHAPES = [(160,), (160,), (160, WIDTH), (64, WIDTH), (WIDTH,), (WIDTH, 64), (64,)]


def encode(encoder, x):
    w, b, v, c = encoder[:4]
    return np.maximum(np.maximum(x@w+b, 0)@v+c, 0)


def learn_bits(encoded, labels):
    mean = encoded.mean(axis=0, dtype=np.float64).astype(np.float32)
    scale = np.maximum(encoded.std(axis=0, dtype=np.float64).astype(np.float32), .05)
    z = (encoded-mean)/scale
    rng = np.random.Generator(np.random.PCG64(SEED))
    def draw(a, b, level):
        return rng.standard_normal((a, b)).astype(np.float32)*level
    params = [draw(160, WIDTH, .057), draw(64, WIDTH, .12)*READ,
              np.zeros(WIDTH, np.float32), draw(WIDTH, 64, .035)*SEND, np.zeros(64, np.float32)]
    momentum, variance = [[np.zeros_like(p) for p in params] for _ in range(2)]
    history, update = [], 0
    for epoch in range(EPOCHS):
        order = rng.permutation(len(z))
        lr = .00017+.0021*(.5+.5*np.cos(np.pi*epoch/(EPOCHS-1)))
        loss = 0.
        errors = 0
        for start in range(0, len(z), BATCH):
            idx = order[start:start+BATCH]
            data = z[idx]
            targets = bits.BITS[labels[idx]]
            signs = 2*targets-1
            w, a, c, b, d = params
            h = np.maximum(data@w+signs@a+c, 0)
            logits = h@b+d
            exp = np.exp(-np.abs(logits))
            loss += float((np.maximum(0, logits)-targets*logits+np.log1p(exp)).sum())
            errors += np.count_nonzero((logits > 0) != targets)
            prob = np.where(logits >= 0, 1, exp)/(1+exp)
            out = (prob-targets)/len(idx)
            hidden = (out@b.T)*(h > 0)
            gradient = (data.T@hidden, signs.T@hidden*READ, hidden.sum(axis=0), h.T@out*SEND,
                        out.sum(axis=0))
            update += 1
            for p, g, m, s in zip(params, gradient, momentum, variance):
                m *= .9
                m += .1*g
                s *= .999
                s += .001*g*g
                p -= (lr/(1-.9**update))*m/(np.sqrt(s/(1-.999**update))+1e-8)
        require(np.isfinite(loss) and not np.any(a[~READ]) and not np.any(b[~SEND]),
                "invalid causal parameters")
        history.append({"epoch": epoch+1, "nats_per_word": round(loss/len(z), 6),
                        "teacher_forced_bit_errors": int(errors)})
        if epoch == 0 or (epoch+1) % 4 == 0:
            print(history[-1], flush=True)
    return [mean, scale, *params], history


def inputs():
    model, info = bits.load()
    require(info["weights_sha256"] == PARENT, "wrong frozen encoder")
    return model[:4], info


def provenance():
    return {f: learn.digest((bits.HERE/f).read_bytes()) for f in
            ["causal.py", "CAUSAL.md", "bits.py", "bitwriter.py", "pixels.py", "learn.py"]}


def freeze(folder):
    require(not any((folder/n).exists() for n in ("causal.json", "causal.f32", "causal-score.json")),
            "use a fresh training folder")
    train, _ = split()
    encoder, info = inputs()
    require(learn.signature(train) == info["training_sha256"], "changed training split")
    start = perf_counter()
    x, y = bits.examples(train)
    z = np.empty((len(x), 160), np.float32)
    for i in range(0, len(x), BATCH):
        z[i:i+BATCH] = encode(encoder, x[i:i+BATCH])
    del x
    prepared = perf_counter()
    print("Encoded", len(z), "training relations", flush=True)
    params, trace = learn_bits(z, y)
    finished = perf_counter()
    raw = learn.serialize(params)
    record = {"version": 1, "seed": SEED, "epochs": EPOCHS, "batch": BATCH,
              "encoder_sha256": PARENT, "training_sha256": info["training_sha256"],
              "weights_sha256": learn.digest(raw), "stored_values": len(raw)//4,
              "learned_values": sum(p.size for p in params[2:])-int((~READ).sum()+(~SEND).sum()),
              "relations": len(y), "history": trace, "numpy": np.__version__,
              "code": provenance(), "feature_seconds": round(prepared-start, 3),
              "training_seconds": round(finished-prepared, 3)}
    learn.publish(folder/"causal.f32", raw)
    learn.publish(folder/"causal.json", record)
    print("Frozen", record["weights_sha256"], record["learned_values"], "learned values")


def load(folder=bits.DATA):
    encoder, info = inputs()
    record = json.loads((folder/"causal.json").read_bytes())
    raw = (folder/"causal.f32").read_bytes()
    require(record["weights_sha256"] == learn.digest(raw) and record["encoder_sha256"] == PARENT
            and record["training_sha256"] == info["training_sha256"], "wrong conditional model")
    arr = np.frombuffer(raw, "<f4").astype(np.float64)
    cursor, pieces = 0, []
    for shape in SHAPES:
        end = cursor+int(np.prod(shape))
        pieces.append(arr[cursor:end].reshape(shape))
        cursor = end
    require(cursor == arr.size and np.isfinite(arr).all() and np.all(pieces[1] > 0) and
            not np.any(pieces[3][~READ]) and not np.any(pieces[5][~SEND]), "inconsistent masks")
    return (encoder, pieces), record


def generate(z, layer):
    """One causal forward pass. No dictionary, beam, resampling or rejection here."""
    mean, scale, w, a, c, b, d = layer
    base = (z-mean)/scale@w+c
    positive = np.empty((len(z), 64), dtype=bool)
    for k in range(64):
        end = int(np.searchsorted(DEGREES, k, side="right"))
        logits = np.maximum(base[:, :end], 0)@b[:end, k]+d[k]
        yes = np.rint(logits*1000000) > 0
        positive[:, k] = yes
        base[:, end:] += np.where(yes, 1., -1.)[:, None]*a[k, end:]
    return [word.tobytes() for word in np.packbits(positive, axis=1)]


def rollout(model, targets, prefix_only=False):
    encoder, layer = model
    require(all(type(v) is bytes and len(v) == 256 for v in targets), "invalid response")
    proposals = [Attempt((), DOMAIN, "pending") for _ in targets]
    steps = 3 if prefix_only else STEPS
    for step in range(steps):
        active = [i for i, p in enumerate(proposals) if p.status == "pending"]
        for start in range(0, len(active), 512):
            ids = active[start:start+512]
            x = bits.relation([proposals[i].state for i in ids], [targets[i] for i in ids], step)
            raw = generate(encode(encoder, x), layer)
            for i, slot in zip(ids, raw, strict=True):
                item, y = proposals[i], targets[i]
                body = slot.rstrip(b"\0")
                if not body:
                    status = "exact" if not prefix_only and item.state == y else "short"
                    proposals[i] = Attempt(item.slots, item.state, status)
                    continue
                slots = item.slots+(slot,)
                if body not in BY_BYTES:
                    proposals[i] = Attempt(slots, item.state, "malformed")
                    continue
                now = item.state.translate(OPS[BY_BYTES[body]].response)
                if step+1 == steps and not prefix_only:
                    status = "exact" if now == y else "incorrect"
                elif loses_information(now, y):
                    status = "collapsed"
                else:
                    status = "prefix" if step+1 == steps else "pending"
                proposals[i] = Attempt(slots, now, status)
    require(all(p.status != "pending" for p in proposals), "unfinished prediction")
    return proposals


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["train", "check", "emit"])
    cli.add_argument("--folder", type=Path, default=bits.DATA)
    cli.add_argument("--curve", type=Path)
    cli.add_argument("--output", type=Path)
    arg = cli.parse_args()
    if arg.action == "train":
        freeze(arg.folder)
        return
    model, info = load(arg.folder)
    if arg.action == "check":
        require(provenance() == info["code"], "changed model code")
        print("Verified", info["weights_sha256"])
        return
    if not arg.curve or not arg.output:
        cli.error("emit requires --curve and --output")
    y = proof.bounded_file(arg.curve, 256)
    result, = rollout(model, [y])
    print(json.dumps({"status": result.status, "words": [s.hex() for s in result.slots]}))
    if result.status != "exact":
        raise SystemExit(2)
    image = accepted(result, y)
    proof.write_new(arg.output, image, executable=True)
    print(json.dumps(proof.describe(image)))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(f"Unable to create program. {exc}")
