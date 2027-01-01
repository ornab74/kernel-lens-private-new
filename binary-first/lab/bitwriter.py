"""Propose raw x86-64 pixel arithmetic and refuse publication on any mismatch."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path

import bits
from pixels import BY_BYTES, DOMAIN, OPS, STEPS, require
import proof
import raster


@dataclass(frozen=True)
class Attempt:
    slots: tuple
    state: bytes
    status: str

    def body(self):
        require(self.status in ("exact", "prefix"), "unverified proposal")
        return b"".join(s.rstrip(b"\0") for s in self.slots)


def loses_information(state, target):
    # All primitives are weakly monotone, including the decreasing ones.
    return any(a == b and c != d for a, b, c, d in zip(state, state[1:], target, target[1:]))


def rollout(params, targets, mode, steps=STEPS, prefix_only=False):
    """A failing word ends one attempt. No retry, repair or table fallback."""
    require(1 <= steps <= STEPS and all(type(y) is bytes and len(y) == 256 for y in targets),
            "expected 256-byte responses")
    proposals = [Attempt((), DOMAIN, "pending") for _ in targets]
    active = list(range(len(targets)))
    for step in range(steps):
        if not active:
            break
        predictions = bits.predict(params, [proposals[i].state for i in active],
                                   [targets[i] for i in active], step)
        words = bits.pack(predictions, mode)
        remaining = []
        for i, word in zip(active, words, strict=True):
            item, target = proposals[i], targets[i]
            raw = word.rstrip(b"\0")
            slots = item.slots+(word,)
            if not raw:
                # The all-zero STOP slot is metadata, never part of the executable.
                status = "exact" if not prefix_only and item.state == target else "short"
                proposals[i] = Attempt(item.slots, item.state, status)
                continue
            if raw not in BY_BYTES:
                proposals[i] = Attempt(slots, item.state, "malformed")
                continue
            state = item.state.translate(OPS[BY_BYTES[raw]].response)
            if step+1 == steps and not prefix_only:
                status = "exact" if state == target else "incorrect"
            elif loses_information(state, target):
                status = "collapsed"
            elif step+1 == steps:
                status = "prefix"
            else:
                status = "pending"
                remaining.append(i)
            proposals[i] = Attempt(slots, state, status)
        active = remaining
    require(all(p.status != "pending" for p in proposals), "unfinished prediction")
    return proposals


def accepted(attempt, target):
    require(attempt.status == "exact" and attempt.state == target, "unverified output")
    body = attempt.body()
    image = proof.fragment_proposal(body, target, vector=False)
    require(image[raster.SLOT+2:-1] == body and raster.lift(image)[2] == target,
            "emitted bytes or behavior changed")
    return image


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("curve", type=Path, help="one byte for each input from 0 to 255")
    cli.add_argument("--mode", choices=["raw", "constrained"], default="raw")
    cli.add_argument("--output", type=Path, help="optional new ELF file, only for exact results")
    args = cli.parse_args()
    target = proof.bounded_file(args.curve, 256)
    params, record = bits.load()
    answer, = rollout(params, [target], args.mode)
    print(json.dumps({"mode": args.mode, "status": answer.status,
                      "words": [slot.hex() for slot in answer.slots],
                      "weights_sha256": record["weights_sha256"]}))
    if answer.status != "exact":
        raise SystemExit(2)
    image = accepted(answer, target)
    if args.output:
        proof.write_new(args.output, image, executable=True)
    print(json.dumps(proof.describe(image)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as e:
        raise SystemExit(f"Unable to create program. {e}")
