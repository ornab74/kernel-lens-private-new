"""Fixed second-study estimands. Repeated recipes never enter its primary score."""

from hashlib import sha256
import numpy as np

from ..unseen.design import require
from ..unseen.model import METHODS
from ..unseen.records import PANELS
from ..unseen.scoring import avg, group, quantile, ratio
from .design import ANCHORS, MEMORY, NEW, SEED, schedule


COMPARE = (*METHODS, "reprofiled")
ALL_METHODS = (*COMPARE, "updated")


def comparisons(trials, forecast):
    columns = ("panel", "release", "cycle", "block", "slot", "build")
    expected = {tuple(r[k] for k in columns) for p in PANELS for r in schedule(p)}
    require(len(trials) == len(expected) and {tuple(r[k] for k in columns)
            for r in trials} == expected, "wrong challenge assignment")
    require(len({r["trial"] for r in trials}) == len(trials), "duplicate guest")
    results = []
    for (p, b, cycle), rows in group(trials, "panel", "block", "cycle").items():
        control, = [r for r in rows if r["build"] == "reference"]
        base = control["counts"]
        for r in rows:
            name = r["build"]
            if name == "reference":
                continue
            counts = r["counts"]
            require(set(counts) == set(base) == set(PANELS[p]), "inconsistent workloads")
            measured = ratio(sum(counts.values()), sum(base.values()))
            job = {j: ratio(counts[j], base[j]) for j in base}
            prediction = forecast[p][name]
            suite = prediction["suite_pct"]
            result = {"build": name, "cycle": cycle, "panel": p, "block": b,
                      "candidate": r["trial"], "reference": control["trial"],
                      "anchor": name in ANCHORS, "measured_pct": measured, "job_pct": job,
                      "predictions_pct": suite,
                      "base_count": sum(base.values()), "candidate_count": sum(counts.values()),
                      "error_pp": {m: abs(suite[m]-measured) for m in ALL_METHODS},
                      "job_mae_pp": {m: avg(abs(job[j]-prediction["job_pct"][m][j]) for j in job)
                                     for m in ALL_METHODS}}
            results.append(result)
    return results


def gain(r, baseline):
    return r["error_pp"][baseline] - r["error_pp"]["updated"]


def metrics(rows):
    methods = {}
    for m in ALL_METHODS:
        errors = [r["error_pp"][m] for r in rows]
        directions = [(r["predictions_pct"][m], r["measured_pct"]) for r in rows
                      if r["predictions_pct"][m]]
        methods[m] = {"mae_pp": avg(errors), "p95_pp": quantile(errors, .95),
                      "worst_pp": max(errors), "job_mae_pp": avg(r["job_mae_pp"][m] for r in rows),
                      "bias_pp": avg(r["predictions_pct"][m]-r["measured_pct"] for r in rows),
                      "directions": len(directions),
                      "wrong_direction": sum(y*yhat <= 0 for yhat, y in directions),
                      "gain_pp": avg(gain(r, m) for r in rows)}
    return {"pairs": len(rows), "recipes": len({r["build"] for r in rows}), "methods": methods}


def bootstrap(primary):
    """Use the same whole-block resamples for every comparison."""
    samples = np.zeros((10000, len(COMPARE)))
    for cycle in (1, 2, 3):
        blocks = group([r for r in primary if r["cycle"] == cycle], "block")
        require(len(blocks) == 8 and all(len(v) == 3 for v in blocks.values()),
                "wrong bootstrap block count")
        means = np.array([[avg(gain(r, k) for r in blocks[b]) for k in COMPARE]
                          for b in sorted(blocks)])
        raw = b"".join(sha256(f"{SEED}|bootstrap|{cycle}|{i}".encode()).digest()
                       for i in range(len(samples)))
        slots = (np.frombuffer(raw, dtype=">u4").reshape(-1, 8) >> 29)
        samples += means[slots].sum(axis=1)/24
    samples.sort(axis=0)
    return {m: [float(samples[249, i]), float(samples[9749, i])] for i, m in enumerate(COMPARE)}


def analyze(rows, quality):
    require(len(rows) == 144 and type(quality) is bool, "incomplete challenge")
    primary = [r for r in rows if r["panel"] == "standard" and r["build"] in NEW]
    anchors = [r for r in rows if r["panel"] == "standard" and r["build"] in ANCHORS]
    require(len(primary) == 72 and len(anchors) == 18 and len(group(primary, "build")) == 24,
            "unbalanced populations")
    results = {"new": metrics(primary), "anchors": metrics(anchors)}
    for p in PANELS:
        if p != "standard":
            external = [r for r in rows if r["panel"] == p]
            require(len(external) == 18, "missing external test")
            results[p] = metrics(external)
    interval = bootstrap(primary)
    sensitivity = {}
    for variable, values in [("cycle", (1, 2, 3)), ("bundle", MEMORY)]:
        for val in values:
            keep = [r for r in primary if (r["cycle"] if variable == "cycle" else
                                          r["build"].rsplit("-", 1)[1]) != val]
            sensitivity[f"{variable}/{val}"] = avg(gain(r, "field") for r in keep)
    scores = results["new"]["methods"]
    updated = scores["updated"]
    gain_confirmed = (scores["field"]["gain_pp"] > 0 and scores["reprofiled"]["gain_pp"] > 0
                      and interval["field"][0] > 0)
    checks = {"quality": quality, "improves_on_both_field_models": gain_confirmed,
              "standard_mean": updated["mae_pp"] <= .2, "standard_p95": updated["p95_pp"] <= .5,
              "sum_gain": (scores["sum"]["mae_pp"] > 0 and updated["mae_pp"]
                           <= .90*scores["sum"]["mae_pp"] and interval["sum"][0] > 0)}
    for p in PANELS:
        if p != "standard":
            m = results[p]["methods"]
            checks[p] = m["updated"]["mae_pp"] <= .5 and m["updated"]["mae_pp"] < m["zero"]["mae_pp"]
    return {"cohorts": results, "standard_block_gain_95_pp": interval,
            "omit_one_gain_over_original_pp": sensitivity, "checks": checks,
            "passes_transfer_targets": all(checks.values()), "production_authorized": False}
