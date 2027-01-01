"""Control-aware corrections to field forecasts on measured workload families."""

from dataclasses import dataclass, fields
from fractions import Fraction
from math import ceil, fsum

import numpy as np

from ..transport import design as second
from ..transport.update import apply as prior_update
from ..unseen import design as first
from ..unseen.design import require
from ..unseen.model import TERMS, means, predictions
from ..unseen.records import PANELS
from .design import CANDIDATES, EXTRA, MEMORY


TERMS_ORDER = tuple(TERMS)
PENALTIES = (None, 128., 32., 8., 2., .5, .125)
ALTERNATIVES = tuple((a, penalty) for a in (1, 0) for penalty in PENALTIES)
PRIORS = np.array([a for a, _ in ALTERNATIVES], float)
PENALTY = np.diag([4 if "*" in k else 1 for k in TERMS_ORDER])
PREVIOUS = (*first.RELEASES, second.RELEASE)
TARGETS = ("ensemble", "empirical", "corrected", "diagonal")


def indicators(recipe):
    return [int(set(k.split("*")) <= set(recipe)) for k in TERMS_ORDER]


def mask(recipe):
    return "".join(k[0] for k in MEMORY if k in recipe)


def reference(model, panel):
    """Terms by jobs in percentage points, followed by the stock job weights."""
    base = means(model, panel)
    jobs = PANELS[panel]
    counts = np.array([float(base[j]) for j in jobs])
    rates = model["rates"]["field"]
    matrix = np.array([[fsum(model["features"][panel][j][h] * rates[k+"/"+h]
                             for h in TERMS[k]) for j in jobs] for k in TERMS_ORDER])
    require(np.isfinite(counts).all() and np.min(counts) > 0, "bad reference counts")
    return 100 * matrix / model["scale"] / counts, counts/counts.sum()


@dataclass(frozen=True)
class Samples:
    x: np.ndarray
    y: np.ndarray
    suite: np.ndarray
    prior: np.ndarray
    mix: np.ndarray
    masks: np.ndarray
    controls: np.ndarray
    releases: np.ndarray

    def take(self, keep):
        return Samples(*(getattr(self, f.name)[keep] for f in fields(self)))


def observations(one, two, models, panel):
    """Strictly the two registered source cohorts, including repeated anchors."""
    rows = [r for r in one if r["panel"] == panel] + [
        dict(r, release=second.RELEASE) for r in two if r["panel"] == panel]
    expected = {(v, s["block"], s["cycle"], s["build"]) for v in PREVIOUS
                for s in (first.schedule(v, panel) if v in first.RELEASES
                          else second.schedule(panel)) if s["build"] != "reference"}
    observed = {(r["release"], r["block"], r["cycle"], r["build"]) for r in rows}
    require(len(rows) == len(expected) and observed == expected, "wrong source assignments")
    controls = {r["reference"] for r in rows}
    blocks = {(r["release"], r["block"]) for r in rows}
    require(len({r["candidate"] for r in rows}) == len(rows)
            and controls.isdisjoint(r["candidate"] for r in rows)
            and len({(r["reference"], r["release"], r["block"]) for r in rows})
            == len(controls) == len(blocks), "incorrect shared controls")
    meta = {v: reference(models[v], panel) for v in PREVIOUS}
    recipes = [(first.RECIPES if r["release"] in first.RELEASES else second.CANDIDATES)[r["build"]]
               for r in rows]
    x = np.array([indicators(z) for z in recipes], float)
    jobs = [r["observed_jobs_pct"] if r["release"] in first.RELEASES else r["job_pct"]
            for r in rows]
    require(all(set(j) == set(PANELS[panel]) for j in jobs), "different source jobs")
    y = np.array([[j[k] for k in PANELS[panel]] for j in jobs])
    suite = np.array([r["measured_pct"] for r in rows])
    versions = np.array([r["release"] for r in rows])
    prior = np.array([row @ meta[v][0] for row, v in zip(x, versions, strict=True)])
    mix = np.array([meta[v][1] for v in versions])
    require(all(np.isfinite(a).all() for a in (y, suite, prior, mix)), "nonfinite source")
    return Samples(x, y, suite, prior, mix, np.array([mask(z) for z in recipes]),
                   np.array([r["reference"] for r in rows]), versions)


def folds(data):
    """Hold out an entire memory subset, purging all shared references."""
    for key in np.unique(data.masks):
        valid = data.masks == key
        train = ~np.isin(data.controls, data.controls[valid])
        yield str(key), train, valid


def precision_times(x, controls):
    """Apply the inverse working covariance without a dense block matrix."""
    _, index, sizes = np.unique(controls, return_inverse=True, return_counts=True)
    sums = np.zeros((len(sizes), x.shape[1]))
    np.add.at(sums, index, x)
    return x - sums[index]/(sizes[index, None]+1)


def coefficients(data, diagonal=False):
    """Positive ridge penalty leaves the prior unchanged on an empty fold."""
    x = data.x
    weighted = x if diagonal else precision_times(x, data.controls)
    gram = weighted.T @ x
    n_jobs = data.y.shape[1]
    rhs = weighted.T @ np.column_stack((data.y-data.prior, data.y))
    out = np.zeros((len(ALTERNATIVES), x.shape[1], n_jobs))
    for j, penalty in enumerate(PENALTIES[1:], 1):
        theta = np.linalg.solve(gram+penalty*PENALTY, rhs)
        out[j], out[j+len(PENALTIES)] = theta[:, :n_jobs], theta[:, n_jobs:]
    require(np.isfinite(out).all(), "invalid corrections")
    return out


def validation(data, diagonal=False):
    scores, sizes = {}, {}
    for key, keep, valid in folds(data):
        fit = coefficients(data.take(keep), diagonal)
        sample = data.take(valid)
        jobs = PRIORS[:, None, None]*sample.prior + sample.x @ fit
        prediction = np.sum(jobs*sample.mix, axis=2)
        losses = np.abs(prediction-sample.suite).mean(axis=1)
        scores[key] = [round(float(x), 10) for x in losses]
        sizes[key] = {"training": int(keep.sum()), "validation": int(valid.sum()),
                      "excluded_siblings": int((~(keep | valid)).sum())}
    require(len(scores) >= 2, "insufficient memory subsets")
    return scores, sizes


def vote(scores, fit, prior=None):
    indices = [i for i, (a, _) in enumerate(ALTERNATIVES) if prior is None or a == prior]
    selected = {}
    for omit in scores:
        def objective(i):
            return round(fsum(row[i] for k, row in scores.items() if k != omit)/(len(scores)-1), 10)
        selected[omit] = min(indices, key=objective)
    votes = list(selected.values())
    delta = fit[votes].mean(axis=0)
    return {"votes": selected, "field_votes": int(PRIORS[votes].sum()),
            "correction_pct": [[round(float(c), 10) for c in row] for row in delta]}


def train(data, *, diagnostic=False):
    scores, sizes = validation(data)
    fit = coefficients(data)
    models = {"ensemble": vote(scores, fit)}
    doc = {"rows": len(data.x), "blocks": len(set(data.controls)), "folds": sizes,
           "cv_mae_pp": scores, "models": models}
    if not diagnostic:
        other, _ = validation(data, diagonal=True)
        doc["diagonal_cv_mae_pp"] = other
        models["empirical"] = vote(scores, fit, prior=0)
        models["corrected"] = vote(scores, fit, prior=1)
        models["diagonal"] = vote(other, coefficients(data, diagonal=True))
    return doc


def predict(entry, x, prior, mix):
    a = entry["field_votes"]/len(entry["votes"])
    delta = np.asarray(entry["correction_pct"])
    jobs = prior*a + x @ delta
    require(np.isfinite(jobs).all() and np.min(jobs) > -100, "impossible forecast")
    return jobs, (jobs*mix).sum(axis=-1)


def diagnostic_band(data):
    """Refit every tuning fold after removing one release's comparison rows."""
    fits, maxima = {}, []
    for v in PREVIOUS:
        valid = data.releases == v
        fit = train(data.take(~valid), diagnostic=True)
        sample = data.take(valid)
        _, pred = predict(fit["models"]["ensemble"], sample.x, sample.prior, sample.mix)
        error = np.abs(pred-sample.suite)
        block = [round(float(max(error[sample.controls == token])), 10)
                 for token in np.unique(sample.controls)]
        fits[v] = dict(rows=len(sample.x), blocks=len(block), votes=fit["models"]["ensemble"]["votes"],
                       max_errors_pp=block)
        maxima.extend(block)
    rank = min(len(maxima), ceil(9*(len(maxima)+1)/10))
    return {"releases": fits, "blocks": len(maxima), "rank": rank,
            "half_width_pp": sorted(maxima)[rank-1]}


def fit(one, two, historical, adapted):
    models = {**dict.fromkeys(first.RELEASES, historical), second.RELEASE: adapted}
    result = {"terms": list(TERMS_ORDER), "options": [list(a) for a in ALTERNATIVES], "panels": {}}
    for panel, jobs in PANELS.items():
        data = observations(one, two, models, panel)
        require(len(data.x) == (330 if panel == "standard" else 54)
                and len(set(data.masks)) == 8, "incomplete calibration grid")
        result["panels"][panel] = {**train(data), "band": diagnostic_band(data), "jobs": list(jobs)}
    return result


def rational(entry, model, panel, recipe):
    """Evaluate rounded slopes once in exact units for portable replay."""
    counts = means(model, panel)
    weight = Fraction(entry["field_votes"], len(entry["votes"]))
    enabled = [i for i, active in enumerate(indicators(recipe)) if active]
    rates = model["rates"]["field"]
    estimates = {}
    for j, job in enumerate(PANELS[panel]):
        hits = model["features"][panel][job]
        change = Fraction()
        for i in enabled:
            term = TERMS_ORDER[i]
            effect = sum(hits[event]*rates[term+"/"+event] for event in TERMS[term])
            slope = Fraction(str(entry["correction_pct"][i][j]))
            change += weight*effect/model["scale"] + counts[job]*slope/100
        estimates[job] = change
    jobs = {k: round(float(100*v/counts[k]), 12) for k, v in estimates.items()}
    suite = round(float(100*sum(estimates.values())/sum(counts.values())), 12)
    return suite, jobs


def forecast(original, target, previous, trained):
    """No forward measurements, trial IDs or evaluation counts are inputs."""
    require(trained["terms"] == list(TERMS_ORDER), "term ordering mismatch")
    baseline = predictions(original, recipes=CANDIDATES)
    forecasts = {}
    for p, jobs in PANELS.items():
        doc = trained["panels"][p]
        require(doc["jobs"] == list(jobs), "job ordering mismatch")
        matrix, mix = reference(target, p)
        forecasts[p] = {}
        for key in (CANDIDATES if p == "standard" else EXTRA):
            recipe = CANDIDATES[key]
            raw = baseline[p][key]
            suite, by_job = dict(raw["suite_pct"]), dict(raw["job_pct"])
            x = np.asarray(indicators(recipe))
            prior = x @ matrix
            suite["reprofiled"] = round(float(prior @ mix), 12)
            by_job["reprofiled"] = dict(zip(jobs, (round(float(v), 12) for v in prior), strict=True))
            suite["updated"], by_job["updated"], _ = prior_update(target, previous, p, recipe)
            for method in TARGETS:
                entry = doc["models"][method]
                vector, scalar = predict(entry, x, prior, mix)
                suite[method], by_job[method] = rational(entry, target, p, recipe)
                require(abs(suite[method]-scalar) < 1e-9
                        and max(abs(vector[i]-by_job[method][j]) for i, j in enumerate(jobs)) < 1e-9,
                        "exact and matrix forecasts differ")
            forecasts[p][key] = {"suite_pct": suite, "job_pct": by_job,
                                 "half_width_pp": doc["band"]["half_width_pp"]}
    return forecasts
