"""Apply one hypothetical, scoped policy clarification to copies of pending drafts."""

import sys
from collections import defaultdict
from pathlib import Path

from drafts import assignments, verify
from learn import clarify
from shared import DATA, ROOT, csvwrite, load, save


def index(rows):
    lookup = defaultdict(list)
    for item in rows:
        if item["draft_id"]:
            lookup[item["scope"]].append(item)
    return lookup


def delta(model, lookup, key, distance, accepted):
    source = (
        "simulated policy " + key + " " + str(distance) + "px " + ("yes" if accepted else "no")
    )
    updated = clarify(model, key, distance, accepted, source)
    old = model["by_context"][key]
    new = updated["by_context"][key]
    if new["kind"] == "conflict":
        raise ValueError("Clarification contradicts the existing policy evidence")
    if old["compatible"] == new["compatible"]:
        return updated, []
    edits = []
    for row in lookup.get(key, []):
        status = new["kind"] + ("_missing" if row["profile"] == "" else "_bound")
        edits.append(
            dict(
                row,
                stage=status,
                consistent_rules=len(new["compatible"]),
                evidence_lineages=" ".join(new["episodes"]),
            )
        )
    return updated, edits


def run(frozen, dest, data=DATA):
    dest.mkdir(parents=True, exist_ok=False)
    verify(frozen)
    model = load(frozen / "model.json")
    choice = load(frozen / "summary.json")["example"]
    key, d = choice["ask"], choice["offset"]
    seed = choice["seed"]
    entries = list(assignments(seed, model, data))
    lookup = index(entries)
    result = []
    for answer in (True, False):
        updated, edits = delta(model, lookup, key, d, answer)
        # Independently rebuild the whole queue. Every other case stays unchanged.
        by = {r["case_id"]: r for r in entries}
        by.update({r["case_id"]: r for r in edits})
        assert list(by.values()) == list(assignments(seed, updated, data))
        assert all(i["case_result"] == "PENDING" for i in by.values())
        csvwrite(dest / ("if_accepted.csv" if answer else "if_rejected.csv"), edits)
        result.append(
            dict(
                context=key,
                px=d,
                accepted=answer,
                affected=len(edits),
                bound=sum(r["stage"] == "unique_bound" for r in edits),
                still_pending=len(by),
                rules=updated["by_context"][key]["compatible"],
            )
        )
    save(dest / "impact.json", result)
    return result


if __name__ == "__main__":
    print(run(ROOT / "frozen", Path(sys.argv[1])))
