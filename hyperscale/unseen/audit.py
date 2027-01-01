"""Independent numerical cross-check for the registered experiment (NumPy).

Share the allocation and workload names only. Re-read the serial records, CSV
rows and trace tables. Do not import the original learner, field solver, record
parser, scoring routines, fitted feature table or deserialized samples.
"""

import argparse
from base64 import b64decode
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
import tarfile

import numpy as np

from .design import (DATA, EXTRA_JOBS, LAB, RECIPES, RELEASES, SEED, calibration,
                     require, schedule)


with (LAB / "guest/cases.tsv").open() as _file:
    STANDARD = [r["id"] for r in csv.DictReader(_file, delimiter="\t") if r["id"] != "noop"]
PANELS = {"standard": STANDARD, **EXTRA_JOBS}
SINGLES = ("digits", "pairwrite", "mib", "smaps", "batch", "filemap", "vmlookup")
TRAIN = {"base": (), **{s: (s,) for s in SINGLES},
         "stack": ("digits", "mib", "smaps"), "reportpair": ("pairwrite", "mib", "smaps")}
NAMES = ("seq_put_decimal_ull", "seq_put_decimal_ull_width", "netstat_seq_show",
         "snmp_seq_show", "smaps_page_accumulate", "free_swap_cache",
         "next_uptodate_folio", "vm_normal_page")
COLS = ("wrapper", "width", "network", "protocol", "smaps", "batch", "filemap", "vmlookup")
DESIGN = (("digits", 0), ("digits", 1), ("pairwrite", 0), ("pairwrite", 1),
          ("mib", 2), ("mib", 3), ("smaps", 4), ("batch", 5), ("filemap", 6),
          ("vmlookup", 7), ("mib*digits", 2), ("mib*digits", 3),
          ("mib*pairwrite", 2), ("mib*pairwrite", 3))


def document(path):
    return json.loads(path.read_bytes())


def check_close(observed, expected, label, tol=2e-9):
    a, b = np.asarray(observed), np.asarray(expected)
    require(a.shape == b.shape and np.all(np.isfinite(a)) and np.all(np.isfinite(b))
            and np.max(abs(a-b)) <= tol, f"numerical disagreement in {label}")


def raw_counts(serial, csv_data, jobs):
    names = []
    for line in serial.decode().splitlines():
        if line.startswith("RESULT "):
            _, job, status, *fields = line.split()
            require(status == "0" and len(fields) == 6, "failed workload")
            names.append(job)
    rows = [tuple(map(int, row)) for row in csv.reader(csv_data.decode().splitlines())]
    require(names == ["noop", *jobs] and len(names) == len(rows), "different workload order")
    require(all(i == counter and min(kernel, user) > 0
                for i, (counter, kernel, user) in enumerate(rows, 1)), "invalid counter")
    return np.array([r[1] for r in rows[1:]], dtype=np.int64)


def recorded(root, row):
    name = "{block:02d}-{slot}-{build}.json.gz".format(**row)
    with gzip.open(root / name) as f:
        packet = json.loads(f.read(524288))
    require(packet["assignment"] == row, "allocation mismatch")
    files = packet["files"]
    return raw_counts(b64decode(files["serial.txt"], validate=True),
                      b64decode(files["counters.csv"], validate=True), PANELS[row["panel"]])


def raw_training(dest, complete=True):
    raw = {p: defaultdict(list) for p in PANELS}

    def add(panel, key, path):
        root = LAB / "logs" / path
        raw[panel][key].append(raw_counts((root / "serial.txt").read_bytes(),
                                         (root / "counters.csv").read_bytes(), PANELS[panel]))

    for key in ("base", *SINGLES, "reportpair"):
        for i in range(4 if key == "base" else 3):
            add("standard", key, f"{key}/m0{i+1}")
    for i in range(1, 8):
        for key in ("base", "pairwrite", "digits", "reportpair", "stack"):
            add("standard", key, f"formatter-transfer/group-{i:02d}-{key}")
    for panel in EXTRA_JOBS:
        for i in (1, 2, 3):
            add(panel, "base", f"{panel}/r{i}")
    if complete:
        for row in calibration():
            raw["standard"][row["build"]].append(recorded(dest / "calibration", row))
    return {p: {key: np.stack(values) for key, values in rows.items()} for p, rows in raw.items()}


def raw_features(panel, profiles=None):
    folder = "base" if panel == "standard" else panel
    if profiles is None:
        profiles = LAB / "logs" / folder / "profile/profiles.tar.gz"
    result = []
    with tarfile.open(profiles) as archive:
        words = archive.extractfile("functions").read().decode().splitlines()
        ids = Counter(row.split()[0][:30] for row in words if row.strip())
        for job in PANELS[panel]:
            x = np.zeros(len(NAMES), dtype=np.int64)
            for row in archive.extractfile(job+".trace").read().decode().splitlines():
                parts = row.split()
                if parts and parts[0] in NAMES:
                    require(ids[parts[0]] == 1, "ambiguous trace name")
                    x[NAMES.index(parts[0])] += int(parts[1])
            x[1] -= x[0]
            x[7] = max(0, x[7] - x[4])
            require(min(x) >= 0, "negative exposure")
            result.append(x)
    return np.stack(result)


def design_matrix(x, components, joint=True):
    groups = DESIGN if joint else DESIGN[:10]
    return np.column_stack([x[:, i] * all(e in components for e in term.split("*"))
                            for term, i in groups])


def regression(samples, x, joint=True):
    """Explicit independent intercepts, weighted observations and penalty rows.

    This solves a rectangular system by SVD. The reference implementation
    instead solves decimal, centered normal equations by elimination.
    """
    keys = list(TRAIN) if joint else ["base", *SINGLES]
    y = np.vstack([samples[k] for k in keys])
    n, jobs = y.shape
    w = sum(((samples[k] - samples[k].mean(axis=0))**2).sum(axis=0) for k in keys)
    sigma = np.sqrt(w / (n - len(keys)))
    sigma = np.maximum(sigma, np.maximum(1000., samples["base"].mean(axis=0) * .0005))
    design = np.stack([design_matrix(x, TRAIN[k], joint) for k in keys for _ in samples[k]])
    z = design / sigma[None, :, None]
    scales = np.linalg.norm((z - z.mean(axis=0)).reshape(n*jobs, -1), axis=0)
    require(np.all(scales > 0), "absent training exposure")
    count = len(scales)
    augmented = np.zeros((n*jobs+count, jobs+count))
    augmented[:n*jobs, :jobs] = np.tile(np.eye(jobs) / np.sqrt(n), (n, 1))
    augmented[:n*jobs, jobs:] = z.reshape(n*jobs, -1) / scales
    penalties = [.002] * 10 + ([.02] * 4 if joint else [])
    augmented[n*jobs:, jobs:] = np.diag(np.sqrt(penalties))
    # Subtract a fixed origin. Each job still has its own fitted intercept.
    target = np.r_[((y-y[0]) / sigma).reshape(-1), np.zeros(count)]
    beta, _, rank, singular = np.linalg.lstsq(augmented, target, rcond=None)
    require(rank == jobs+count, "rank loss in audit solve")
    return beta[jobs:] / scales, float(singular[0] / singular[-1])


def recheck_fit(dest, model, complete=True):
    samples = raw_training(dest, complete)
    features = {p: raw_features(p) for p in PANELS}
    sizes = {}
    for panel, jobs in PANELS.items():
        sizes[panel] = sum(map(len, samples[panel].values()))
        check_close(features[panel], [[model["features"][panel][j][c] for c in COLS]
                                      for j in jobs], panel+" exposures", 0)
        require(set(samples[panel]) == set(model["counts"][panel]), "training set mismatch")
        for k, values in samples[panel].items():
            actual = model["counts"][panel][k]
            require(len(values) == actual["n"], "training weight mismatch")
            check_close(values.sum(axis=0), [actual["sums"][j] for j in jobs], k+" sums", 0)
    rates, conditions = {}, {}
    for method in ("exposure", "field"):
        joint = method == "field"
        solved, condition = regression(samples["standard"], features["standard"], joint)
        conditions[method] = round(condition, 6)
        source = model["rates"][method]
        original = [source[term+"/"+COLS[i]] for term, i in DESIGN[:len(solved)]]
        require(model["scale"] == 10**6, "unrecognized quantization")
        check_close(np.rint(solved*10**6), original, method+" rates", 0)
        rates[method] = np.rint(solved*10**6) / 10**6
    return samples, features, rates, {"training_runs": sizes, "parameters": 24,
                                      "scaled_condition_numbers": conditions}


def reconstruct(samples, features, rates, forecasts):
    base = samples["standard"]["base"].mean(axis=0)
    history = {k: v.mean(axis=0)-base for k, v in samples["standard"].items() if k != "base"}
    middle = np.median([v.sum() for v in history.values()]) / base.sum()
    suite_predictions = {}
    all_numbers = 0
    for panel, jobs in PANELS.items():
        stock = samples[panel]["base"].mean(axis=0)
        require(set(forecasts[panel]) == set(RECIPES), "forecast population changed")
        for name, recipe in RECIPES.items():
            saved = forecasts[panel][name]
            distance = {k: len(set(TRAIN[k]) ^ set(recipe)) for k in history}
            nearest = [history[k] for k in history if distance[k] == min(distance.values())]
            simple = sum(history[k] for k in recipe)
            control = simple.copy()
            for k in ("stack", "reportpair"):
                if set(TRAIN[k])-{"smaps"} <= set(recipe):
                    control += history[k] - sum(history[s] for s in TRAIN[k])
            effects = {"nearest": np.mean(nearest, axis=0), "sum": simple, "joint": control}
            if panel != "standard":
                effects = {m: v.sum()*stock/base.sum() for m, v in effects.items()}
            effects.update(zero=stock*0, historical=stock*middle)
            matrix = design_matrix(features[panel], recipe)
            for method, weights in rates.items():
                effects[method] = matrix[:, :len(weights)] @ weights
            by_term = defaultdict(float)
            for col, (term, _) in enumerate(DESIGN):
                if set(term.split("*")) <= set(recipe):
                    by_term[term] += matrix[:, col].sum() * rates["field"][col]
            require(set(saved["by_term"]) == set(by_term), "wrong active terms")
            for term, value in by_term.items():
                check_close(value, saved["by_term"][term], term, 1e-6)
            check_close(effects["field"], [saved["delta_instructions"][j] for j in jobs],
                        "instruction effects", 1e-6)
            require(set(effects) == set(saved["suite_pct"]) == set(saved["job_pct"]),
                    "different methods")
            for method, vector in effects.items():
                pct = 100*vector.sum()/stock.sum()
                job_pct = 100*vector/stock
                check_close(pct, saved["suite_pct"][method], method)
                check_close(job_pct, [saved["job_pct"][method][j] for j in jobs], method)
                suite_predictions[panel, name, method] = pct, job_pct
                all_numbers += 1 + len(vector)
    return suite_predictions, all_numbers


def lower_interval(gains):
    """Re-implement block selection with unsigned big-endian vectors."""
    shifted = np.zeros(10_000)
    for release in RELEASES:
        for cycle in range(1, 6):
            blocks = sorted(k for k in gains if k[:2] == (release, cycle))
            require(len(blocks) == 6 and all(len(gains[k]) == 4 for k in blocks),
                    "different bootstrap units")
            values = np.array([np.mean(gains[k]) for k in blocks])
            raw = b"".join(sha256(f"{SEED}|{release}|{cycle}|{i}".encode()).digest()[:24]
                           for i in range(len(shifted)))
            indices = np.frombuffer(raw, dtype=">u4").astype(np.uint64).reshape(-1, 6)
            shifted += values[(indices * 6) // (2**32)].sum(axis=1)
    return np.sort(shifted/60)[[249, 9749]]


def check_scores(dest, predictions, methods):
    """Use raw integers for comparisons. Never take the saved labels on trust."""
    report = document(dest / "results.json")
    stored = document(dest / "pairs.json")
    saved = {(r["panel"], r["release"], r["block"], r["build"]): r for r in stored}
    require(len(saved) == len(stored) == 348, "incorrect pair coverage")
    blocks = defaultdict(list)
    guests, intervals = 0, 0
    tests = {"quality": not any(p.is_file() for p in (dest / "failures").rglob("*"))}
    improvements = []
    for panel, jobs in PANELS.items():
        pooled = defaultdict(list)
        for release in RELEASES:
            directory = dest / "trials" / release / panel
            rows = schedule(release, panel)
            require(len(list(directory.glob("*.json.gz"))) == len(rows), "extra/missing trial")
            values = {(r["block"], r["build"]): recorded(directory, r) for r in rows}
            guests += len(values)
            intervals += len(values)*len(jobs)
            errors = defaultdict(list)
            for row in rows:
                b, name = row["block"], row["build"]
                if name == "reference":
                    continue
                v, ctrl = values[b, name], values[b, "reference"]
                entry = saved[panel, release, b, name]
                y = 100*(v.sum()/ctrl.sum()-1)
                obs = 100*(v/ctrl-1)
                check_close(entry["measured_pct"], y, "paired change")
                check_close([entry["observed_jobs_pct"][j] for j in jobs], obs, "job changes")
                require(entry["candidate_count"] == v.sum() and entry["base_count"] == ctrl.sum(),
                        "incorrect input totals")
                for method in methods:
                    pct, per_job = predictions[panel, name, method]
                    score = abs(pct-y)
                    check_close(score, entry["error_pp"][method], method+" error")
                    check_close(np.mean(abs(per_job-obs)), entry["job_mae_pp"][method],
                                method+" average job error")
                    errors[method].append(score)
                    pooled[method].append(score)
                if panel == "standard":
                    blocks[release, row["cycle"], b].append(errors["sum"][-1]-errors["field"][-1])
            for m in methods:
                check_close(np.mean(errors[m]), report["by_release"][release][panel][
                    "methods"][m]["mae_pp"], f"{panel} {release} {m}")
            if panel == "standard":
                improvements.append(bool(np.mean(errors["field"]) < np.mean(errors["sum"])))
        results = report["by_panel"][panel]["methods"]
        mae = {m: float(np.mean(pooled[m])) for m in methods}
        tails = {m: float(np.quantile(pooled[m], .95, method="inverted_cdf")) for m in methods}
        for m in methods:
            check_close(mae[m], results[m]["mae_pp"], m+" pooled score")
            check_close(tails[m], results[m]["p95_pp"], m+" tail")
        if panel == "standard":
            tests["relative_gain_at_least_10_percent"] = (
                mae["sum"] > 0 and 1-mae["field"]/mae["sum"] >= .10)
            tests["positive_in_both_releases"] = all(improvements)
            tests["standard_mean"] = mae["field"] <= .2
            tests["standard_p95"] = tails["field"] <= .5
        else:
            tests[panel] = mae["field"] <= .5 and mae["field"] < mae["zero"]
    interval = lower_interval(blocks)
    check_close(interval, report["standard_block_bootstrap"]["percentile_95_pp"],
                "block bootstrap")
    tests["positive_interval"] = bool(interval[0] > 0)
    require(tests == report["checks"] and report["lab_shadow_eligible"] is all(tests.values())
            and report["production_authorized"] is False, "decision differs")
    return {"guests": guests, "intervals": intervals, "pairs": len(saved),
            "decision_checks": len(tests), "blocks": len(blocks)}


def run(dest, scores):
    model = document(dest / "model.json")
    forecasts = document(dest / "forecasts.json")
    samples, features, rates, summary = recheck_fit(dest, model)
    predictions, count = reconstruct(samples, features, rates, forecasts)
    summary["forecast_values"] = count
    if scores:
        summary.update(check_scores(dest, predictions, {key[-1] for key in predictions}))
    print(json.dumps(summary, sort_keys=True, indent=2))
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dest", type=Path, default=DATA)
    cli.add_argument("--scores", action="store_true",
                     help="also independently recalculate the trial errors and numerical gates")
    run(**vars(cli.parse_args()))
