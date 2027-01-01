"""Predeclared, block-aware analysis for the cold-build experiment."""

from collections import defaultdict
from hashlib import sha256
from math import ceil, fsum
from statistics import median

from .design import RECIPES, RELEASES, SEED, require, schedule
from .model import METHODS
from .records import PANELS


N_BOOT = 10_000


def avg(values):
    v = list(values)
    require(v, "empty sample")
    return fsum(v) / len(v)


def quantile(values, p):
    v = sorted(values)
    require(v and 0 < p <= 1, "invalid quantile request")
    return v[ceil(p*len(v))-1]


def group(rows, *columns):
    parts = defaultdict(list)
    for r in rows:
        parts[tuple(r[c] for c in columns)].append(r)
    return parts


def ratio(total, base):
    require(total > 0 and base > 0, "invalid measured counts")
    return 100 * (total-base) / base


def pairs(trials, forecasts):
    """One observation per candidate slot, paired only to its assigned control."""
    columns = ("release", "panel", "cycle", "block", "slot", "build")
    allowed = {tuple(r[k] for k in columns) for release in RELEASES for p in PANELS
               for r in schedule(release, p)}
    slots = [tuple(r[k] for k in columns) for r in trials]
    require(len(slots) == len(allowed) and set(slots) == allowed,
            "incomplete block or incorrect slot assignment")
    records = []
    for key, members in group(trials, "release", "panel", "cycle", "block").items():
        release, panel, cycle, block = key
        rows = {r["build"]: r for r in members}
        require(len(rows) == len(members) and "reference" in rows
                and len(rows) == (5 if panel == "standard" else 4), "incomplete block")
        reference = rows.pop("reference")
        base = reference["counts"]
        for name, row in rows.items():
            entry = forecasts[panel][name]
            new = row["counts"]
            require(set(PANELS[panel]) == base.keys() == new.keys(), "unaligned jobs")
            truth = ratio(sum(new.values()), sum(base.values()))
            obs = {j: ratio(new[j], base[j]) for j in base}
            pred = entry["suite_pct"]
            records.append({
                "release": release, "panel": panel, "build": name, "block": block,
                "cycle": cycle, "reference": reference["trial"], "candidate": row["trial"],
                "base_count": sum(base.values()), "candidate_count": sum(new.values()),
                "measured_pct": truth, "predictions_pct": pred,
                "error_pp": {m: abs(pred[m]-truth) for m in METHODS},
                "job_mae_pp": {m: avg(abs(entry["job_pct"][m][j]-obs[j]) for j in obs)
                               for m in METHODS},
                "observed_jobs_pct": obs,
            })
    return records


def advantage(row, baseline="sum"):
    return row["error_pp"][baseline] - row["error_pp"]["field"]


def summary(rows):
    cells = group(rows, "release", "build")
    methods = {}
    for m in METHODS:
        errors = [r["error_pp"][m] for r in rows]
        cells_mae = [abs(avg(r["predictions_pct"][m]-r["measured_pct"] for r in cell))
                     for cell in cells.values()]
        methods[m] = {"mae_pp": avg(errors), "p95_pp": quantile(errors, .95),
                      "worst_pp": max(errors), "cell_mean_mae_pp": avg(cells_mae),
                      "bias_pp": avg(r["predictions_pct"][m]-r["measured_pct"] for r in rows),
                      "job_mae_pp": avg(r["job_mae_pp"][m] for r in rows),
                      "field_wins": sum(advantage(r, m) > 0 for r in rows),
                      "ties": sum(advantage(r, m) == 0 for r in rows)}
    return {"pairs": len(rows), "cells": len(cells), "methods": methods,
            "median_observed_pct": median(r["measured_pct"] for r in rows)}


def resample(rows, replicates=N_BOOT):
    """Resample whole shared-control blocks within each release and cycle.

    A block supplies a single average improvement. The objects sharing a
    control are never treated as independent draws. No model is refit here.
    """
    groups = group(rows, "release", "cycle", "block")
    require(len({len(v) for v in groups.values()}) == 1, "unequal group weights")
    strata = defaultdict(list)
    for (release, cycle, _), members in sorted(groups.items()):
        strata[release, cycle].append(avg(advantage(r) for r in members))
    draws = []
    for i in range(replicates):
        sample = []
        for key, blocks in strata.items():
            # Use separate positions in the digest for each draw in a stratum.
            require(1 < len(blocks) <= 8, "unsupported resampling design")
            raw = sha256(f"{SEED}|{key[0]}|{key[1]}|{i}".encode()).digest()
            sample.extend(blocks[(int.from_bytes(raw[4*k:4*k+4], "big") * len(blocks)) >> 32]
                          for k in range(len(blocks)))
        draws.append(avg(sample))
    return {"replicates": replicates, "blocks": len(groups),
            "gain_pp": avg(advantage(r) for r in rows),
            "percentile_95_pp": [quantile(draws, .025), quantile(draws, .975)]}


def sensitivity(rows):
    changes = {}
    for keys in [("release",), ("release", "cycle"), ("build",)]:
        by_key = group(rows, *keys)
        gains = {"/".join(map(str, key)):
                 avg(advantage(r) for k, g in by_key.items() if k != key for r in g)
                 for key in by_key}
        changes["omit_" + "_".join(keys)] = {"min": min(gains.values()),
                                             "max": max(gains.values()), "gains_pp": gains}
    return changes


def analyze(rows, *, quality_passed):
    require(len(rows) == 348, "must score the entire preregistered schedule")
    require(type(quality_passed) is bool, "a quality decision is required")
    expected = {(release, p, r["cycle"], r["block"], r["build"])
                for release in RELEASES for p in PANELS for r in schedule(release, p)
                if r["build"] != "reference"}
    observed = {(r["release"], r["panel"], r["cycle"], r["block"], r["build"]) for r in rows}
    require(observed == expected, "candidate allocation differs from schedule")
    panels = {p: [r for r in rows if r["panel"] == p] for p in PANELS}
    standard = panels["standard"]
    require(len(standard) == 240 and all(len(v) == 5 for v in
            group(standard, "release", "build").values()), "incomplete primary cohort")
    results = {p: summary(v) for p, v in panels.items()}
    by_release = {release: {p: summary([row for row in sub if row["release"] == release])
                            for p, sub in panels.items()} for release in RELEASES}
    interval = resample(standard)
    primary = results["standard"]["methods"]
    checks = {
        "quality": quality_passed,
        "relative_gain_at_least_10_percent": primary["sum"]["mae_pp"] > 0
            and primary["field"]["mae_pp"] <= .90 * primary["sum"]["mae_pp"],
        "positive_in_both_releases": all(
            values["standard"]["methods"]["field"]["mae_pp"] <
            values["standard"]["methods"]["sum"]["mae_pp"] for values in by_release.values()),
        "positive_interval": interval["percentile_95_pp"][0] > 0,
        "standard_mean": primary["field"]["mae_pp"] <= .20,
        "standard_p95": primary["field"]["p95_pp"] <= .50,
    }
    for p, result in results.items():
        if p != "standard":
            m = result["methods"]
            checks[p] = m["field"]["mae_pp"] <= .50 and m["field"]["mae_pp"] < m["zero"]["mae_pp"]
    by_recipe = {key: summary([r for r in standard if r["build"] == key]) for key in RECIPES}
    return {"by_panel": results, "by_release": by_release, "standard_by_recipe": by_recipe,
            "standard_block_bootstrap": interval, "standard_sensitivity": sensitivity(standard),
            "checks": checks, "lab_shadow_eligible": all(checks.values()),
            "production_authorized": False}


def rounded(value):
    if isinstance(value, float):
        return round(value, 12)
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [rounded(v) for v in value]
    return value
