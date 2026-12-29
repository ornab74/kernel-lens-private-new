"""Assign candidate invoice oracles without observing a single pending output."""

import hashlib
from collections import Counter
from pathlib import Path

import numpy as np

from learn import RULES, training
from shared import DATA, ROOT, csvwrite, load, save

FIELDS = (
    "unique_bound",
    "unique_missing",
    "partial_bound",
    "partial_missing",
    "no_history",
    "local_only",
    "conflict",
)
MEASURES = (
    ("cases",)
    + FIELDS
    + (
        "distinct_bound_drafts",
        "distinct_rule_templates",
        "bound_with_any_draft",
        "templates_with_unknown_profile",
        "unique_any_profile",
        "partial_any_profile",
    )
)


def letters(mask):
    return "".join(c for i, c in enumerate("ABCD") if int(mask) & (1 << i))


def queue(seed, data=DATA):
    meta = load(data / "queues.json")
    with np.load(data / "queues.npz", allow_pickle=False) as frames:
        a = frames[str(seed)]
    if hashlib.sha256(a.tobytes()).hexdigest() != meta["digests"][str(seed)]:
        raise ValueError("Unknown queue snapshot")
    if (
        a.ndim != 2
        or a.shape[1] != 5
        or a.dtype != np.int16
        or len(np.unique(a[:, 0])) != len(a)
    ):
        raise ValueError("Missing or repeated case IDs")
    # Independent simulated policy metadata for each branch. No inventory or
    # candidate outcome is used. Each branch gets one context, uniformly.
    assignment = np.random.default_rng(82000 + seed).integers(1, 10, 1000)
    return np.column_stack((a, assignment[a[:, 1]]))


def label(record, model):
    num, branch, mask, local, h, c = map(int, record)
    scope = "C" + str(c)
    state = model["by_context"][scope]
    kind = state["kind"]
    if local:
        return "local_only"
    if kind == "no history":
        return "no_history"
    if kind == "conflict":
        return "conflict"
    return kind + ("_missing" if h < 0 else "_bound")


def template_id(scope, tests, profile):
    return scope + "-" + tests + ("-P%02d" % profile if profile >= 0 else "-pending")


def assignments(seed, model, data=DATA):
    for record in queue(seed, data):
        num, branch, mask, local, h, c = map(int, record)
        key = "C" + str(c)
        info = model["by_context"][key]
        status = label(record, model)
        use = status.endswith(("_bound", "_missing"))
        tests = letters(mask)
        yield dict(
            case_id=num,
            branch_id=branch,
            required=tests,
            profile=h if h >= 0 else "",
            scope=key,
            stage=status,
            draft_id=template_id(key, tests, h) if use else "",
            consistent_rules=len(info["compatible"]) if use else "",
            evidence_lineages=" ".join(info["episodes"]) if use else "",
            case_result="PENDING",
        )


def summary(rows, model):
    counts = Counter()
    templates = set()
    bound = set()
    contexts = Counter()
    for _, _, mask, local, h, c in rows.tolist():
        ctx = "C" + str(c)
        kind = model["by_context"][ctx]["kind"]
        if local:
            counts["local_only"] += 1
        elif kind in ("no history", "conflict"):
            counts[kind.replace(" ", "_")] += 1
        else:
            counts[kind + ("_missing" if h < 0 else "_bound")] += 1
            templates.add((c, mask))
            contexts[ctx, "all"] += 1
            if h >= 0:
                bound.add((c, h, mask))
                contexts[ctx, "bound"] += 1
    assert sum(counts.values()) == len(rows)
    totals = {k: counts[k] for k in FIELDS}
    totals.update(
        cases=len(rows),
        distinct_bound_drafts=len(bound),
        distinct_rule_templates=len(templates),
        bound_with_any_draft=counts["unique_bound"] + counts["partial_bound"],
        templates_with_unknown_profile=counts["unique_missing"] + counts["partial_missing"],
        unique_any_profile=counts["unique_bound"] + counts["unique_missing"],
        partial_any_profile=counts["partial_bound"] + counts["partial_missing"],
    )
    return totals, contexts


def possible_questions(model, counts):
    """Maximize guaranteed number of bound, now uniquely specified drafts.

    Only existing partial contexts are eligible. Allow one explicit decision
    on a complete label, for the whole stated scope. Ties use the case count
    weighted by the model's probabilities, then the smaller distance.
    """
    rows = []
    for key, v in model["by_context"].items():
        if v["kind"] != "partial":
            continue
        ids = v["compatible"]
        for d in range(1, 5):
            allow = [j for j in ids if RULES[j].max_right_px >= d]
            deny = [j for j in ids if j not in allow]
            if not allow or not deny:
                continue
            weight = sum(v["probabilities"][j] for j in allow)
            n = counts[key, "bound"]
            a = n * int(len(allow) == 1)
            b = n * int(len(deny) == 1)
            rows.append(
                dict(
                    scope=key,
                    right_px=d,
                    remaining_if_yes=len(allow),
                    remaining_if_no=len(deny),
                    bound_if_yes=a,
                    bound_if_no=b,
                    guaranteed_bound=min(a, b),
                    expected_bound=a * weight + b * (1 - weight),
                    all_affected=counts[key, "all"],
                    including_unbound_min=counts[key, "all"] * int(len(ids) == 2),
                )
            )
    return sorted(
        rows,
        key=lambda r: (-r["guaranteed_bound"], -r["expected_bound"], r["right_px"], r["scope"]),
    )


def fingerprint(d):
    return {
        str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(d.rglob("*"))
        if p.is_file() and p != d / "freeze.json"
    }


def verify(d):
    if fingerprint(d) != load(d / "freeze.json"):
        raise ValueError("Changed draft archive")
    return True


def prepare(dest, data=DATA):
    dest.mkdir(parents=True, exist_ok=False)
    model, screened, trace, controls = training(data)
    save(dest / "model.json", model)
    save(dest / "ablations.json", controls)
    csvwrite(dest / "partitions.csv", model["partitions"])
    csvwrite(dest / "trace.csv", trace)
    transcript = load(data / "anchors.json")[0]
    with np.load(data / "anchors.npz", allow_pickle=False) as f:
        if transcript["digest"] != hashlib.sha256(f["anchor"].tobytes()).hexdigest():
            raise ValueError("Accepted reference identity changed")
    # Copy the bundle byte for byte. No new render is needed to prepare a draft.
    (dest / "anchors.npz").write_bytes((data / "anchors.npz").read_bytes())
    meta = load(ROOT / "fixture/archive.json")
    save(
        dest / "scope.json",
        dict(
            program=transcript["program"],
            inputs=transcript["inputs"],
            reference_digest=transcript["digest"],
            cairo=meta["cairo"],
            profiles=[
                dict(p, font=meta["fonts"][p["family"]]["sha256"]) for p in meta["profiles"]
            ],
        ),
    )
    manifest = load(data / "queues.json")
    view = manifest["illustration"]
    first = manifest["first"]
    stats = []
    for seed in manifest["benchmarks"] + [view]:
        snapshot = queue(seed, data)
        total, demands = summary(snapshot, model)
        questions = possible_questions(model, demands)
        best = questions[0]
        rec = dict(
            seed=seed,
            **total,
            ask=best["scope"],
            offset=best["right_px"],
            gain_bound=best["guaranteed_bound"],
            gain_all=best["including_unbound_min"],
        )
        if seed != view:
            stats.append(rec)
        if seed in (view, first):
            name = "example" if seed == view else "saved"
            listing = list(assignments(seed, model, data))
            csvwrite(dest / (name + ".csv"), listing)
            csvwrite(dest / (name + "_options.csv"), questions)
            index = {}
            for row in listing:
                k = row["draft_id"]
                if not k:
                    continue
                if k not in index:
                    s = model["by_context"][row["scope"]]
                    index[k] = dict(
                        scope=row["scope"],
                        profile=row["profile"],
                        tests=row["required"],
                        status=row["stage"],
                        rules=s["compatible"],
                        case_count=0,
                    )
                index[k]["case_count"] += 1
            save(dest / (name + "_library.json"), index)
            if seed == view:
                example = rec
            if seed == first:
                saved = rec
    csvwrite(dest / "all_queues.csv", stats)
    cols = MEASURES + ("gain_bound", "gain_all")
    means = {k: sum(r[k] for r in stats) / len(stats) for k in cols}
    intro = dict(
        screening=screened,
        queues=len(stats),
        means=means,
        unique_by_model={
            k: sum(r["kind"] == "unique" for r in t["by_context"].values())
            for k, t in dict(with_all=model, **controls).items()
        },
        example=example,
        saved=saved,
    )
    save(dest / "summary.json", intro)
    save(dest / "freeze.json", fingerprint(dest))
    return intro


if __name__ == "__main__":
    import sys

    print(prepare(Path(sys.argv[1])))
