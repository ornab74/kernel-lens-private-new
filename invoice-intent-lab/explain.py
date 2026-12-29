"""Independent check on the meaning of the learned displacement clauses.

This script fits an integer interval from paired fields, without enumerating
a menu of caps. The obligation is monotone in whole pixels to the right.
An opaque image which cannot be aligned by translation provides no bound.
"""

import sys
from collections import Counter
from pathlib import Path

import numpy as np

from drafts import verify
from learn import DISPOSITIONS, RULES, screen
from shared import DATA, csvread, csvwrite, load, save


def movement(ref, frame):
    if ref.shape != frame.shape or ref.ndim != 2 or not ref.any() or not frame.any():
        return None

    def first(x):
        return int(np.nonzero(x.any(axis=0))[0][0])

    d = first(frame) - first(ref)
    if d < 0 or (d and (ref[:, -d:].any() or frame[:, :d].any())):
        return None
    if not np.array_equal(ref[:, : ref.shape[1] - d], frame[:, d:]):
        return None
    return d


def fit_interval(events):
    positive = [(d, line) for d, line, y in events if y]
    negative = [(d, line) for d, line, y in events if not y]
    lower = max((d for d, line in positive), default=0)
    upper = min((d for d, line in negative), default=None)
    if upper is not None:
        upper -= 1

    def sources(records, k):
        return " ".join(sorted({key for d, key in records if d == k}))

    yes = sources(positive, lower)
    no = sources(negative, upper + 1 if upper is not None else None)
    status = (
        "no evidence"
        if not events
        else "conflict"
        if upper is not None and upper < lower
        else "unique"
        if upper == lower
        else "partial"
    )
    return dict(
        lower=lower if events else "",
        upper=upper if upper is not None else "",
        approved_examples=yes,
        rejected_examples=no,
        status=status,
    )


def rebuild(frozen, dest, data=DATA):
    verify(frozen)
    dest.mkdir(parents=True, exist_ok=False)
    labels = load(data / "history_info.json")
    good, _ = screen(csvread(data / "episodes.csv"), labels["cutoff"])
    with np.load(data / "episodes.npz", allow_pickle=False) as f:
        fields = f["pairs"]
    model = load(frozen / "model.json")["by_context"]
    by = {k: [] for k in model}
    non_shift_rejections = 0
    accepted_unclear = 0
    for row in good:
        ref, before, after = fields[int(row["record"])]
        for frame, ok in zip((before, after), DISPOSITIONS[row["decision"]]):
            d = movement(ref, frame)
            if d is None:
                if ok:
                    accepted_unclear += 1
                else:
                    non_shift_rejections += 1
            else:
                by[row["scope"]].append((d, row["lineage"], ok))
    fit = []
    for key, obs in by.items():
        interval = fit_interval(obs)
        info = model[key]
        if info["kind"] != "no history":
            bounds = sorted({RULES[i].max_right_px for i in info["compatible"]})
            assert bounds == list(range(interval["lower"], interval["upper"] + 1))
        stress = fit_interval([v for v in obs if v[2]])
        fit.append(dict(context=key, **interval, upper_without_negative=stress["upper"]))
    csvwrite(dest / "intervals.csv", fit)
    # Hypothetical backtest on a fixed later queue. Never reports historical volume.
    cases = csvread(frozen / "example.csv")
    total = Counter(r["scope"] for r in cases if r["stage"] != "local_only")
    known = Counter(
        r["scope"] for r in cases if r["stage"] != "local_only" and r["profile"] != ""
    )
    trace = csvread(frozen / "trace.csv")
    history = []
    for day in range(labels["cutoff"] + 1):
        usable = [r for r in trace if int(r["known_on"]) <= day]
        size = {r["context"]: int(r["rules_left"]) for r in usable}
        keys = {k for k, v in size.items() if v == 1}
        history.append(
            dict(
                day=day,
                labels_available=len(usable),
                contexts_with_records=len(size),
                unique_contexts=len(keys),
                unique_any_profile=sum(total[k] for k in keys),
                unique_bound=sum(known[k] for k in keys),
            )
        )
    csvwrite(dest / "available_by_day.csv", history)
    summary = dict(
        labelled_outcomes=2 * len(good),
        unaligned_rejections=non_shift_rejections,
        unaligned_approvals=accepted_unclear,
        first_six=next(r for r in history if r["unique_contexts"] == 6),
        endpoint=history[-1],
    )
    save(dest / "summary.json", summary)
    return summary


if __name__ == "__main__":
    print(rebuild(Path(sys.argv[1]), Path(sys.argv[2])))
