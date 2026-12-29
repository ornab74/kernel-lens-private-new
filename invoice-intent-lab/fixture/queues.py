"""Optional rebuild of the bundled queue snapshots from the previous exercise."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np


def main():
    root = Path(sys.argv[1]).resolve()
    dest = Path(sys.argv[2]).resolve()
    dest.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(root))
    from offline import Snapshot, current_masks, make, previous, ranker, recover, replay

    baseline = previous()
    model, observations, ref = fitted = ranker()
    out = {}

    def add(seed, s):
        ids = np.flatnonzero(~s.ready())
        branch = s.branch[ids]
        # Only inventory known at receipt 8. No hidden registry or revised results.
        out[str(seed)] = np.column_stack(
            (ids, branch, s.needs[ids], s.local[ids], s.known[branch])
        ).astype("<i2")
        assert sum(s.local[ids]) == 500

    for seed in sorted(baseline):
        snap, _ = recover(seed, fitted, baseline[seed])
        add(seed, snap)
    print(len(out), "benchmarks", sum(map(len, out.values())), flush=True)
    seed = max(baseline)
    # One supplemental illustration chosen only by queue length.
    while True:
        seed += 1
        queue = make(seed, np.zeros((24, 4), int))
        prob = model.metric_only(queue.history(observations, 1), ref, 1)
        stats, _, detail = replay(queue, prob, details=True)
        if stats["waiting"] == 8285:
            snap = Snapshot(
                queue.branch,
                queue.needs,
                queue.local,
                detail["confirmed"],
                current_masks(queue.receipts),
                prob,
            )
            add(seed, snap)
            print("First later example of the requested size", seed, stats["waiting"])
            break
    np.savez_compressed(dest / "queues.npz", **out)
    data = dict(
        columns=["case", "branch", "amount_mask", "local", "confirmed_profile_or_minus_one"],
        benchmarks=sorted(baseline),
        illustration=seed,
        first=22500,
        digests={s: hashlib.sha256(a.tobytes()).hexdigest() for s, a in out.items()},
    )
    (dest / "queues.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
