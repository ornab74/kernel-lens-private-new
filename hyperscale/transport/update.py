"""Learn transferable and job-specific corrections to verified field effects.

The only fitting inputs are the historical field model and the first study's
standard observations. The new kernel supplies reference counts and profiles
at prediction time. No measured candidate inputs are accepted here.
"""

from collections import Counter
from fractions import Fraction
import numpy as np

from ..unseen.design import RECIPES, RELEASES, require, schedule
from ..unseen.model import means, predictions, terms
from ..unseen.records import PANELS
from .design import CANDIDATES


CHANNELS = tuple(terms())
GRID = tuple((shared, local) for shared in (0., .02, .1, .5)
             for local in (0., .02, .1, .5))
UNIT = 100_000_000
FLOOR = .05


def matrices(model, panel, recipes):
    """Per-entry physical predictions in percentage points for each job.

    Shape is jobs x recipes x channels. Summing the last axis corresponds
    to the original model with unmodified rates.
    """
    baseline = means(model, panel)
    counts = np.array([float(baseline[k]) for k in PANELS[panel]])
    out = np.zeros((len(counts), len(recipes), len(CHANNELS)))
    for c, (label, (needed, feature)) in enumerate(terms().items()):
        weight = model["rates"]["field"][label]/model["scale"]
        hits = [model["features"][panel][k][feature] for k in PANELS[panel]]
        active = [set(needed) <= set(v) for v in recipes]
        out[:, :, c] = np.outer(100*weight*np.array(hits)/counts, active)
    require(np.all(np.isfinite(out)) and min(counts) > 0, "bad exposure data")
    return out, counts/counts.sum()


def training_rows(source):
    """Ignore external outcomes. Check each assignment and pairing explicitly."""
    rows = [r for r in source if r["panel"] == "standard"]
    population = {(release, r["cycle"], r["block"], r["build"])
                  for release in RELEASES for r in schedule(release, "standard")
                  if r["build"] != "reference"}
    actual = {(r["release"], r["cycle"], r["block"], r["build"]) for r in rows}
    require(actual == population and len(rows) == len(population), "different update cohort")
    require(len({r["candidate"] for r in rows}) == 240, "reused candidate measurements")
    require(set(Counter(r["reference"] for r in rows).values()) == {4},
            "invalid shared reference multiplicity")
    require({r["reference"] for r in rows}.isdisjoint(r["candidate"] for r in rows),
            "reference also used as candidate")
    groups = {(r["release"], r["block"], r["reference"]) for r in rows}
    require(len(groups) == 60, "reference assigned to wrong block")
    return rows


def folds(rows):
    """Exclude all appearances of one recipe and all their control siblings."""
    for k in RECIPES:
        controls = {r["reference"] for r in rows if r["build"] == k}
        valid = [i for i, r in enumerate(rows) if r["build"] == k]
        train = [i for i, r in enumerate(rows) if r["reference"] not in controls]
        require(len(valid) == 10 and len(train) == 200, "invalid control exclusion")
        yield k, train, valid


def moments(x, y, cells):
    """Compute sufficient statistics using only the current training fold."""
    require(x.shape[:2] == y.shape and len(cells) == y.shape[1], "bad fit dimensions")
    require(np.all(np.isfinite(x)) and np.all(np.isfinite(y)), "nonfinite update input")
    noise = np.zeros(len(y))
    groups = {}
    for i, cell in enumerate(cells):
        groups.setdefault(cell, []).append(i)
    for idx in groups.values():
        z = y[:, idx]
        noise += ((z-z.mean(axis=1, keepdims=True))**2).sum(axis=1)
    require(len(cells) > len(groups), "missing repetitions")
    variance = np.maximum(FLOOR**2, noise/(len(cells)-len(groups)))
    residual = y - x.sum(axis=2)
    weighted = x.transpose(0, 2, 1)/variance[:, None, None]
    return weighted @ x, weighted @ residual[:, :, None]


def partial_pool(gram, rhs, shared, local):
    """Eliminate all local terms, solve one small shared system, back-substitute.

    Minimize weighted squared residuals with penalties ||u||²/shared² and
    sum_j ||v_j||²/local². A zero width fixes those corrections at zero.
    """
    require(shared >= 0 and local >= 0, "invalid shrinkage")
    eye = np.eye(gram.shape[-1])
    shared_delta = np.zeros_like(rhs[0])
    if local:
        effective = np.linalg.inv(eye + local**2*gram)
        a, b = effective @ gram, effective @ rhs
    else:
        a, b = gram, rhs
    if shared:
        shared_delta = np.linalg.solve(a.sum(axis=0) + eye/shared**2, b.sum(axis=0))
    corrections = np.zeros_like(rhs)
    if local:
        corrections = local**2 * (b - a @ shared_delta)
    updated = 1 + shared_delta + corrections
    # Stabilize transport. No channel may reverse sign or more than double.
    return (np.rint(np.clip(1+shared_delta[:, 0], 0, 2)*UNIT).astype(np.int64),
            np.rint(np.clip(updated[:, :, 0], 0, 2)*UNIT).astype(np.int64))


def learn(model, observations):
    rows = training_rows(observations)
    x, mix = matrices(model, "standard", [RECIPES[r["build"]] for r in rows])
    y = np.array([[r["observed_jobs_pct"][j] for r in rows] for j in PANELS["standard"]])
    cells = [(r["release"], r["build"]) for r in rows]
    measured = np.array([r["measured_pct"] for r in rows])
    require(np.all(np.isfinite(measured)), "invalid suite measurements")
    heldout = np.full((len(GRID), len(rows)), np.nan)
    jobs = np.full_like(heldout, np.nan)
    for _, train, valid in folds(rows):
        a, b = moments(x[:, train, :], y[:, train], [cells[i] for i in train])
        for pos, penalties in enumerate(GRID):
            _, scale = partial_pool(a, b, *penalties)
            pct = np.einsum("jrc,jc->jr", x[:, valid, :], scale/UNIT)
            heldout[pos, valid] = mix @ pct
            jobs[pos, valid] = np.abs(pct-y[:, valid]).mean(axis=0)
    require(np.all(np.isfinite(heldout)) and np.all(np.isfinite(jobs)), "incomplete validation")
    score = np.abs(heldout - measured[None, :]).mean(axis=1)
    selection = [{"shared": g, "local": l, "cv_mae_pp": round(float(m), 10),
                  "cv_job_mae_pp": round(float(j), 10)}
                 for (g, l), m, j in zip(GRID, score, jobs.mean(axis=1), strict=True)]
    index = min(range(len(GRID)), key=lambda i: selection[i]["cv_mae_pp"])
    common, by_job = partial_pool(*moments(x, y, cells), *GRID[index])
    return {"schema": 1, "channels": list(CHANNELS), "jobs": list(PANELS["standard"]),
            "quantization": UNIT, "common": common.tolist(), "by_job": by_job.tolist(),
            "validation": selection, "selected_index": index, "rows": len(rows),
            "folds": len(RECIPES), "train_rows_per_fold": 200, "validation_rows_per_fold": 10}


def apply(model, learned, panel, recipe):
    """Transport shared corrections to all panels, job effects to known jobs."""
    require(learned["channels"] == list(CHANNELS) and learned["jobs"] == list(PANELS["standard"])
            and learned["quantization"] == UNIT, "different update coordinates")
    base = means(model, panel)
    by_job = {}
    contributions = {}
    weights = model["rates"]["field"]
    for j, job in enumerate(PANELS[panel]):
        delta = Fraction()
        mult = learned["by_job"][j] if panel == "standard" else learned["common"]
        require(len(mult) == len(CHANNELS) and all(type(m) is int and 0 <= m <= 2*UNIT for m in mult),
                "invalid channel multipliers")
        for c, (label, (needed, feature)) in enumerate(terms().items()):
            if set(needed) <= set(recipe):
                v = Fraction(weights[label]*mult[c]*model["features"][panel][job][feature],
                             model["scale"]*UNIT)
                contributions[label] = contributions.get(label, 0) + v
                delta += v
        require(base[job]+delta > 0, "invalid instruction forecast")
        by_job[job] = round(float(100*delta/base[job]), 12)
    total = round(float(100*sum(contributions.values())/sum(base.values())), 12)
    return total, by_job, {k: round(float(v), 6) for k, v in contributions.items()}


def forecast(source, target, learned):
    out = predictions(source, recipes=CANDIDATES)
    adapted = predictions(target, recipes=CANDIDATES)
    for panel in PANELS:
        for name, recipe in CANDIDATES.items():
            row, transfer = out[panel][name], adapted[panel][name]
            total, jobs, effects = apply(target, learned, panel, recipe)
            for k in ("suite_pct", "job_pct"):
                row[k]["reprofiled"] = transfer[k]["field"]
            row["suite_pct"]["updated"] = total
            row["job_pct"]["updated"] = jobs
            row["updated_by_channel"] = effects
    return out
