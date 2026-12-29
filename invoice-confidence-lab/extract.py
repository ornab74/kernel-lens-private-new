"""Optional rebuild using the earlier invoice-intent-lab and its NumPy dependency."""

import sys
from pathlib import Path


def export(previous, folder):
    sys.path.insert(0, str(previous.resolve()))
    from collections import Counter

    import numpy as np
    from drafts import queue, verify
    from learn import eligible, observed, screen
    from shared import DATA, csvread, csvwrite, load, save

    frozen = previous / "frozen"
    verify(frozen)
    folder.mkdir(parents=True, exist_ok=True)
    model = load(frozen / "model.json")
    epochs = load(DATA / "history_info.json")
    rows, screened = screen(csvread(DATA / "episodes.csv"), epochs["cutoff"])
    with np.load(DATA / "episodes.npz", allow_pickle=False) as f:
        actual = observed(rows, f["pairs"])
    evidence = []
    for pair in actual:
        row = pair[0]
        evidence.append(
            dict(
                scope=row["scope"],
                family=row["lineage"],
                available=int(row["known_on"]),
                ruling=row["decision"],
                applicable=sorted(eligible(pair)),
            )
        )
    ctx = load(DATA / "contexts.json")
    for c in ctx:
        bound = set(range(20))
        for e in evidence:
            if e["scope"] == c["key"]:
                bound.intersection_update(e["applicable"])
        assert sorted(bound) == model["by_context"][c["key"]]["compatible"]
    save(
        folder / "evidence.json",
        dict(
            contexts=ctx,
            rules=model["rule_language"],
            cut=epochs["cutoff"],
            screened=screened,
            episodes=evidence,
        ),
    )
    pending = [
        dict(
            case_id=r["case_id"],
            branch=r["branch_id"],
            scope=r["scope"],
            local=int(r["stage"] == "local_only"),
            known_setup=int(r["profile"] != ""),
        )
        for r in csvread(frozen / "example.csv")
    ]
    csvwrite(folder / "pending.csv", pending)
    seeds = load(DATA / "queues.json")
    aggregate = []
    for seed in seeds["benchmarks"] + [seeds["illustration"]]:
        pop = Counter()
        setups = Counter()
        branches = {c["key"]: set() for c in ctx}
        for _, branch, mask, local, profile, c in queue(seed).tolist():
            if not local:
                k = "C" + str(c)
                pop[k] += 1
                setups[k] += int(profile >= 0)
                branches[k].add(branch)
        for k in sorted(pop):
            aggregate.append(
                dict(
                    queue=seed,
                    example=int(seed == seeds["illustration"]),
                    scope=k,
                    shared=pop[k],
                    known=setups[k],
                    branches=len(branches[k]),
                )
            )
    csvwrite(folder / "other_queues.csv", aggregate)
    # Omitted from the planner. These alternative later requirements are for auditing only.
    truth = load(previous / "fixture/audit_truth.json")
    audit = folder.parent / "retrospective"
    audit.mkdir(parents=True, exist_ok=True)
    save(audit / "variants.json", truth)
    # Each later output is summarized by which of the 20 image rules accept
    # it. The original exercise stored the measured fields and separate grades.
    from experiment import committed_outputs
    from previous_rules import answers, language

    refs, bank = committed_outputs(frozen, DATA)
    rules = language()
    images = []
    for h in range(24):
        for j, letter in enumerate("ABCD"):
            for kind, planes in bank.items():
                ok = answers(refs[h, j], planes[h, j])
                mask = sum(1 << i for i, candidate in enumerate(rules) if candidate in ok)
                images.append(dict(profile=h, amount=letter, output=kind, acceptance_mask=mask))
    csvwrite(audit / "image_votes.csv", images)
    original = csvread(previous / "results/graded.csv")
    csvwrite(
        audit / "scores.csv",
        [
            {
                k: r[k]
                for k in (
                    "scope",
                    "profile",
                    "invoice",
                    "variant",
                    "desired",
                    "without_exception",
                    "silent_change",
                )
            }
            for r in original
        ],
    )
    print(len(evidence), "episodes", len(pending), "queue rows")


if __name__ == "__main__":
    export(Path(sys.argv[1]), Path(sys.argv[2]))
