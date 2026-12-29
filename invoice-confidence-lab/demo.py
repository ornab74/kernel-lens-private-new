"""Local demonstration of question selection on the same synthetic queue."""

from argparse import ArgumentParser

from advice import Snapshot
from belief import flags
from choice import Question, preview


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--objective",
        choices=["robust", "posterior", "uniform", "movement_yes_no", "old", "decisions"],
        default="robust",
    )
    parser.add_argument(
        "--mix",
        type=float,
        default=0.0,
        help="Weight on local uniform rules in posterior mode, from 0 to 1",
    )
    parser.add_argument(
        "--scope", nargs="+", help="Restrict eligible invoice contexts, for instance C9"
    )
    parser.add_argument(
        "--answer",
        help="Simulate a reply to the selected question. Does not save or send anything.",
    )
    parser.add_argument(
        "--whole-scope",
        action="store_true",
        help="Simulate that the answer is valid for the named scope",
    )
    parser.add_argument(
        "--authorized",
        action="store_true",
        help="Simulate an answer from the relevant policy owner",
    )
    parser.add_argument("--unit", choices=["shared", "branches", "known"], default="shared")
    parser.add_argument(
        "--billing-usable",
        type=float,
        default=1,
        help="Hypothetical probability of an applicable C8 reply",
    )
    args = parser.parse_args()
    s = Snapshot.load()
    if not 0 <= args.mix <= 1 or not 0 <= args.billing_usable <= 1:
        parser.error("Weights must lie in [0,1]")
    if args.mix and args.objective != "posterior":
        parser.error("--mix requires --objective posterior")
    if args.scope and not set(args.scope) <= set(s.ids):
        parser.error("Invalid scope key")
    print("Synthetic invoice exercise. No live decisions or messages.")
    for row in flags(s.data, s.allowed, s.ids):
        if row["alarm"]:
            print(
                f"{row['scope']}  {row['top_mass']:.4%} top rule   {row['episodes']} local decisions   {row['compatible']} plausible rules"
            )
    usable = {r["question"]: args.billing_usable for r in s.ranking() if r["scope"] == "C8"}
    choice = s.top(
        mode=args.objective,
        mix=args.mix,
        access=args.scope,
        dimension=args.unit,
        probability=usable,
    )
    if not choice:
        print("No informative, eligible question.")
        return
    print("Selected", choice["question"], "under", args.objective, "using", args.unit)
    print(choice["prompt"])
    print(choice["cases"], "eligible cases in", choice["branches"], "branches.")
    if args.answer is None:
        print("No reply simulated. All cases pending.")
        return
    q = Question(choice["scope"], choice["field"])
    test = preview(
        q,
        args.answer,
        s.data,
        s.allowed,
        s.cases,
        verified=args.authorized,
        all_setups=args.whole_scope,
    )
    print(test["status"])
    print("Cases with a refined requirement", len(test["impacted"]))
    print("Remaining rule IDs", test["remaining"])
    print("Cases closed 0")


if __name__ == "__main__":
    main()
