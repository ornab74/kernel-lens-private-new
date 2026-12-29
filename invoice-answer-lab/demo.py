"""Explore simulated invoice claims and the independent evidence boundary."""

from argparse import ArgumentParser
from collections import Counter
from check import assess
from ledger import ROOT, load
from scenarios import examples
from extract import read_csv


def main():
    packets = examples()
    args = ArgumentParser(description=__doc__)
    args.add_argument("scenario", choices=sorted(packets), nargs="?", default="reply_only")
    args.add_argument("--case", type=int, default=2, help="Illustrative case ID, for example 2")
    args.add_argument("--compare", action="store_true", help="Show every recorded scenario")
    options = args.parse_args()
    rows = load()
    chosen = next((c for c in rows if c.number == options.case), None)
    if chosen is None:
        args.error("Case is outside this queue")
    print("Simulated invoice study. No writes or approvals. All 8,285 cases are pending.")
    print("Proposed maximum right shift of 1 px for a complete, correct on-screen total.")
    if options.compare:
        for key, packet in packets.items():
            result = assess(packet)
            print(f"{key:32s} {result.status:26s} {len(result.ids(rows)):3d} placement drafts")
        return
    result = assess(packets[options.scenario])
    print("Scenario", options.scenario)
    print("Local limits still possible", sorted(result.local))
    print("Independent decision", result.status)
    if result.challenged:
        print("Contradicting target(s)", ", ".join(result.challenged))
    if result.skipped:
        print("Excluded records", result.skipped)
    print("Complete placement drafts", len(result.ids(rows)))
    counts = Counter(result.explain(c) for c in rows if c.eligible)
    print("Outcomes within the 940 potentially relevant rows", dict(counts))
    print(
        "Case",
        chosen.number,
        "in",
        chosen.context,
        "using",
        sorted(chosen.needs) or "no eligible setup",
    )
    print("Case disposition", result.explain(chosen))
    if result.explain(chosen) == "DRAFT_LIMIT":
        families = dict(result.dependencies)
        print("Dependencies", sorted(set().union(*(families[k] for k in chosen.needs))))
    print("Cases closed 0")
    print("Separate example of ML review order for a release note about amount B")
    visits = read_csv(ROOT / "results/review_order.csv")
    print(
        "Then, only while prior checks agree",
        "  ".join(r["cell"] for r in visits if r["release_note"] == "amount-B"),
    )


if __name__ == "__main__":
    main()
