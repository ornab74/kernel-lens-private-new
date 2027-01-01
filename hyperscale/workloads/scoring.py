"""Job and suite scoring with whole-control-block inference."""

from itertools import permutations
from math import fsum
from statistics import median

import numpy as np

from ..unseen.design import fingerprint, require
from ..unseen.scoring import avg, group, quantile, ratio
from .design import FAMILIES, JOBS, SEED, SUBSETS, TARGETS, schedule
from .learn import METHODS


def pairs(trials, forecast):
    columns = ("panel", "release", "cycle", "block", "slot", "build")
    allocated = {tuple(r[k] for k in columns) for r in schedule()}
    require(len(allocated) == len(trials) == len({t["trial"] for t in trials})
            and allocated == {tuple(r[k] for k in columns) for r in trials},
            "unregistered or repeated trial")
    require(set(forecast["forecasts"]) == set(TARGETS), "wrong forecast population")
    result = []
    stock = forecast["stock_counts"]
    for (cycle, block), siblings in sorted(group(trials, "cycle", "block").items()):
        ref, = [t for t in siblings if t["build"] == "reference"]
        base = ref["counts"]
        for t in siblings:
            if t is ref:
                continue
            name, raw = t["build"], t["counts"]
            item = forecast["forecasts"][name]
            estimates, total = item["job_pct"], item["suite_pct"]
            require(set(raw) == set(base) == set(stock) == set(JOBS) and
                    set(estimates) == set(total) == set(METHODS), "wrong workload set")
            for m in METHODS:
                require(set(estimates[m]) == set(JOBS) and
                        abs(fsum(estimates[m][j]*stock[j] for j in JOBS)/sum(stock.values())
                            - total[m]) < 1e-8, "inconsistent weighted forecast")
            truth = {j: ratio(raw[j], base[j]) for j in JOBS}
            measured = ratio(sum(raw.values()), sum(base.values()))
            result.append({"cycle": cycle, "block": block, "build": name,
                           "candidate": t["trial"], "reference": ref["trial"],
                           "base": base, "candidate_counts": raw, "measured_pct": measured,
                           "job_pct": truth, "predictions_pct": total,
                           "error_pp": {m: abs(total[m]-measured) for m in METHODS},
                           "job_mae_pp": {m: avg(abs(estimates[m][j]-truth[j]) for j in JOBS)
                                          for m in METHODS}})
    return result


def metrics(values):
    data = list(values)
    return {"n": len(data), "bias_pp": avg(data), "mae_pp": avg(map(abs, data)),
            "p95_pp": quantile(map(abs, data), 0.95), "worst_pp": max(map(abs, data))}


def comparison(rows, metric):
    blocks = group(rows, "cycle", "block")
    sequence = sorted(blocks)
    require(len(blocks) == 20 and all(len(v) == 3 and len({r["reference"] for r in v}) == 1
                                       for v in blocks.values()) and
            [c for c, _ in sequence] == [c for c in range(1, 6) for _ in range(4)],
            "wrong sampling blocks")
    cells = np.array([[avg(r[metric][m] for r in blocks[key]) for m in METHODS] for key in sequence])
    require(METHODS[0] == "transfer", "changed learner")
    differences = cells-cells[:, :1]
    state = int(fingerprint([SEED, "paired bootstrap"])[:16], 16)
    generator = np.random.Generator(np.random.PCG64(state))
    ix = (generator.integers(0, 4, size=(10000, 5, 4))+4*np.arange(5)[None, :, None]).reshape(-1, 20)
    gains = np.sort(differences[ix].mean(axis=1), axis=0)
    answer = {}
    for i, m in enumerate(METHODS[1:], 1):
        loss, baseline = cells[:, 0].mean(), cells[:, i].mean()
        answer[m] = {"gain_pp": float(baseline-loss),
                     "gain_percent": float(100*(baseline-loss)/baseline) if baseline > 0 else None,
                     "interval_pp": [float(gains[249, i]), float(gains[9749, i])]}
    return answer


def dispersion(trials):
    controls = [t for t in trials if t["build"] == "reference"]
    ratios = [ratio(sum(a["counts"].values()), sum(b["counts"].values()))
              for v in group(controls, "cycle").values() for a, b in permutations(v, 2)]
    return {**metrics(ratios), "median_abs_pp": median(map(abs, ratios))}


def analyze(trials, rows, forecasts, failures):
    require(len(rows) == 60 and len({r["reference"] for r in rows}) == 20,
            "incomplete evaluation")
    job_errors = []
    for r in rows:
        estimates = forecasts["forecasts"][r["build"]]["job_pct"]
        for j in JOBS:
            job_errors.append({"job": j, "cycle": r["cycle"], "family": j.removesuffix("stats"),
                               "mode": "with_metrics" if j.endswith("stats") else "application",
                               "memory": r["build"].rsplit("-", 1)[1],
                               "errors": {m: estimates[m][j]-r["job_pct"][j] for m in METHODS}})

    def summarize(subset):
        return {m: metrics(r["errors"][m] for r in subset) for m in METHODS}

    def by(field):
        return {label: summarize(v) for (label,), v in group(job_errors, field).items()}

    def omit(field, choices):
        return {str(k): {m: avg(abs(x["errors"][m]) for x in job_errors if x[field] != k)
                         for m in METHODS} for k in choices}

    primary = summarize(job_errors)
    suite = {m: metrics(r["predictions_pct"][m]-r["measured_pct"] for r in rows) for m in METHODS}
    gains = comparison(rows, "job_mae_pp")
    checks = {"no_rejected_attempts": not failures,
              "substantial_gain": primary["transfer"]["mae_pp"] <= .9*primary["field"]["mae_pp"]
                                  and primary["field"]["mae_pp"] > 0,
              "lower_bound_field": gains["field"]["interval_pp"][0] > 0,
              "lower_bound_zero": gains["zero"]["interval_pp"][0] > 0,
              "suite_below_zero": suite["transfer"]["mae_pp"] < suite["zero"]["mae_pp"],
              "suite_mae": suite["transfer"]["mae_pp"] <= .2,
              "suite_tail": suite["transfer"]["p95_pp"] <= .5}
    return {"primary": primary, "suite": suite, "jobs": by("job"), "modes": by("mode"),
            "omit": {"cycle": omit("cycle", range(1, 6)), "workflow": omit("family", FAMILIES),
                     "memory": omit("memory", SUBSETS)},
            "gains": gains, "suite_gains": comparison(rows, "error_pp"),
            "reference_dispersion": dispersion(trials), "failed_attempts": failures,
            "checks": checks, "production_authorized": False}
