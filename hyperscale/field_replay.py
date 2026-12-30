"""Retrospective replay of the archived four-build Linux instruction counts."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from statistics import mean, median

if __package__:
    from .field_calculus import ExecutionField, Layer
    from .field_response import Observation
else:
    from field_calculus import ExecutionField, Layer
    from field_response import Observation


RESULTS = Path(__file__).resolve().parents[1] / "kernel-system" / "results"
ROLES = {"base": "base", "source": "stack", "compiler": "locality", "change": "tuned"}
GROUPS = 7
CALIBRATION = 4


def load_groups(results=RESULTS):
    """Join the four builds by trial, image, job and matched group."""
    components = json.loads((results / "tuned/components.json").read_text())
    contrasts = components["contrasts"]
    jobs = set(contrasts["base_change"]["workloads"])
    if components["roles"] != ROLES or components["groups"] != GROUPS or len(jobs) != 35:
        raise ValueError("unexpected four-build design")
    with (results / "builds.csv").open(newline="") as data:
        images = {row["build"]: row["sha256"] for row in csv.DictReader(data)
                  if row["architecture"] == "x86_64"}
    trials = {"base": contrasts["base_change"]["baseline_ids"]}
    for role in ("source", "compiler", "change"):
        contrast = contrasts["base_" + role]
        if contrast["baseline_ids"] != trials["base"] or contrast["build"] != ROLES[role]:
            raise ValueError("unmatched baseline or build")
        trials[role] = contrast["trial_ids"]
    if any(len(ids) != GROUPS for ids in trials.values()) or len({
        trial for ids in trials.values() for trial in ids
    }) != GROUPS * len(ROLES):
        raise ValueError("expected 28 distinct trials")

    groups = [{role: {} for role in ROLES} for _ in range(GROUPS)]
    paths = {f"tuned/p{i+1:02d}-{role}": (i, role)
             for i in range(GROUPS) for role in ROLES}
    outputs = {}
    with (results / "instruction-counts.csv").open(newline="") as data:
        for row in csv.DictReader(data):
            if row["path"] not in paths:
                continue
            i, role = paths[row["path"]]
            build = ROLES[role]
            job = row["job"]
            if (row["trial"] != trials[role][i] or row["image"] != images[build]
                    or row["build"] != build or row["arch"] != "x86_64"
                    or row["suite"] != "standard"):
                raise ValueError(f"mismatched trial or image in {row['path']}")
            if job == "noop" and row["control"] == "1":
                continue
            cell = groups[i][role]
            if (job not in jobs or job in cell or row["control"] != "0"
                    or int(row["kernel"]) <= 0 or not row["output"]
                    or outputs.setdefault(job, row["output"]) != row["output"]):
                raise ValueError(f"invalid or duplicate result for {job} in {row['path']}")
            cell[job] = int(row["kernel"])
    if any(counts.keys() != jobs for group in groups for counts in group.values()):
        raise ValueError("incomplete matched group")
    return groups


def percent(count, base):
    return Fraction(100 * (count - base), base)


def combined(group):
    return percent(sum(group["change"].values()), sum(group["base"].values()))


def interaction(group, job):
    """Excess combined cost as a fraction of baseline, in percentage points."""
    def count(role):
        return sum(group[role].values()) if job == "all" else group[role][job]

    extra = count("change") - count("source") - count("compiler") + count("base")
    return Fraction(100 * extra, count("base"))


def fit(groups):
    """Freeze per-workload medians and maximum deviations on earlier groups."""
    center, radius = {}, {}
    for job in groups[0]["base"]:
        values = [interaction(group, job) for group in groups]
        center[job] = median(values)
        radius[job] = max(abs(value - center[job]) for value in values)
    return center, radius


@dataclass(frozen=True)
class Forecast:
    additive: Fraction
    output: Observation
    jobs: dict[str, Fraction]


def forecast(base, source, compiler, center, radius):
    """Predict the combined build using only the other three builds and prior fit."""
    if not base or any(d.keys() != base.keys() for d in (source, compiler, center, radius)):
        raise ValueError("forecast requires aligned workloads")
    field = ExecutionField()
    field.add_node("suite", Layer.OBSERVABLE, "suite cost change in percent")
    total = sum(base.values())
    seeds, factors = {}, {}
    for job, baseline in base.items():
        field.add_node(job, Layer.OBSERVABLE, job)
        field.connect(job, "suite", "baseline share", Fraction(baseline, total))
        for role, counts in (("source", source), ("compiler", compiler)):
            node = f"{role}/{job}"
            field.add_node(node, Layer.DATA, role)
            field.connect(node, job, "component")
            seeds[node] = percent(counts[job], baseline)
        # Inject any interaction at the workload node itself.
        factors[job] = {job: radius[job]}
    model = field.linear()
    additive = model.solve(seeds)["suite"]
    seeds.update(center)
    predicted = model.solve(seeds)
    projected = model.observe(seeds, {"suite": 1}, factors=factors)
    if projected.value != predicted["suite"]:
        raise ArithmeticError("adjoint disagrees with forward prediction")
    return Forecast(additive, projected, {j: predicted[j] for j in base})


def check_interactions(groups, results=RESULTS):
    """Recompute each published workload and suite interaction to CSV precision."""
    jobs = set(groups[0]["base"]) | {"all"}
    with (results / "interaction.csv").open(newline="") as data:
        for row in csv.DictReader(data):
            job = row["job"]
            if job in ("non_monitor", "kernel_plus_user"):
                continue
            if job not in jobs:
                raise ValueError(f"unexpected or duplicate interaction for {job}")
            jobs.remove(job)
            for i, group in enumerate(groups, 1):
                expected = Fraction(row[f"group_{i}"])
                if abs(interaction(group, job) - expected) > Fraction(1, 2_000_000_000):
                    raise ValueError(f"interaction mismatch in group {i} for {job}")
    if jobs:
        raise ValueError("missing interaction rows")


def replay(groups):
    """Score the frozen forecast and a one-measurement policy on later groups."""
    if len(groups) != GROUPS:
        raise ValueError("expected seven matched groups")
    earlier = groups[:CALIBRATION]
    center, radius = fit(earlier)
    suite_bias = median(interaction(g, "all") for g in earlier)
    historical = median(combined(g) for g in earlier)
    rows = []
    errors = {}
    for i, group in enumerate(groups[CALIBRATION:], CALIBRATION + 1):
        base = group["base"]
        pred = forecast(base, group["source"], group["compiler"], center, radius)
        ranked = pred.output.rank()
        selected, reduction = ranked[0] if ranked else (None, 0)
        # Only now reveal the fourth build for scoring and the simulated measurement.
        observed = group["change"]
        truth = combined(group)
        residuals = {j: percent(observed[j], base[j]) - pred.jobs[j] for j in base}
        revised = {j: pred.output.value + pred.output.sensitivity[j] * residuals[j]
                   for j in base}
        forecasts = {
            "zero": Fraction(0),
            "historical_median": historical,
            "additive": pred.additive,
            "suite_correction": pred.additive + suite_bias,
            "workload_corrections": pred.output.value,
            "one_measurement": revised.get(selected, pred.output.value),
            "largest_job": revised[max(base, key=lambda j: (base[j], j))],
        }
        for label, value in forecasts.items():
            errors.setdefault(label, []).append(abs(value - truth))
        # Expected absolute error for a uniformly sampled job, averaged exactly.
        uniform = mean(abs(value - truth) for value in revised.values())
        errors.setdefault("uniform_one_measurement", []).append(uniform)
        rows.append({
            "group": i, "actual_pct": truth, "forecast_pct": forecasts,
            "chosen_job": selected, "radius_pp": pred.output.radius,
            "radius_removed_pp": reduction, "uniform_mae_pp": uniform,
            "jobs_outside_range": sum(abs(err) > radius[j] for j, err in residuals.items()),
            "suite_in_range": abs(pred.output.value - truth) <= pred.output.radius,
        })
    return {
        "calibration_groups": CALIBRATION, "workloads": len(center),
        "groups": rows, "mae_pp": {k: mean(v) for k, v in errors.items()},
    }


def split_sensitivity(groups):
    """Repeat the fixed rule for every four-group subset. Splits overlap."""
    runs = []
    for subset in combinations(range(len(groups)), CALIBRATION):
        order = [*subset, *(i for i in range(len(groups)) if i not in subset)]
        runs.append(replay([groups[i] for i in order])["mae_pp"])
    return {
        "splits": len(runs),
        "mae_pp": {k: mean(run[k] for run in runs) for k in runs[0]},
        "one_measurement_beats_history": sum(
            run["one_measurement"] < run["historical_median"] for run in runs
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print results as JSON")
    parser.add_argument("--all-splits", action="store_true",
                        help="repeat scoring on all 35 overlapping four/three splits")
    args = parser.parse_args()
    groups = load_groups()
    report = replay(groups)
    check_interactions(groups)
    if args.all_splits:
        report["sensitivity"] = split_sensitivity(groups)
    if args.json:
        print(json.dumps(report, indent=2, default=float, allow_nan=False))
        return
    print("Linux kernel guest instruction counts | retrospective four-build replay")
    print("35 workloads | fit groups 1-4 | score groups 5-7 | 252 interaction checks passed")
    print("Group    Actual   Additive   Corrected   After one   Selected job   Outside range")
    for row in report["groups"]:
        p = row["forecast_pct"]
        print(f"{row['group']:5d} {float(row['actual_pct']):8.3f}% "
              f"{float(p['additive']):9.3f}% {float(p['workload_corrections']):10.3f}% "
              f"{float(p['one_measurement']):10.3f}%   {str(row['chosen_job']):14s}"
              f"{row['jobs_outside_range']:3d}/35")
    print("\nMean absolute suite error (percentage points)")
    for label, score in report["mae_pp"].items():
        print(f"  {label:25s} {float(score):.6f}")
    if args.all_splits:
        analysis = report["sensitivity"]
        print(f"\nMean across {analysis['splits']} overlapping splits")
        for label, score in analysis["mae_pp"].items():
            print(f"  {label:25s} {float(score):.6f}")
        print(f"Selected measurement beats history in "
              f"{analysis['one_measurement_beats_history']} splits")


if __name__ == "__main__":
    main()
