"""Provide a readable, one-row-per-case export of the supplementary illustration."""

import sys
from pathlib import Path

from learn import RULES
from runtime import Book
from shared import ROOT, csvwrite

NEXT = {
    "unique_bound": "Observe the current build",
    "partial_bound": "Clarify the permitted movement or retain partial checks",
    "unique_missing": "Confirm the rendering profile",
    "partial_missing": "Confirm the profile and clarify the movement limit",
    "no_history": "Obtain direct evidence for this context",
    "local_only": "Review locally",
    "conflict": "Reconcile conflicting evidence",
}


def records(source=ROOT / "frozen"):
    book = Book.read(source)
    for n, row in book.rows.items():
        spec = book.model["by_context"][row["scope"]]
        ctx = spec["context"]
        known = row["profile"] != ""
        environment = book.config["profiles"][int(row["profile"])] if known else None
        has_draft = bool(row["draft_id"])
        options = [RULES[j] for j in spec["compatible"]] if has_draft else []
        if has_draft:
            assert all(
                r.comparison == "full image" and not r.preview_permitted for r in options
            )
        c9 = has_draft and row["scope"] == "C9"
        yield dict(
            case_id=n,
            branch_id=row["branch_id"],
            stage=row["stage"],
            next_step=NEXT[row["stage"]],
            policy_context=ctx["key"],
            medium=ctx["medium"],
            layout=ctx["layout"],
            feed=ctx["feed"],
            revision=ctx["revision"],
            amount_codes=row["required"],
            invoice_totals=" | ".join(
                book.config["inputs"]["ABCD".index(ch)] for ch in row["required"]
            ),
            font=environment["family"] if known else "",
            size_px=environment["px"] if known else "",
            template=row["draft_id"],
            required_image="Complete matching amount" if has_draft else "",
            possible_max_right_px=" or ".join(str(r.max_right_px) for r in options),
            historical_episodes=row["evidence_lineages"],
            C9_if_yes_max_px=2 if c9 else "",
            C9_if_no_max_px=1 if c9 else "",
            case_result=row["case_result"],
        )


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    if dest.exists():
        raise FileExistsError(dest)
    csvwrite(dest, list(records()))
