"""Numerical replication of the transport fit, reference effects and endpoint.

Use the registered designs and the independent raw-table readers. Do not call
the update solver, prediction implementation, or original statistical routines.
"""

import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import product
from pathlib import Path

import numpy as np

from ..unseen.audit import (COLS, DESIGN, PANELS, check_close, design_matrix, document,
                            raw_counts, raw_features, recorded)
from ..unseen.design import DATA as ORIGINAL, RECIPES, require
from .design import CANDIDATES, DATA, NEW, RELEASE, SEED, schedule


def arrays(model, features, panel, recipes, baseline=None):
    rates = [model["rates"]["field"][term+"/"+COLS[i]] / 1e6 for term, i in DESIGN]
    if baseline is None:
        d = model["counts"][panel]["base"]
        baseline = np.array([d["sums"][k]/d["n"] for k in PANELS[panel]])
    matrix = np.stack([design_matrix(features, recipe) for recipe in recipes], axis=1)
    return matrix * rates * 100 / baseline[:, None, None], baseline/baseline.sum()


def reduced(x, y, groups):
    """QR-reduce each job's complete design including its residual column."""
    cells = defaultdict(list)
    for i, g in enumerate(groups):
        cells[g].append(i)
    err = np.concatenate([y[:, indices]-y[:, indices].mean(axis=1)[:, None]
                          for indices in cells.values()], axis=1)
    std = np.maximum(.05, np.linalg.norm(err, axis=1)/np.sqrt(y.shape[1]-len(cells)))
    z = np.concatenate([x, (y-x.sum(axis=2))[:, :, None]], axis=2)
    return np.linalg.qr(z / std[:, None, None], mode="r")


def direct(blocks, shared, local):
    """One augmented joint least-squares problem, including ridge rows."""
    nj, nrows, columns = blocks.shape
    nc = columns - 1
    width = nc * (1+nj)
    A = np.zeros((nj*nrows, width))
    penalty = np.zeros(width)
    if shared:
        A[:, :nc] = blocks[:, :, :-1].reshape(-1, nc)
        penalty[:nc] = 1/shared
    if local:
        penalty[nc:] = 1/local
        for j in range(nj):
            A[j*nrows:(j+1)*nrows, (j+1)*nc:(j+2)*nc] = blocks[j, :, :-1]
    used = np.flatnonzero(np.any(A, axis=0))
    beta = np.zeros(width)
    if len(used):
        system = np.vstack([A[:, used], np.diag(penalty[used])])
        obs = np.r_[blocks[:, :, -1].ravel(), np.zeros(len(used))]
        solution, _, rank, _ = np.linalg.lstsq(system, obs, rcond=None)
        require(rank == len(used), "rank loss in augmented update")
        beta[used] = solution
    g = 1+beta[:nc]
    v = g + beta[nc:].reshape(nj, nc)
    return np.rint(np.clip(g, 0, 2)*1e8)/1e8, np.rint(np.clip(v, 0, 2)*1e8)/1e8


def check_update(original, model, learned):
    rows = [r for r in document(original/"pairs.json") if r["panel"] == "standard"]
    labels = [term+"/"+COLS[i] for term, i in DESIGN]
    require(learned["channels"] == labels and learned["jobs"] == PANELS["standard"]
            and learned["quantization"] == 100000000, "wrong update coordinates")
    x, mix = arrays(model, raw_features("standard"), "standard", [RECIPES[r["build"]] for r in rows])
    y = np.array([[r["observed_jobs_pct"][k] for r in rows] for k in PANELS["standard"]])
    targets = np.array([r["measured_pct"] for r in rows])
    groups = [(r["release"], r["build"]) for r in rows]
    grid = list(product((0, .02, .1, .5), repeat=2))
    errors = np.full((len(grid), len(rows)), np.nan)
    jobs = np.full_like(errors, np.nan)
    for name in RECIPES:
        # Use assignment identities rather than the recorded reference tokens.
        excluded = {(r["release"], r["block"]) for r in rows if r["build"] == name}
        test = [i for i, r in enumerate(rows) if r["build"] == name]
        train = [i for i, r in enumerate(rows) if (r["release"], r["block"]) not in excluded]
        require(len(train) == 200 and len(test) == 10, "incorrect fold")
        compressed = reduced(x[:, train, :], y[:, train], [groups[i] for i in train])
        for i, params in enumerate(grid):
            _, scale = direct(compressed, *params)
            estimated = (x[:, test, :]*scale[:, None, :]).sum(axis=2)
            errors[i, test] = abs(mix @ estimated - targets[test])
            jobs[i, test] = abs(estimated-y[:, test]).mean(axis=0)
    mae = errors.mean(axis=1)
    require(len(learned["validation"]) == len(grid), "incomplete penalty sweep")
    for i, row in enumerate(learned["validation"]):
        require(grid[i] == (row["shared"], row["local"]), "unrecognized penalty")
        check_close(mae[i], row["cv_mae_pp"], "validation MAE", 5e-8)
        check_close(jobs[i].mean(), row["cv_job_mae_pp"], "job validation MAE", 5e-8)
    winner = int(np.argmin(np.round(mae, 10)))
    require(winner == learned["selected_index"], "validation selected a different model")
    common, multipliers = direct(reduced(x, y, groups), *grid[winner])
    check_close(common, np.asarray(learned["common"])/1e8, "global effects", 2e-8)
    check_close(multipliers, np.asarray(learned["by_job"])/1e8, "job effects", 2e-8)
    return common, multipliers


def forecasts(dest, model, common, local):
    doc = document(dest/"forecasts.json")
    reconstructed = {}
    for panel, jobs in PANELS.items():
        root = dest/"setup"/panel
        exposures = raw_features(panel, root/"profile/profiles.tar.gz")
        obs = [raw_counts((f/"serial.txt").read_bytes(), (f/"counters.csv").read_bytes(), jobs)
               for f in (root/f"stock-{k}" for k in (1, 2, 3))]
        x, mix = arrays(model, exposures, panel, CANDIDATES.values(), np.mean(obs, axis=0))
        cold, prior_mix = arrays(model, raw_features(panel), panel, CANDIDATES.values())
        mult = local if panel == "standard" else np.tile(common, (len(jobs), 1))
        for method, values, weights in [("field", cold.sum(axis=2), prior_mix),
                                        ("reprofiled", x.sum(axis=2), mix),
                                        ("updated", (x*mult[:, None, :]).sum(axis=2), mix)]:
            for i, name in enumerate(CANDIDATES):
                row = doc[panel][name]
                check_close(values[:, i], [row["job_pct"][method][j] for j in jobs],
                            method+" job", 2e-6)
                total = weights @ values[:, i]
                check_close(total, row["suite_pct"][method], method+" suite", 2e-7)
                reconstructed[panel, name, method] = total
    return reconstructed


def check_outcomes(dest, estimates):
    report = document(dest/"results.json")
    errors = defaultdict(list)
    gains = defaultdict(list)
    count = 0
    for panel in PANELS:
        folder = dest/"trials"/RELEASE/panel
        rows = schedule(panel)
        totals = {(r["block"], r["build"]): int(recorded(folder, r).sum()) for r in rows}
        for (b, name), value in totals.items():
            if name == "reference":
                continue
            label = panel
            if panel == "standard":
                label = "new" if name in NEW else "anchors"
            truth = 100*(value/totals[b, "reference"]-1)
            for m in ("field", "reprofiled", "updated"):
                errors[label, m].append(abs(estimates[panel, name, m]-truth))
            if label == "new":
                gains[b].append(errors[label, "field"][-1]-errors[label, "updated"][-1])
            count += 1
    for (key, method), sample in errors.items():
        m = report["cohorts"][key]["methods"][method]
        check_close(np.mean(sample), m["mae_pp"], "test MAE", 2e-7)
        check_close(np.quantile(sample, .95, method="inverted_cdf"), m["p95_pp"], "test tail", 2e-7)
    require(count == 144 and len(gains) == 24 and all(len(x) == 3 for x in gains.values()),
            "incorrect response cohort")
    means = [[np.mean(v) for b, v in sorted(gains.items()) if (b-1)//10 == c] for c in range(3)]
    distribution = []
    for i in range(10000):
        values = []
        for c in range(3):
            raw = sha256(f"{SEED}|bootstrap|{c+1}|{i}".encode()).digest()
            values.extend(means[c][n//32] for n in raw[::4])
        distribution.append(sum(values)/24)
    check_close(np.sort(distribution)[[249, 9749]], report["standard_block_gain_95_pp"]["field"],
                "transfer interval", 4e-7)
    return count


def run(dest, original, scores):
    model = document(original/"model.json")
    scales = check_update(original, model, document(dest/"update.json"))
    values = forecasts(dest, model, *scales)
    print("Checked 384 fold fits and", len(values), "suite forecasts and their workload values")
    if scores:
        print("Checked", check_outcomes(dest, values), "new evaluation pairs and primary interval")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--original", type=Path, default=ORIGINAL)
    cli.add_argument("--dest", type=Path, default=DATA)
    cli.add_argument("--scores", action="store_true")
    run(**vars(cli.parse_args()))
