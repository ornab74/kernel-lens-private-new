"""Learn complete action responses from one-operand interventions on isolated examples."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from os.path import commonprefix
from random import Random
from subprocess import check_output

import numpy as np

from direct import Model, Response
from elf import services
from program import Action, Plan, SIG
from shared import DATA, ENTRY, LIB, ROOT, check, encode, filehash, record, sha
from train import oracle
from writer import instruction_stream

SEED = 512793


def assembly(action, guard, relative):
    """Teacher only. Leave locations relative so the linked PC is not part of a label."""
    source = instruction_stream(Plan((action,), (b"",)))
    next(source)
    pairs = []
    for name, value in next(source):
        if isinstance(value, tuple):
            value = guard if value == ("routine", "limit") else relative
        pairs.append((name, value))
    return pairs


def assemble(batch):
    # Use GNU as for every observation, including the unseen combinations.
    # Only the concatenated action bytes reach the learner.
    for start in range(0, len(batch), 1024):
        group = [assembly(*item) for item in batch[start:start+1024]]
        answers = iter(oracle([word for action in group for word in action]))
        for action in group:
            yield b"".join(next(answers) for _ in action)
        check(next(answers, None) is None, "extra assembly")


def entry():
    """Fixed bootstrap. This is an ABI constant, never scored as a prediction."""
    block = next(instruction_stream(Plan((), (b"",))))
    _, abi = services()
    labels = oracle([(word, 0 if type(n) is tuple else n) for word, n in block])
    linked, pc = [], ENTRY
    for (word, value), data in zip(block, labels, strict=True):
        pc += len(data)
        if type(value) is tuple:
            target = DATA if value[0] == "pool" else LIB+abi["addresses"][value[1]]
            value = target-pc
        linked.append((word,value))
    return b"".join(oracle(linked))


def fit(samples, bits):
    check(samples and len({len(y) for x,y in samples}) == 1, "different response widths")
    if all(y == samples[0][1] for _, y in samples):
        bits = 0
    x = np.asarray([[1]+[(n >> i) & 1 for i in range(bits)] for n,_ in samples], dtype=np.int64)
    y = np.asarray([[len(value), *value] for _, value in samples], dtype=np.int64)
    beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    coefficients = np.rint(beta).astype(np.int64)
    check(rank == bits+1 and np.array_equal(x@coefficients, y), "fractional or unidentified response")
    return coefficients.tolist()


def sample(op, args=None, dest=1):
    if args is None:
        args = []
        for i, t in enumerate(SIG[op]):
            args.append(("v", 12+i) if t == "v" else (t, 5 if t == "a" else dest if t == "d" else 0))
    return Action(op, tuple(args))


def signature(a):
    return a.op+"."+"".join(k for k, _ in a.args)


def key(item):
    action, alarm, displacement = item
    return [action.op, action.args, alarm, displacement]


def rand_signed(rng, bits):
    return rng.getrandbits(bits)-(1 << (bits-1))


def intervene(rng):
    # Three operand positions. Use the same anchor for each experiment.
    anchor = sample("slice")
    for j in range(3):
        for kind, bits in (("v",9), ("s",16), ("n",64)):
            ns = (rng.sample(range(256), 85) if kind == "v" else
                  [rng.randrange(1 << bits) if kind == "s" else rand_signed(rng, bits)
                   for _ in range(bits+60)])
            for n in ns:
                args = list(anchor.args)
                args[1+j] = (kind,n)
                yield ("operand",j,kind,bits), (sample("slice",args),0,0)
    # Two single-argument calls, one discards the result, one stores it.
    # At the same PC-relative target their common bytes are identical.
    yield ("discard",), (sample("print",[("v",17)]),0,0)
    for n in rng.sample(range(256), 80):
        yield ("destination",), (sample("str",[("d",n),("v",17)]),0,0)
    # Vary relative distances, never the input-type combination, except in the probe above.
    for op in sorted(SIG):
        for j in range(82):
            guard = rand_signed(rng,32) if j else 0
            target = rand_signed(rng,32) if j else 0
            yield ("residual",op), (sample(op),guard,target)


def learn(labels):
    response = dict(entry=list(entry()), abi=filehash(ROOT/"lib/abi.json"),
                    left={}, right={}, arguments=[{}, {}, {}])
    for j in range(3):
        series = [(a.args[j+1], bits, raw) for (task, *info), (a, _, _), raw in labels
                  if task == "operand" and info[0] == j for bits in [info[-1]]]
        front = len(commonprefix([s for _, _, s in series]))
        tail = len(commonprefix([s[::-1] for _, _, s in series]))
        for k in ("n", "s", "v"):
            observations = [(n+(16 if k == "v" else 0), s[front:len(s)-tail])
                            for (tag,n), _, s in series if tag == k]
            width = next(bits for (tag,_),bits,_ in series if tag == k)
            response["arguments"][j][k] = fit(observations, width)
    discard, = [s for (step,*_), _, s in labels if step == "discard"]
    store = []
    for (task,*_), (a,_,_), raw in labels:
        if task == "destination":
            check(raw.startswith(discard), "unexpected call alignment")
            store.append((a.args[0][1]+16, raw[len(discard):]))
    response["destination"] = fit(store,9)
    dest = Response(response["destination"])
    operand = [{k: Response(w) for k,w in d.items()} for d in response["arguments"]]

    def align(action, raw):
        data, final = [], b""
        for t,n in action.args:
            if t == "d":
                final = dest.predict(n+16)
            elif t != "l":
                field = operand[len(data)]["s" if t == "a" else t]
                data.append(field.predict(n+(16 if t == "v" else 0)))
        check(raw.endswith(final), "destination alignment")
        raw = raw[:len(raw)-len(final)]
        if data:
            prefix, found, suffix = raw.partition(b"".join(data))
            check(found and found not in suffix, "operand alignment")
        elif action.op == "jump":
            # The unconditional branch has the same initial fuel check as the
            # conditional branches, and no value operand to align against.
            width = response["left"]["je"][0][0]
            prefix, suffix = raw[:width], raw[width:]
        else:
            prefix, suffix = b"", raw
        return prefix, suffix

    for op in sorted(SIG):
        front, tail = [], []
        for kind, (action, guard, target), raw in labels:
            if kind == ("residual", op):
                left, right = align(action, raw)
                front.append((guard, left))
                tail.append((target, right))
        response["left"][op] = fit(front,32)
        response["right"][op] = fit(tail,32)
    return response


def tests(rng):
    for op in sorted(SIG):
        marks = SIG[op]
        for kinds in product(*("vsn" if k == "v" else k for k in marks)):
            for j in range(48):
                args = []
                for k in kinds:
                    if k == "n":
                        value = (0, -1, 1, -(1 << 63), (1 << 63)-1)[j] if j < 5 else rand_signed(rng,64)
                    elif k == "l":
                        value = 0
                    else:
                        span = {"s":8192,"a":16,"d":256,"v":256}[k]
                        value = (0,span-1)[j] if j < 2 else rng.randrange(span)
                    args.append((k,value))
                target = (-(1 << 31), (1 << 31)-1, -1, 0, 1)[j] if j < 5 else rand_signed(rng,32)
                yield sample(op,args), rand_signed(rng,32), target


def effective(row):
    # Distinctness ignores unused arguments such as a guard value for a simple add.
    action, guard, displacement = row
    linked = action.op in services()[1]["addresses"]
    branch = "l" in SIG[action.op]
    return (action, guard if branch else 0, displacement if linked or branch else 0)


def score(model, rows, truth, seen):
    cases, novel = Counter(), Counter()
    signatures = set()
    inputs, labels = sha256(), sha256()
    for row, value in zip(rows, truth, strict=True):
        action = row[0]
        s = signature(action)
        check(model.isolated(*row) == value, ("different assembly", row))
        inputs.update(encode(key(row)))
        labels.update(bytes([len(value)])+value)
        cases[action.op] += 1
        signatures.add(s)
        if s not in seen:
            novel[action.op] += 1
    return dict(exact=cases.total(), count=len(rows), by_op=dict(cases), signatures=len(signatures),
                new_signatures=len(signatures-seen), new_signature_examples=novel.total(),
                new_by_op=dict(novel), input_sha256=inputs.hexdigest(), label_sha256=labels.hexdigest())


def main(create=False):
    categories, train = zip(*intervene(Random(SEED)))
    answers = list(assemble(train))
    weights = learn(list(zip(categories, train, answers, strict=True)))
    model = Model(weights)
    raw = (json.dumps(weights, sort_keys=True, separators=(",",":"))+"\n").encode()
    used = {effective(row) for row in train}
    seen = {signature(row[0]) for row in train}
    held = []
    distinct = set(used)
    for row in tests(Random(SEED+1)):
        k = effective(row)
        if k not in distinct:
            distinct.add(k)
            held.append(row)
    stats = dict(seed=SEED, fingerprint=sha(raw), unique_fit_examples=len(used),
                 bootstrap_bytes=len(model.entry),
                 tools={p:filehash(ROOT/p) for p in ["fit_intervals.py","train.py","direct.py","writer.py",
                                                      "program.py","predict.py","elf.py"]},
                 teacher=check_output(["as","--version"], text=True).splitlines()[0])
    for subset, rows, target in (("fitted", train, answers), ("held", held, assemble(held))):
        result = score(model, rows, target, seen)
        stats[subset] = result
        print(subset, result["exact"], "/", result["count"], "unseen type signatures", result["new_signatures"],
              "examples", result["new_signature_examples"], flush=True)
    check(stats["held"]["new_signatures"] and set(stats["held"]["by_op"]) == set(SIG), "coverage")
    record("intervals.json", raw, create)
    record("interval-fit.json", encode(stats), create)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
