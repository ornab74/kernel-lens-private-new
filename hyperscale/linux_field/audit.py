"""Cross-check forecasts directly from raw counters, without the graph solver."""

import argparse
import csv
from decimal import Decimal as D, localcontext
from itertools import permutations
import json
from pathlib import Path
from statistics import median


HERE = Path(__file__).resolve().parent
SYSTEM = HERE.parents[1] / "kernel-system"
PAIRS = 8


def load(path):
    return json.loads(path.read_text(), parse_float=D)


def counts(directory):
    with (directory / "counters.csv").open(newline="") as f:
        rows = [list(map(int, row)) for row in csv.reader(f)]
    names = [line.split()[1] for line in (directory / "serial.txt").read_text().splitlines()
             if line.startswith("RESULT ")]
    if ([i for i, _, _ in rows] != list(range(1, 37)) or len(set(names)) != 36
            or len(names) != 36 or names[0] != "noop"):
        raise ValueError(f"bad interval ordering in {directory}")
    return {j: D(k) for j, (_, k, _) in zip(names[1:], rows[1:], strict=True)}


def check(actual, expected, tolerance=D("1e-11")):
    if abs(actual - expected) > tolerance:
        raise ValueError(f"disagreement between {actual} and {expected}")


def ratio(t, b):
    return 100 * (t / b - 1)


def pairing_sensitivity(references, targets, estimates, history):
    """Vary only the assignment of candidate guests. A positive gap favors the field."""
    n = len(references)
    gaps = [[abs(history - ratio(t, b)) - 100 * abs(t - e) / b for t in targets]
            for b, e in zip(references, estimates, strict=True)]
    observed = [row[i] for i, row in enumerate(gaps)]
    omitted = [(sum(observed) - value) / (n - 1) for value in observed]
    alternatives = [sum(gaps[i][j] for i, j in enumerate(order)) / n
                    for order in permutations(range(n))]
    # Ignore numerical ties beyond the precision published in scores.json.
    return {"assignments": len(alternatives),
            "assignments_favoring_field": sum(round(gap, 12) > 0 for gap in alternatives),
            "assignment_gap_range_pp": [min(alternatives), max(alternatives)],
            "omit_one_pair_gap_range_pp": [min(omitted), max(omitted)]}


def evaluate(dest):
    fields = load(dest / "fields.json")
    archive = [[counts(SYSTEM / "logs/tuned" / f"p{i:02d}-{role}") for i in range(1, 8)]
               for role in ("base", "change")]
    before, after = archive
    historical = median(ratio(sum(t.values()), sum(b.values())) for b, t in zip(before, after))
    jobs = list(before[0])
    bmean, tmean = [{j: sum(row[j] for row in group) / len(group) for j in jobs}
                    for group in archive]
    # Refit in instruction units with Decimal, using the measured profile tables.
    shares = {}
    for job in jobs:
        a, b = [fields[key]["hits"][job] for key in ("base", "tuned")]
        shares[job] = {
            c: D(min(10**6 * row[c] // sum(row.values()) for row in (a, b))) / 10**6
            for c in a.keys() & b.keys() if c != "unknown"}
    channels = sorted({c for row in shares.values() for c in row if row[c]})
    samples = [(j, x[j] - bmean[j], y[j] - tmean[j])
               for x, y in zip(before, after) for j in jobs]
    penalty = sum(dx**2 for _, dx, _ in samples) / len(channels)
    slopes = {}
    for c in channels:
        xy = sum(shares[j].get(c, 0) * dx * dy for j, dx, dy in samples)
        xx = sum(shares[j].get(c, 0) * dx**2 for j, dx, _ in samples)
        slopes[c] = xy / (xx + penalty) if xx + penalty else D(0)
    gains = {j: sum(shares[j].get(c, 0) * slopes[c] for c in channels) for j in jobs}
    forecasts = load(dest / "predictions.json")["forecasts"]
    scores = load(dest / "scores.json")
    references, targets, estimates = [], [], []
    errors = {"field": [], "historical_median": [], "count_mean": []}
    for i, pred, row in zip(range(1, PAIRS + 1), forecasts, scores["rows"], strict=True):
        baseline = counts(dest / "base" / f"{i:02d}")
        estimate = {j: tmean[j] + gains[j] * (baseline[j] - bmean[j]) for j in jobs}
        if estimate.keys() != pred["estimated"].keys() or baseline.keys() != estimate.keys():
            raise ValueError("unmatched workload panel")
        for j in jobs:
            check(estimate[j], pred["estimated"][j], D("0.000001"))
        candidate = counts(dest / "tuned" / f"{i:02d}")
        if candidate.keys() != estimate.keys():
            raise ValueError("unmatched candidate panel")
        b, t, e = (sum(data.values()) for data in (baseline, candidate, estimate))
        check(b, pred["reference"])
        check(e, pred["total"], D("0.000001"))
        references.append(b)
        targets.append(t)
        estimates.append(e)
        truth = ratio(t, b)
        check(truth, row["observed_pct"])
        for key, value in (("field", ratio(e, b)), ("historical_median", historical),
                           ("count_mean", ratio(sum(tmean.values()), b))):
            check(value, row["predictions_pct"][key])
            errors[key].append(abs(value - truth))
            check(errors[key][-1], row["errors_pp"][key])
    averages = {key: sum(values) / PAIRS for key, values in errors.items()}
    for key, value in averages.items():
        check(value, scores["summary"]["mae_pp"][key])
    return {"workload_forecasts_checked": len(jobs) * PAIRS, "mae_pp": averages,
            "median_observed_pct": median(ratio(t, b) for b, t in zip(references, targets)),
            **pairing_sensitivity(references, targets, estimates, historical)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dest", type=Path, nargs="?", default=HERE / "results")
    with localcontext(prec=50):
        print(json.dumps(evaluate(cli.parse_args().dest), indent=2,
                         default=lambda d: round(float(d), 12)))
