"""Counterfactual scope and source checks for a fixed invoice requirement.

The checker only sees the records presented to it. Later exception labels
are examined by the stress audit separately. No production state changes.
"""

from collections import Counter
from dataclasses import replace
from ledger import (
    ROOT,
    describe,
    load,
    save_json,
    write_rows,
    uses,
    verify_archived,
    SOURCE,
    VERSION,
)
from scenarios import examples, reviewed, change_rule
from check import assess
from simulated_history import freeze, audit, segments, varied


def receipt(group, snapshot):
    status = Counter(snapshot.explain(r) for r in group)
    return dict(
        decision=snapshot.status,
        local_limits=" ".join(map(str, sorted(snapshot.local))) or "none",
        objections=" ".join(snapshot.challenged),
        ignored=snapshot.skipped,
        independently_supported_cells=len(snapshot.covered),
        complete_placement_drafts=status["DRAFT_LIMIT"],
        partial_coverage=status["PARTIAL"],
        eligible_held=len(group) - status["DRAFT_LIMIT"],
        cases_closed=0,
    )


def catalogue(rows, path):
    group = [c for c in rows if c.eligible]
    inputs = examples()
    results = {k: assess(v) for k, v in inputs.items()}
    scenarios = [dict(scenario=k, **receipt(group, result)) for k, result in results.items()]
    write_rows(path / "scenarios.csv", scenarios)
    all_ok = results["independent_catalogue"]
    held = results["withdraw_one_ruling"]
    removed = all_ok.ids(group) - held.ids(group)
    # Draft evidence is retained even for these hypothetical approvals.
    deps = dict(all_ok.dependencies)

    def trace(c):
        evidence = sorted(set().union(*(deps[key] for key in c.needs)))
        return dict(
            case_id=c.number,
            branch=c.branch,
            context=c.context,
            local_only=int(c.local),
            profile=c.profile if c.profile is not None else "",
            amounts=c.amounts,
            required_billing_cells=" ".join(sorted(c.needs)),
            reply_only=results["reply_only"].explain(c),
            wrong_at_origin=results["wrong_at_origin"].explain(c),
            first_repair_only=results["first_only"].explain(c),
            one_target_cell=results["single_amount"].explain(c),
            one_verified_profile=results["profile_only"].explain(c),
            independent_catalogue=all_ok.explain(c),
            catalogue_dependencies=" ".join(evidence),
            after_withdrawal=held.explain(c),
            lost_draft=int(c.number in removed),
            case_status="PENDING",
        )

    write_rows(path / "case_impact.csv", map(trace, rows))
    # The archived synthetic catalogue evaluates every cell, but only a
    # subset is required by this pending snapshot. Confirm the distinction.
    need = frozenset(uses(rows))
    sufficient = assess(reviewed(targets=need))
    assert sufficient.ids(group) == all_ok.ids(group)
    assert all(
        not results[name].ids(group)
        for name in (
            "reply_only",
            "first_only",
            "wrong_at_origin",
            "same_setup_exception",
            "other_setup_exception",
        )
    )
    return dict(
        pending=len(rows),
        eligible=len(group),
        clause_only=len(all_ok.ids(rows)),
        revoked=len(removed),
        counts={s["scenario"]: s["complete_placement_drafts"] for s in scenarios},
        source_key=SOURCE,
        scope=VERSION,
        cases_closed=0,
    )


def withdrawal_audit(group, demand, path):
    base = reviewed()
    supported = assess(base).ids(group)
    records = []
    # Exhaustive trial. Withdraw one of the two answers from each of
    # the requested cells. All dependencies are recomputed from scratch.
    for key in sorted(demand):
        needs = {r.number for r in group if key in r.needs}
        for px in (1, 2):
            evidence = tuple(r for r in base.rulings if (r.subject, r.move) != (key, px))
            updated = assess(replace(base, rulings=evidence)).ids(group)
            if supported - updated != needs or updated - supported:
                raise ValueError("Withdrawal leaked across case boundaries")
            records.append(
                dict(
                    cell=key,
                    withdrawn_ruling_px=px,
                    before=len(supported),
                    lost=len(needs),
                    retained=len(updated),
                    affected_case_ids=" ".join(map(str, sorted(needs))),
                )
            )
    write_rows(path / "withdrawals.csv", records)
    return dict(
        trials=len(records),
        fewest_lost=min(r["lost"] for r in records),
        most_lost=max(r["lost"] for r in records),
    )


def hidden_audit(group, demand, frozen, path):
    # Uniform single-exception experiment. Identical initial prediction and
    # claim. Only the independent target decisions can distinguish the worlds.
    pairs = sorted(demand)
    forecasts, big, _, _, _ = frozen
    rankings = {"busiest": big[:5]}
    for cue in sorted(segments(demand)):
        rankings["model-" + cue] = forecasts["example", cue].checks
        rankings["varied-" + cue] = varied(cue, demand)
    cases = []
    for name, order in rankings.items():
        checked = frozenset(order)
        records = reviewed(targets=checked)
        possible = assess(records).ids(group)
        exposed = 0
        false = 0
        caught = 0
        for key in pairs:
            # A hypothetical policy exception in one location. An audit of
            # that cell would allow +2, contradicting the proposed maximum.
            if key in checked:
                report = assess(change_rule(records, key, 3))
                assert report.status == "SCOPE_CHALLENGE"
                actual = report.ids(group)
                caught += 1
            else:
                actual = possible
                exposed += demand[key]
            false += sum(r.number in actual and key in r.needs for r in group)
        cases.append(
            dict(
                order=name,
                reviewed=" ".join(order),
                single_exceptions=len(pairs),
                detected=caught,
                missed=len(pairs) - caught,
                unsupported_if_fill_everywhere=exposed,
                incorrect_if_only_proved=false,
                complete_drafts_if_five_match=len(possible),
            )
        )
    write_rows(path / "single_exception.csv", cases)
    assert {v["incorrect_if_only_proved"] for v in cases} == {0}
    assert {v["detected"] for v in cases} == {5}
    # In the separate stale-catalogue example, the authoritative notice of
    # an exception and the reviewed outcomes have BOTH failed to arrive.
    # No function of the presented records can identify this change.
    k = big[0]
    all_ok = assess(reviewed()).ids(group)
    impacted = sum(r.number in all_ok and k in r.needs for r in group)
    return dict(
        checks=5,
        eligible_cells=len(pairs),
        misses=len(pairs) - 5,
        schedules=len(cases),
        stale_at=k,
        stale_exposed=impacted,
    )


def run(dest, folder=ROOT / "input"):
    dest.mkdir(parents=True, exist_ok=False)
    data = load(folder)
    summary = dict(
        inventory=describe(data), archived_positions=verify_archived(folder), simulation=True
    )
    demand = uses(data)
    group = [r for r in data if r.eligible and r.profile is not None]
    summary["eligibility"] = catalogue(data, dest)
    summary["withdrawal"] = withdrawal_audit(group, demand, dest)
    fitted = freeze(demand, dest)
    summary["rare_exception"] = hidden_audit(group, demand, fitted, dest)
    audit(demand, *fitted, dest)
    save_json(dest / "summary.json", summary)
    return summary


if __name__ == "__main__":
    import sys
    from pathlib import Path

    print(run(Path(sys.argv[1])))
