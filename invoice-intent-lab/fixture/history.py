"""Optional reconstruction. Create synthetic past decisions from the preceding lab.

Only the simulator supplies labels. The learner sees paired measured outputs
and dispositions. It gets neither a tolerance column nor access to this file.
"""

import hashlib
import random
import sys
from itertools import product
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from previous_rules import move
from shared import csvwrite, load, save, summarize


def make(source, dest):
    dest.mkdir(parents=True, exist_ok=False)
    rng = random.Random(4107)
    # Version 1 and one revised contract still in use alongside it.
    scopes = [
        dict(key="C" + str(i + 1), revision="v1", medium=medium, layout=layout, feed=feed)
        for i, (medium, layout, feed) in enumerate(
            product(("paper", "screen"), ("table", "card"), ("orders", "billing"))
        )
    ]
    scopes.append(dict(scopes[6], key="C9", revision="v2"))
    save(dest / "contexts.json", scopes)
    # Observed approvals need not reach the true limit. C4 & C9 have gaps.
    # C8 is absent, deliberately leaving an extrapolation question.
    observed = {
        "C1": (0, 1),
        "C2": (0, 1),
        "C3": (1, 2),
        "C4": (1, 4),
        "C5": (2, 3),
        "C6": (2, 3),
        "C7": (3, 4),
        "C9": (1, 3),
    }
    names = load(source / "requests.json")
    lookup = {}
    with np.load(source / "cases.npz") as f, np.load(source / "withheld.npz") as g:
        for h in range(24):
            bank = {
                k: f[f"{h}_{k}"]
                for k in ("revision", "incident", "move_2", "move_3", "other_total")
            }
            full = g[str(h)]
            for i, ref in enumerate(full[:24]):
                assert np.array_equal(bank["revision"][i], ref)
                assert np.array_equal(move(ref, 2), bank["move_2"][i])
                assert np.array_equal(move(ref, 3), bank["move_3"][i])
                lookup[h, i] = (ref, bank["incident"][i], bank["other_total"][i])
    order = list(lookup)
    rng.shuffle(order)

    def choose(tag):
        for k, (h, i) in enumerate(order):
            ref, cut, other = lookup[h, i]
            if tag == "lost" and np.array_equal(ref, cut):
                continue
            if tag == "amount":
                a, b = summarize(np.stack([ref, other]))
                if not np.allclose(a, b, rtol=0, atol=1e-9):
                    continue
            order.pop(k)
            return h, i, ref, cut, other
        raise AssertionError("ran out of ordinary examples")

    fields = []
    ledger = []

    def append(scope, kind, tag, amount, day, ready, copies=0):
        h, i, ref, cut, other = choose(tag)
        alt = {"lost": cut, "amount": other}.get(tag, move(ref, amount))
        # A correction can also move a complete total. Require the full pair.
        if kind == "confirmed_repair":
            left, right = alt, move(ref, amount)
        else:
            left, right = ref, alt
        ix = len(fields)
        fields.append(np.stack((ref, left, right)))
        row = dict(
            lineage=f"R{ix + 1:03}",
            scope=scope,
            opened=day,
            known_on=ready,
            decision=kind,
            profile=h,
            input=names[h][i],
            record=ix,
        )
        ledger.append(row)
        for j in range(copies):
            ledger.append(dict(row, known_on=ready + j + 1))

    for ix, (key, (yes, no)) in enumerate(observed.items()):
        for r in range(2):
            t = ix + 18 * r + 1
            append(key, "confirmed_repair", "lost", yes if r else 0, t, t + 3, 2)
            append(key, "confirmed_repair", "amount", 0, t + 1, t + 6, 1)
            append(key, "approved_variation", "translation", yes, t + 5, t + 8)
            append(key, "confirmed_regression", "translation", no, t + 7, t + 10, 1)
        append(key, "merged_only", "translation", 4, 37, 40)
        append(key, "unattributed_rollback", "translation", 1, 41, 43)
        # A later report has a date inside the snapshot, but its disposition is delayed.
        append(key, "confirmed_regression", "translation", no, 54, 82)
    rng.shuffle(ledger)
    fields = np.stack(fields)
    csvwrite(dest / "episodes.csv", ledger)
    np.savez_compressed(dest / "episodes.npz", pairs=fields)
    save(
        dest / "history_info.json",
        dict(
            cutoff=60,
            plane_order=["accepted_reference", "before", "after"],
            source="Prior 576-invoice evaluation. Earlier decisions, dates, lineage, policy contexts and variation examples are simulated.",
            families=len(fields),
            records=len(ledger),
            input_digest=hashlib.sha256(fields.tobytes()).hexdigest(),
        ),
    )
    print(len(ledger), "records", len(fields), "separate invoice histories")


if __name__ == "__main__":
    make(Path(sys.argv[1]), Path(sys.argv[2]))
