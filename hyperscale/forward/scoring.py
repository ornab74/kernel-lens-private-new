"""Separate data validation, point accuracy, block uncertainty and eligibility."""

from hashlib import sha256
from math import fsum

import numpy as np

from ..transport.scoring import ALL_METHODS
from ..unseen.design import REPORTS, require
from ..unseen.records import PANELS
from ..unseen.scoring import avg, group, quantile, ratio
from .design import SEED, schedule, stratum
from .learn import TARGETS


METHODS = (*ALL_METHODS, *TARGETS)
COMPARE = tuple(k for k in METHODS if k != "ensemble")
REPLICATES = 10000


def pairs(trials, forecasts):
    cols = ("panel", "release", "cycle", "block", "slot", "build")
    expected = {tuple(r[k] for k in cols) for p in PANELS for r in schedule(p)}
    found = {tuple(r[k] for k in cols) for r in trials}
    require(found == expected and len(expected) == len(trials)
            and len({r["trial"] for r in trials}) == len(trials), "invalid trial allocation")
    rows = []
    for (p, cycle, block), members in group(trials, "panel", "cycle", "block").items():
        control, = [r for r in members if r["build"] == "reference"]
        base = control["counts"]
        for r in members:
            key, new = r["build"], r["counts"]
            if key == "reference":
                continue
            require(set(new) == set(base) == set(PANELS[p]), "different job list")
            truth = ratio(sum(new.values()), sum(base.values()))
            job = {j: ratio(new[j], base[j]) for j in base}
            item = forecasts[p][key]
            forecast, estimates = item["suite_pct"], item["job_pct"]
            require(forecast.keys() == estimates.keys() == set(METHODS)
                    and all(set(v) == set(base) for v in estimates.values()), "wrong forecast set")
            rows.append({"panel": p, "cycle": cycle, "block": block, "build": key,
                         "stratum": stratum(p, key), "reporting": key.rsplit("-", 1)[0],
                         "candidate": r["trial"], "reference": control["trial"],
                         "base_count": sum(base.values()), "candidate_count": sum(new.values()),
                         "measured_pct": truth, "job_pct": job, "predictions_pct": forecast,
                         "half_width_pp": item["half_width_pp"],
                         "error_pp": {k: abs(v-truth) for k, v in forecast.items()},
                         "job_mae_pp": {k: avg(abs(v[j]-job[j]) for j in job)
                                        for k, v in estimates.items()}})
    return rows


def metrics(rows):
    by_cell = group(rows, "panel", "build")
    data = {}
    for m in METHODS:
        errors = [r["error_pp"][m] for r in rows]
        signed = [r["predictions_pct"][m]-r["measured_pct"] for r in rows]
        active = [r for r in rows if r["predictions_pct"][m] != 0]
        data[m] = {"mae_pp": avg(errors), "bias_pp": avg(signed), "p95_pp": quantile(errors, .95),
                   "worst_pp": max(errors), "job_mae_pp": avg(r["job_mae_pp"][m] for r in rows),
                   "cell_mean_mae_pp": avg(abs(avg(r["predictions_pct"][m]-r["measured_pct"]
                                                   for r in g)) for g in by_cell.values()),
                   "directions": len(active),
                   "wrong_direction": sum(r["predictions_pct"][m]*r["measured_pct"] <= 0
                                          for r in active)}
    return {"pairs": len(rows), "recipes": len(by_cell), "methods": data}


def bands(rows):
    width, = {r["half_width_pp"] for r in rows}
    blocks = group(rows, "block")
    active = [r for r in rows if abs(r["predictions_pct"]["ensemble"]) > width]
    return {"width_pp": 2*width, "pairs": len(rows), "blocks": len(blocks),
            "covered_pairs": sum(r["error_pp"]["ensemble"] <= width for r in rows),
            "covered_blocks": sum(all(r["error_pp"]["ensemble"] <= width for r in g)
                                  for g in blocks.values()),
            "directions": len(active), "abstentions": len(rows)-len(active),
            "wrong_direction": sum(r["predictions_pct"]["ensemble"]*r["measured_pct"] <= 0
                                   for r in active)}


def gain(row, baseline):
    return row["error_pp"][baseline]-row["error_pp"]["ensemble"]


def macro(rows):
    """Keep suites equally weighted when removing a report or a suite."""
    by_panel = group(rows, "panel")
    return {m: avg(avg(gain(r, m) for r in g) for g in by_panel.values()) for m in COMPARE}


def bootstrap(rows):
    """Resample the original number of whole blocks in each stratum."""
    samples = np.zeros((REPLICATES, len(COMPARE)))
    intervals = {}
    for p in PANELS:
        subset = [r for r in rows if r["panel"] == p]
        panel_samples = np.zeros_like(samples)
        strata = group(subset, "cycle", "stratum")
        for (cycle, name), members in sorted(strata.items()):
            clusters = group(members, "block")
            n = len(clusters)
            require(n == {"small": 5, "large": 6, "extra": 2}[name]
                    and len({len(g) for g in clusters.values()}) == 1, "unbalanced stratum")
            totals = np.array([[fsum(gain(r, m) for r in clusters[k]) for m in COMPARE]
                               for k in sorted(clusters)])
            seed = f"{SEED}|bootstrap|{p}|{cycle}|{name}|"
            raw = b"".join(sha256((seed+str(i)).encode()).digest() for i in range(REPLICATES))
            integers = np.frombuffer(raw, dtype=">u4").reshape(-1, 8)[:, :n].astype(np.uint64)
            index = (integers*n) >> 32
            panel_samples += totals[index].sum(axis=1)/len(subset)
        samples += panel_samples/len(PANELS)
        panel_samples.sort(axis=0)
        intervals[p] = {m: [float(panel_samples[249, i]), float(panel_samples[9749, i])]
                        for i, m in enumerate(COMPARE)}
    samples.sort(axis=0)
    intervals["macro"] = {m: [float(samples[249, i]), float(samples[9749, i])]
                          for i, m in enumerate(COMPARE)}
    return intervals


def sensitivity(rows):
    return {"omit_"+col: {k: macro([r for r in rows if r[col] != k]) for k in names}
            for col, names in (("panel", PANELS), ("reporting", REPORTS))}


def analyze(rows, *, quality):
    require(len(rows) == 206 and type(quality) is bool, "incomplete forward evaluation")
    groups = {p: [r for r in rows if r["panel"] == p] for p in PANELS}
    require(all(len(sub) == (152 if p == "standard" else 18) for p, sub in groups.items())
            and len({r["reference"] for r in rows}) == 62
            and len({r["candidate"] for r in rows}) == len(rows), "observations missing or reused")
    panels = {p: metrics(sub) for p, sub in groups.items()}
    standard = panels["standard"]["methods"]
    intervals = bootstrap(rows)
    primary = {m: avg(v["methods"][m]["mae_pp"] for v in panels.values()) for m in METHODS}
    checks = {"quality": quality}
    for method in ("reprofiled", "updated"):
        checks["gain_over_"+method] = (primary[method] > 0 and primary["ensemble"]
                                         <= .9*primary[method] and intervals["macro"][method][0] > 0)
    checks["prior_contribution"] = intervals["macro"]["empirical"][0] > 0
    checks.update(standard_mean=standard["ensemble"]["mae_pp"] <= .2,
                  standard_p95=standard["ensemble"]["p95_pp"] <= .5,
                  standard_gain=standard["sum"]["mae_pp"] > 0 and standard["ensemble"]["mae_pp"]
                  <= .9*standard["sum"]["mae_pp"] and intervals["standard"]["sum"][0] > 0)
    for p in PANELS:
        if p != "standard":
            m = panels[p]["methods"]
            checks[p] = m["ensemble"]["mae_pp"] <= .5 and m["ensemble"]["mae_pp"] < m["zero"]["mae_pp"]
    return {"macro_mae_pp": primary, "macro_gain_pp": macro(rows), "by_panel": panels,
            "standard_strata": {k: metrics([r for r in groups["standard"] if r["stratum"] == k])
                                for k in ("small", "large")},
            "band_diagnostics": {p: bands(sub) for p, sub in groups.items()},
            "replicates": REPLICATES, "block_gain_95_pp": intervals,
            "sensitivity": sensitivity(rows), "checks": checks,
            "lab_shadow_eligible": all(checks.values()), "production_authorized": False}
