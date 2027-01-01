"""Forecast from four source releases, then propagate one calibration residual."""

from collections import Counter
from math import fsum
from statistics import variance

import numpy as np

from ..forward import design as third, learn as prior
from ..transport import design as second
from ..unseen import design as first, model
from ..unseen.design import require
from ..unseen.records import PANELS
from .design import ANCHOR, CANDIDATES, TARGETS


RELEASES = (*prior.PREVIOUS, third.RELEASE)
TERMS = prior.TERMS_ORDER
PENALTIES = (32., 2., .125)
STEPS = 32
OPTIONS = tuple((p, mode, penalty) for p in (0, 1) for mode, penalty in
                [("none", None), *((m, k) for m in ("edit", "event") for k in PENALTIES)])
COLD = ("zero", "historical", "sum", "reprofiled", "frozen", "refit", "cold")


def magnitude(stock, panel):
    """Unsigned event contributions by job and term, in percentage points."""
    counts = model.means(stock, panel)
    weights = stock["rates"]["field"]
    return np.array([[100*fsum(abs(weights[t+"/"+h])*stock["features"][panel][j][h]
                               for h in model.TERMS[t])/stock["scale"]/float(counts[j])
                      for t in TERMS] for j in PANELS[panel]])


def history(one, two, three, stocks, panel):
    """No target labels or profiles. Reconcile all 698 old comparison rows."""
    rows = [r for r in one if r["panel"] == panel]
    for group, source in ((second, two), (third, three)):
        rows.extend(dict(r, release=group.RELEASE) for r in source if r["panel"] == panel)
    expected = {(v, r["cycle"], r["block"], r["build"]) for v in RELEASES
                for r in (first.schedule(v, panel) if v in first.RELEASES else
                          (second if v == second.RELEASE else third).schedule(panel))
                if r["build"] != "reference"}
    actual = {(r["release"], r["cycle"], r["block"], r["build"]) for r in rows}
    require(len(rows) == len(expected) and actual == expected, "incomplete source comparisons")
    control = np.array([r["reference"] for r in rows])
    blocks = {(r["release"], r["block"]) for r in rows}
    require(len({r["candidate"] for r in rows}) == len(rows)
            and set(control).isdisjoint(r["candidate"] for r in rows)
            and len({(r["release"], r["block"], r["reference"]) for r in rows})
            == len(set(control)) == len(blocks), "incorrect historical control group")
    programs = {**dict.fromkeys(first.RELEASES, first.RECIPES),
                second.RELEASE: second.CANDIDATES, third.RELEASE: third.CANDIDATES}
    recipe = [programs[r["release"]][r["build"]] for r in rows]
    x = np.asarray([prior.indicators(z) for z in recipe], float)
    versions = np.array([r["release"] for r in rows])
    reference = {v: prior.reference(stocks[v], panel) for v in RELEASES}
    physical = np.array([a @ reference[v][0] for a, v in zip(x, versions, strict=True)])
    mix = np.array([reference[v][1] for v in versions])
    obs = [r["observed_jobs_pct"] if r["release"] in first.RELEASES else r["job_pct"]
           for r in rows]
    require(all(set(d) == set(PANELS[panel]) for d in obs), "invalid source outcomes")
    y = np.array([[d[j] for j in PANELS[panel]] for d in obs])
    suite = np.array([r["measured_pct"] for r in rows])
    require(all(np.isfinite(a).all() for a in (y, suite, physical, mix)), "nonfinite source")
    return prior.Samples(x, y, suite, physical, mix, np.array([prior.mask(z) for z in recipe]),
                         control, versions)


def design(x, releases, scales, denom, mode):
    m = next(iter(scales.values())).shape[0]
    if mode == "edit":
        return np.broadcast_to(x[:, None, :], (len(x), m, len(TERMS)))
    require(mode == "event", "unrecognized features")
    return x[:, None, :]*np.array([scales[v] for v in releases])/denom


def fit(data, scales):
    """Closed form solutions, sharing a factorization between the two priors."""
    n, jobs = data.y.shape
    sizes = Counter(data.releases)
    require(len(sizes) > 1 and set(sizes) <= scales.keys(), "insufficient releases")
    denom = np.maximum(1e-6, np.max([scales[v] for v in sorted(sizes)], axis=0))
    w = np.array([n/(len(sizes)*sizes[v]) for v in data.releases])
    rhs = np.stack([data.y, data.y-data.prior], axis=-1)
    out = {}
    for mode in ("edit", "event"):
        x = design(data.x, data.releases, scales, denom, mode)
        z = prior.precision_times(x.reshape(n, -1), data.controls).reshape(x.shape)
        a = (z*w[:, None, None]).transpose(1, 2, 0)
        gram = a @ x.transpose(1, 0, 2)
        targets = a @ rhs.transpose(1, 0, 2)
        for k in PENALTIES:
            coef = np.linalg.solve(gram+k*prior.PENALTY, targets)
            require(coef.shape == (jobs, len(TERMS), 2) and np.isfinite(coef).all(), "invalid fit")
            for p in (0, 1):
                out[p, mode, k] = coef[:, :, p]
    return denom, out


def project(fit_result, scales, x, releases, physical):
    denom, coef = fit_result
    features = {mode: design(x, releases, scales, denom, mode) for mode in ("edit", "event")}
    values = [p*physical if mode == "none" else
              p*physical+np.einsum("ijk,jk->ij", features[mode], coef[p, mode, k])
              for p, mode, k in OPTIONS]
    require(np.isfinite(values).all(), "nonfinite forecast")
    return np.array(values)


def combine(data, scales):
    """Greedy averaging with one complete source release omitted in each fold."""
    loss = np.zeros((len(OPTIONS), len(data.x)))
    sizes = {}
    for v in RELEASES:
        valid = data.releases == v
        test, train = data.take(valid), data.take(~valid)
        require(len(test.x) and set(train.controls).isdisjoint(test.controls), "invalid fold")
        estimates = project(fit(train, scales), scales, test.x, test.releases, test.prior)
        loss[:, valid] = np.sum(estimates*test.mix, axis=2)-test.suite
        sizes[v] = {"training": len(train.x), "validation": len(test.x)}
    scale = np.array([1/(len(RELEASES)*sizes[v]["validation"]) for v in data.releases])
    current = np.zeros(len(scale))
    votes, scores = [], []
    for n in range(1, STEPS+1):
        risk = np.abs(loss+current) @ scale/n
        rank = [round(float(v), 10) for v in risk]
        choice = rank.index(min(rank))
        votes.append(choice)
        current += loss[choice]
        scores.append(rank[choice])
    return {"folds": sizes, "votes": votes, "training_mae_pp": scores,
            "single_mae_pp": [round(float(x), 10) for x in np.abs(loss) @ scale]}


def calibrate(data, stocks, stock, panel, baseline):
    """Refit both methods on the same rows and expose all voting decisions."""
    scale = {v: magnitude(stocks[v], panel) for v in RELEASES}
    selection = combine(data, scale)
    denom, fit_params = fit(data, scale)
    refit = prior.train(data, diagnostic=True)
    matrix, mix = prior.reference(stock, panel)
    x = np.array([prior.indicators(z) for z in CANDIDATES.values()], float)
    local = {"target": magnitude(stock, panel)}
    experts = project((denom, fit_params), local, x, ["target"]*len(x), x @ matrix)
    combined = experts[selection["votes"]].mean(axis=0)
    require(np.min(combined) > -100, "impossible cold projection")
    record = {**selection, "jobs": list(PANELS[panel]), "rows": len(data.x),
              "blocks": len(set(data.controls)), "refit": refit,
              "scales": denom.round(12).tolist(),
              "coefficients": {str(i): fit_params[t].round(12).tolist()
                               for i, t in enumerate(OPTIONS) if t in fit_params}}
    rows = {}
    for i, (key, recipe) in enumerate(CANDIDATES.items()):
        rows[key] = {"cold": (float(combined[i] @ mix),
                              dict(zip(PANELS[panel], combined[i].tolist(), strict=True)))}
        for name, doc in (("refit", refit), ("frozen", baseline)):
            rows[key][name] = prior.rational(doc["models"]["ensemble"], stock, panel, recipe)
    return record, rows


def train(sources, stocks, target, frozen):
    require(set(stocks) == set(RELEASES) and frozen["terms"] == list(TERMS), "wrong training basis")
    old = model.predictions(stocks["6.12.123"], recipes=CANDIDATES)
    updated = model.predictions(target, recipes=CANDIDATES)
    record = {"terms": list(TERMS), "options": list(map(list, OPTIONS)), "panels": {}}
    forecasts = {}
    for panel in PANELS:
        data = history(*sources, stocks, panel)
        doc, estimates = calibrate(data, stocks, target, panel, frozen["panels"][panel])
        record["panels"][panel] = doc
        forecasts[panel] = {}
        for key, item in estimates.items():
            for m in ("zero", "historical", "sum", "reprofiled"):
                row = (updated if m == "reprofiled" else old)[panel][key]
                name = "field" if m == "reprofiled" else m
                item[m] = row["suite_pct"][name], row["job_pct"][name]
            forecasts[panel][key] = {
                "suite_pct": {m: round(float(item[m][0]), 12) for m in COLD},
                "job_pct": {m: {j: round(float(v), 12) for j, v in item[m][1].items()} for m in COLD}}
    require(sum(d["rows"] for d in record["panels"].values()) == 698, "incomplete history")
    return record, forecasts


def update(stock, cold, anchor, totals, panel):
    """Observe only the specified calibration pair and three unmodified totals."""
    require(len(totals) == 3 and min(totals) > 0 and set(cold) == set(CANDIDATES)
            and anchor["build"] == ANCHOR and anchor["panel"] == panel, "invalid calibration")
    mean = fsum(totals)/3
    noise = max(.01**2, 2*variance([100*t/mean for t in totals]))
    error = anchor["measured_pct"]-cold[ANCHOR]["suite_pct"]["cold"]
    matrix, mix = prior.reference(stock, panel)
    g = np.asarray(prior.indicators(CANDIDATES[ANCHOR]))*(matrix @ mix)
    u = .2**2*g*error/(noise+.2**2*(g @ g))
    doc = {"noise_pp2": noise, "calibration_residual_pp": error,
           "slopes": dict(zip(TERMS, u.tolist(), strict=True))}
    out = {}
    for key, recipe in TARGETS.items():
        item = cold[key]
        jobs = np.array([item["job_pct"]["cold"][j] for j in PANELS[panel]])
        effect = (np.asarray(prior.indicators(recipe))*u) @ matrix
        predictions = dict(item["suite_pct"])
        by_job = dict(item["job_pct"])
        for name, delta in (("copied", np.full_like(jobs, error)), ("updated", effect)):
            require(np.isfinite(delta).all() and min(jobs+delta) > -100, "invalid update")
            predictions[name] = round(float((jobs+delta) @ mix), 12)
            by_job[name] = {j: round(float(x), 12)
                            for j, x in zip(PANELS[panel], jobs+delta, strict=True)}
        out[key] = {"suite_pct": predictions, "job_pct": by_job}
    return doc, out
