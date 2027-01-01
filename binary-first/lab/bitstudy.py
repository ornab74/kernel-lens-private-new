"""Evaluate raw bits, constrained words and single-prefix extrapolation."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import bits
from bitwriter import Attempt, accepted, loses_information, rollout
from depth import DepthIndex
import learn
from pixels import DOMAIN, OPS, STOP, catalog, native, parse, require, split, table
import raster


N = 4096


def six_targets():
    through_five = set(catalog(4))
    for y, seq in catalog(4).items():
        if len(seq) == 4:
            through_five.update(y.translate(op.response) for op in OPS)
    chosen = {}
    counter = 0
    while len(chosen) < N:
        raw = sha256(f"proof-bits-six-v1/{counter}".encode()).digest()
        counter += 1
        seq = tuple(b % 30 for b in raw if b < 240)[:6]
        if len(seq) < 6:
            continue
        y = table(seq[:3]).translate(table(seq[3:]))
        if y not in through_five:
            chosen.setdefault(y, None)
    return list(chosen), {"draws": counter, "excluded_functions": len(through_five)}


def prefix(seq, target):
    state = table(seq)
    status = "short" if len(seq) < 3 else "collapsed" if loses_information(state, target) else "prefix"
    return Attempt(tuple(bits.WORDS[k] for k in seq), state, status)


def orders(index, functions):
    """Two heuristics over the same exact three-step prefix catalogue."""
    candidates = [i for i, seq in enumerate(index.code) if len(seq) == 3]
    changes = [sum(1 << i for i in range(1, 256) if y[i-1] != y[i]) for y in index.suffix]
    fewest = sorted(candidates, key=lambda i: changes[i].bit_count())
    for name, order in (("short", candidates), ("transitions", fewest)):
        proposals = []
        for y in functions:
            need = sum(1 << i for i in range(1, 256) if y[i-1] != y[i])
            i = next(k for k in order if changes[k] & need == need)
            proposals.append(prefix(index.code[i], y))
        yield name, proposals


def complete(index, proposal, target):
    require(proposal.status == "prefix", "incomplete prefix")
    left = proposal.body()
    ids = parse(left)
    require(len(ids) == 3 and table(ids) == proposal.state, "prefix round trip")
    allowed = index.domain
    for value in set(target):
        allowed &= index.ranges[value]
    while allowed:
        k = (allowed & -allowed).bit_length()-1
        actual = proposal.state.translate(index.suffix[k])
        if actual == target:
            suffix = index.code[k]
            require(len(suffix) == 3 and table(ids).translate(table(suffix)) == target,
                    "unexpected shorter solution or mismatch")
            code = b"\x89\xf8"+left+native(suffix)+b"\xc3"
            return raster.header(raster.SLOT+len(code))+raster.stub()+code
        i = next(i for i in range(256) if actual[i] != target[i])
        allowed &= index.match[proposal.state[i]][target[i]]
    return None


def evaluate(program, targets, proposals, index=None):
    counts = Counter()
    length = Counter()
    digest = sha256()
    outputs = compared = 0
    succeeded = []
    first_match = None
    for i, (target, attempt) in enumerate(zip(targets, proposals, strict=True)):
        digest.update(target+bytes([len(attempt.slots)])+b"".join(attempt.slots))
        state = attempt.status
        image = None
        if state == "exact":
            require(index is None, "unexpected complete answer")
            image = accepted(attempt, target)
        if state == "prefix":
            image = complete(index, attempt, target)
            state = "exact" if image else "no_suffix"
        counts[state] += 1
        length[len(attempt.slots)] += 1
        digest.update(state.encode())
        succeeded.append(image is not None)
        if image is None:
            continue
        program.write_bytes(image)
        program.chmod(0o700)
        data = DOMAIN*32+bytes(reversed(DOMAIN[:1+i % 255]))
        out = subprocess.run([program], input=data, capture_output=True, timeout=15)
        require(out.returncode == 0 and not out.stderr and out.stdout == data.translate(target),
                "native verification failed")
        digest.update(sha256(image).digest()+sha256(out.stdout).digest())
        outputs += len(out.stdout)
        compared += 1
        if first_match is None:
            first_match = {"index": i, "predicted_body": attempt.body().hex(),
                           "executable_sha256": sha256(image).hexdigest(),
                           "curve_sha256": sha256(target).hexdigest()}
    require(sum(counts.values()) == len(targets) and compared == counts["exact"], "inconsistent counts")
    return {"counts": dict(counts), "word_counts": dict(length), "success_fraction": compared/len(targets),
            "evaluated": len(targets), "native_runs": compared, "pixel_bytes_checked": outputs,
            "first_match": first_match, "attempt_and_process_sha256": digest.hexdigest()}, succeeded


def paired(a, b):
    require(len(a) == len(b) == N, "incomplete comparisons")
    differences = np.subtract(a, b, dtype=np.int64)
    rng = np.random.Generator(np.random.PCG64(108457))
    samples = np.concatenate([differences[rng.integers(0, N, (100, N))].mean(axis=1)
                              for _ in range(100)])
    return {"raw_only": int(np.count_nonzero(differences > 0)),
            "original_only": int(np.count_nonzero(differences < 0)),
            "ties": int(np.count_nonzero(differences == 0)),
            "difference": float(differences.mean()),
            "interval": np.quantile(samples, [.025, .975]).tolist()}


def run(verify):
    params, frozen = bits.load()
    train, test = split()
    require(all(frozen[k] == v for k, v in bits.protocol(train).items()), "protocol changed")
    independent, earlier = learn.load()
    require(earlier["training_digest"] == frozen["training_sha256"] and
            earlier["weights_sha256"] == "77e9f7dea049d51613311c283b81f692845e7ea0f75d5e44b55297fa7d47a800",
            "changed comparison model")
    four, six, rows = {}, {}, {}
    with TemporaryDirectory() as d:
        path = Path(d)/"pixel"
        held = list(test)
        for mode in ("raw", "constrained"):
            batch = rollout(params, held, mode)
            four[mode], _ = evaluate(path, held, batch)
            print("Four", mode, four[mode]["counts"], flush=True)
        functions, gen = six_targets()
        print("Six", gen, flush=True)
        index = DepthIndex()
        first = np.argmax(learn.predict(independent, functions), axis=2)
        baseline = [prefix(tuple(int(i) for i in row[:3] if i != STOP), y)
                    for row, y in zip(first, functions, strict=True)]
        for mode, group in [("raw", rollout(params, functions, "raw", 3, True)),
                            ("constrained", rollout(params, functions, "constrained", 3, True)),
                            ("original", baseline), *orders(index, functions)]:
            six[mode], rows[mode] = evaluate(path, functions, group, index)
            print("Six", mode, six[mode]["counts"], flush=True)
    diff = paired(rows["raw"], rows["original"])
    print("Raw less original success fractions", diff)
    code = ("BITS.md", "bits.py", "bitwriter.py", "bitstudy.py", "pixels.py", "raster.py",
            "depth.py", "proof.py", "learn.py", "backward.py")
    record = {"four": four, "six": six, "raw_minus_original": diff,
              "original_weights": earlier["weights_sha256"], "bit_weights": frozen["weights_sha256"],
              "targets": {**gen, "six_sha256": learn.digest(b"".join(functions)),
                          "four_sha256": learn.digest(b"".join(held))},
              "code": {name: learn.digest((bits.HERE/name).read_bytes()) for name in code}}
    learn.publish(bits.DATA/"bit-score.json", record, verify)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    run(**vars(parser.parse_args()))
