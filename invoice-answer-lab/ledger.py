"""A read-only snapshot of the illustrative invoice queue. No truth labels here."""

import csv
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from extract import read_csv

ROOT = Path(__file__).resolve().parent
CONTEXT = "C8"
VERSION = "screen-billing-card-v1"
SOURCE = "original-incident"
AMOUNTS = "ABCD"


def cell(profile, amt):
    return f"P{profile:02d}-{amt}"


CELLS = tuple(cell(i, a) for i in range(24) for a in AMOUNTS)
ALL = frozenset(CELLS)
FOCAL = cell(17, "A")
SAME = frozenset(cell(17, a) for a in AMOUNTS)


def save_json(path, obj):
    path.write_text(
        json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )


def write_rows(path, entries):
    entries = iter(entries)
    first = next(entries)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(first))
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(entries)


@dataclass(frozen=True)
class Case:
    number: int
    branch: int
    context: str
    local: bool
    profile: int | None
    amounts: str

    @property
    def eligible(self):
        return self.context == CONTEXT and not self.local

    @property
    def needs(self):
        if not self.eligible or self.profile is None:
            return frozenset()
        return frozenset(cell(self.profile, a) for a in self.amounts)


def load(folder=ROOT / "input"):
    rows = []
    numbered = set()
    branches = {}
    for r in read_csv(folder / "queue.csv"):
        p = r["profile"]
        a = r["amounts"]
        if not (
            r["local"] in ("0", "1")
            and a
            and "".join(sorted(set(a))) == a
            and set(a) <= set(AMOUNTS)
        ):
            raise ValueError("Unknown amount or local status")
        if p and p not in {str(i) for i in range(24)}:
            raise ValueError("Invalid profile")
        c = Case(
            int(r["case_id"]),
            int(r["branch"]),
            r["context"],
            r["local"] == "1",
            int(p) if p else None,
            a,
        )
        if c.number in numbered or c.context not in {f"C{i}" for i in range(1, 10)}:
            raise ValueError("Invalid context or duplicate case")
        info = (c.context, c.profile)
        if branches.setdefault(c.branch, info) != info:
            raise ValueError("Contradictory branch metadata")
        numbered.add(c.number)
        rows.append(c)
    return tuple(rows)


def uses(rows):
    return Counter(x for r in rows for x in r.needs)


def describe(rows):
    group = [r for r in rows if r.eligible]
    complete = [r for r in group if r.profile is not None]
    same = [r for r in complete if r.profile == 17]
    return dict(
        total=len(rows),
        this_context=sum(r.context == CONTEXT for r in rows),
        eligible=len(group),
        other_scopes=sum(r.context != CONTEXT for r in rows),
        other_indirect=sum(r.context == "C4" and not r.local for r in rows),
        local_exclusions=sum(r.context == CONTEXT and r.local for r in rows),
        branches=len({r.branch for r in group}),
        known=len(complete),
        missing=len(group) - len(complete),
        known_branches=len({r.branch for r in complete}),
        known_profiles=len({r.profile for r in complete}),
        amount_requests=sum(len(r.needs) for r in group),
        cells=len(uses(rows)),
        profile_rows=len(same),
        same_branches=len({r.branch for r in same}),
        requires_a=sum("A" in r.amounts for r in same),
        only_a=sum(r.amounts == "A" for r in same),
    )


def verify_archived(folder=ROOT / "input"):
    # Each measured output is indexed by its complete setup and amount.
    # The mask identifies which of the 20 candidate rules accept this output.
    data = read_csv(folder / "archived_positions.csv")
    seen = set()
    for row in data:
        key = cell(int(row["profile"]), row["amount"])
        px = int(row["right_px"])
        expect = sum(1 << i for i in range(20) if i % 5 >= px)
        if (key, px) in seen or expect != int(row["rule_votes"]):
            raise ValueError("Inconsistent archived position")
        seen.add((key, px))
    if seen != {(k, d) for k in ALL for d in [1, 2]}:
        raise ValueError("Incomplete set of archived positions")
    return len(seen)
