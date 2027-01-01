"""Fixed-block score of forecasts on kernels excluded from calibration."""

from hashlib import sha256
from math import fsum

import numpy as np

from ..unseen.design import require
from ..unseen.records import PANELS
from ..unseen.scoring import avg, group, quantile, ratio
from .design import SEED, schedule
from .learn import COLD


METHODS = (*COLD, "copied", "updated")
BASELINES = {"cold": tuple(k for k in COLD if k != "cold"),
             "updated": ("cold", "copied", "refit")}


def pairs(trials, estimates, anchor=False):
    names = ("release", "panel", "cycle", "block", "slot", "build")
    expected = {tuple(r[k] for k in names) for p in PANELS for r in schedule(p, anchor)}
    require(len(trials) == len(expected) == len({t["trial"] for t in trials})
            and {tuple(t[k] for k in names) for t in trials} == expected, "invalid assignment")
    rows = []
    methods = COLD if anchor else METHODS
    for (panel, cycle, block), members in sorted(group(trials, "panel", "cycle", "block").items()):
        ref, = [t for t in members if t["build"] == "reference"]
        base = ref["counts"]
        for t in members:
            key, raw = t["build"], t["counts"]
            if key == "reference":
                continue
            require(set(raw) == set(base) == set(PANELS[panel]), "wrong job set")
            observed = ratio(sum(raw.values()), sum(base.values()))
            jobs = {j: ratio(raw[j], base[j]) for j in base}
            forecast = estimates[panel][key]
            y, job = forecast["suite_pct"], forecast["job_pct"]
            require(set(y) == set(job) == set(methods) and all(set(job[m]) == set(jobs)
                    for m in methods), "forecast coverage mismatch")
            report, memory = key.rsplit("-", 1)
            rows.append({"panel": panel, "cycle": cycle, "block": block, "build": key,
                         "report": report, "memory": memory, "candidate": t["trial"],
                         "reference": ref["trial"], "base_count": sum(base.values()),
                         "candidate_count": sum(raw.values()), "job_pct": jobs,
                         "measured_pct": observed, "predictions_pct": y,
                         "error_pp": {m: abs(y[m]-observed) for m in methods},
                         "job_mae_pp": {m: avg(abs(job[m][j]-jobs[j]) for j in jobs)
                                        for m in methods}})
    return rows


def panel_metrics(rows, forecast):
    cells = group(rows, "build")
    panel, = {r["panel"] for r in rows}
    methods = {}
    for method in METHODS:
        errors = [r["error_pp"][method] for r in rows]
        direct = [r for r in rows if r["predictions_pct"][method]]
        summary = {"mae_pp": avg(errors), "p95_pp": quantile(errors, .95), "worst_pp": max(errors),
                   "bias_pp": avg(r["predictions_pct"][method]-r["measured_pct"] for r in rows),
                   "directions": len(direct),
                   "wrong": sum(r["predictions_pct"][method]*r["measured_pct"] <= 0 for r in direct),
                   "cell_mean_mae_pp": avg(abs(avg(r["predictions_pct"][method]-r["measured_pct"]
                                                   for r in c)) for c in cells.values()),
                   "job_mae_pp": avg(r["job_mae_pp"][method] for r in rows)}
        if method in BASELINES:
            summary["job_errors_pp"] = {j: avg(abs(r["job_pct"][j]-
                    forecast[panel][r["build"]]["job_pct"][method][j]) for r in rows)
                    for j in PANELS[panel]}
        methods[method] = summary
    return {"pairs": len(rows), "cells": len(cells), "methods": methods}


def macro(rows):
    panels = group(rows, "panel")
    return {m: avg(avg(t["error_pp"][m] for t in members) for members in panels.values())
            for m in METHODS}


def bootstrap(rows):
    """All methods see identical draws of the 48 whole control blocks."""
    losses = np.zeros((10000, len(METHODS)))
    strata = group(rows, "panel", "cycle")
    require(len(strata) == 12, "missing cycle")
    for (p, cycle), sample in sorted(strata.items()):
        blocks = group(sample, "block")
        require(len(blocks) == 4 and all(len(v) == 3 for v in blocks.values()), "incomplete blocks")
        sums = np.array([[fsum(r["error_pp"][m] for r in blocks[key]) for m in METHODS]
                         for key in sorted(blocks)])
        prefix = f"{SEED}|resample|{p}|{cycle}|"
        draws = b"".join(sha256((prefix+str(i)).encode()).digest()[:4] for i in range(10000))
        index = np.frombuffer(draws, dtype=np.uint8).reshape(-1, 4) % 4
        losses += sums[index].sum(axis=1)/len(rows)
    return {m: {k: np.sort(losses[:, METHODS.index(k)]-losses[:, METHODS.index(m)])[
                   [249, 9749]].tolist() for k in against} for m, against in BASELINES.items()}


def analyze(rows, forecast, failures):
    require(len(rows) == 144, "incomplete target evaluation")
    table = {p: panel_metrics([r for r in rows if r["panel"] == p], forecast) for p in PANELS}
    point = macro(rows)
    bounds = bootstrap(rows)
    checks = {"complete_quality": not failures,
              "cold_gain": point["refit"] > 0 and point["cold"] <= .9*point["refit"],
              "cold_interval": bounds["cold"]["refit"][0] > 0,
              "update_over_cold": bounds["updated"]["cold"][0] > 0,
              "update_over_copy": bounds["updated"]["copied"][0] > 0}
    for m in BASELINES:
        standard = table["standard"]["methods"][m]
        checks[m+"_standard"] = standard["mae_pp"] <= .20
        checks[m+"_p95"] = standard["p95_pp"] <= .50
        for p in PANELS:
            if p != "standard":
                methods = table[p]["methods"]
                checks[m+"_"+p+"_mae"] = methods[m]["mae_pp"] <= .50
                checks[m+"_"+p+"_gain"] = methods[m]["mae_pp"] < methods["zero"]["mae_pp"]
    sensitivity = {col: {str(value): macro([r for r in rows if r[col] != value])
                         for value in sorted({r[col] for r in rows})}
                   for col in ("cycle", "panel", "report", "memory")}
    return {"by_panel": table, "macro_mae_pp": point, "block_gain_95_pp": bounds,
            "omit_one_macro_mae_pp": sensitivity, "checks": checks,
            "failed_attempts": failures, "production_authorized": False}
