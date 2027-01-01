"""Pool physical event rates across jobs without a target job or build intercept."""

from collections import Counter
import csv
from dataclasses import dataclass
from math import fsum

import numpy as np

from ..crossseries import design as cross
from ..forward import design as forward
from ..transport import design as transport
from ..unseen import design as first, model
from ..unseen.design import LAB, require
from ..unseen.records import PANELS
from .design import JOBS, TARGETS


SOURCES = (first, transport, forward, cross)
CHANNELS = model.terms()
WIDTH = len(CHANNELS)
PENALTY = np.array([4. if "*" in name else 1. for name in CHANNELS])
OPTIONS = [(prior, kind, weight) for prior in (1, 0)
           for kind, weight in [("fixed", None), *((m, w) for m in ("linear", "bounded")
                                                    for w in (10., 1., .1, .01))]]
METHODS = ("transfer", "field", "zero_prior", "exposure", "historical", "zero")


@dataclass
class Design:
    density: np.ndarray
    enabled: np.ndarray
    weight: np.ndarray
    prior: np.ndarray
    y: np.ndarray
    block: np.ndarray
    family: np.ndarray


def groups():
    with (LAB/"guest/cases.tsv").open() as f:
        names = {r["id"]: r["group"] for r in csv.DictReader(f, delimiter="\t")
                 if r["id"] != "noop"}
    for panel, jobs in PANELS.items():
        if panel != "standard":
            names.update(dict.fromkeys(jobs, panel))
    require(len(names) == 49 and len(set(names.values())) == 12 and not set(names) & set(JOBS),
            "incorrect tuning or held-out job set")
    return names


def coefficients(source, key):
    return np.array([source["rates"][key].get(name, 0)/source["scale"] for name in CHANNELS])


def density(features, count):
    require(count > 0, "invalid stock instruction count")
    return [100*features[k]/count for _, k in CHANNELS.values()]


def activate(recipe):
    return [set(required) <= set(recipe) for required, _ in CHANNELS.values()]


def source_rows(previous, stocks):
    family = groups()
    expected, unique, blocks, identities = set(), set(), {}, set()
    hit, active, outcome, ids, names = [], [], [], [], []
    original = stocks["6.12.123"]
    for module, rows in zip(SOURCES, previous, strict=True):
        releases = first.RELEASES if module is first else (module.RELEASE,)
        for version in releases:
            require(stocks[version]["rates"] == original["rates"] and
                    stocks[version]["scale"] == original["scale"], "changed historical rates")
            for panel in PANELS:
                allocation = (module.schedule(version, panel) if module is first
                              else module.schedule(panel))
                expected.update((version, panel, r["cycle"], r["block"], r["build"])
                                for r in allocation if r["build"] != "reference")
        for r in rows:
            version = r["release"] if module is first else module.RELEASE
            p, b, name = r["panel"], r["block"], r["build"]
            key = version, p, r["cycle"], b, name
            cube = r["observed_jobs_pct"] if module is first else r["job_pct"]
            require(key in expected and key not in unique and version in releases and
                    set(cube) == set(PANELS[p]) and r["candidate"] not in identities,
                    "training assignment mismatch")
            require(blocks.setdefault((version, p, b), r["reference"]) == r["reference"],
                    "different shared controls")
            unique.add(key)
            identities.add(r["candidate"])
            stock = stocks[version]
            base = stock["counts"][p]["base"]
            for job in PANELS[p]:
                count = base["sums"][job]/base["n"]
                hit.append(density(stock["features"][p][job], count))
                active.append(activate(module.ALL[name]))
                outcome.append(cube[job])
                ids.append((r["reference"], job))
                names.append(job)
    require(unique == expected and len(unique) == 842 and len(blocks) == 254 and
            len(identities | set(blocks.values())) == 1096, "incomplete source schedule")
    lookup = {key: i for i, key in enumerate(sorted(set(ids)))}
    frequencies = Counter(names)
    d, z, y = np.array(hit), np.array(active), np.array(outcome, dtype=float)
    require(np.all(np.isfinite(y)) and np.all(y > -100) and np.all(d >= 0)
            and np.all(np.isfinite(d)), "invalid source features or outcome")
    return Design(d, z, np.array([1/frequencies[j] for j in names]),
                  (d*z) @ coefficients(original, "field"), y,
                  np.array([lookup[k] for k in ids]), np.array([family[k] for k in names]))


def features(d, z, scale):
    u = d/scale
    x = z*u
    return np.concatenate((x, x/(1+u)), axis=1)


def precision(values, ids, weight):
    """Apply each block's inverse covariance to all response and feature columns."""
    totals = np.zeros((int(ids.max())+1, values.shape[1]))
    np.add.at(totals, ids, values)
    return (values-totals[ids]/(1+np.bincount(ids)[ids, None]))*weight[:, None]


def fit(data, train):
    d, z = data.density[train], data.enabled[train]
    scale = np.sqrt(np.mean(d*d, axis=0))
    scale[scale == 0] = 1.
    x = features(d, z, scale)
    columns = np.column_stack((x, data.y[train], data.y[train]-data.prior[train]))
    gram = x.T @ precision(columns, data.block[train], data.weight[train])
    penalty = np.concatenate((PENALTY, 2*PENALTY))
    coefficients = np.zeros((len(OPTIONS), x.shape[1]))
    for index, (prior, kind, lam) in enumerate(OPTIONS):
        if kind == "fixed":
            continue
        n = WIDTH if kind == "linear" else 2*WIDTH
        system = gram[:n, :n]+np.diag(lam*penalty[:n])
        coefficients[index, :n] = np.linalg.solve(system, gram[:n, 2*WIDTH+prior])
    return scale, coefficients


def predictions(scale, coef, d, z, prior):
    return features(d, z, scale) @ coef.T + prior[:, None]*np.array([s[0] for s in OPTIONS])


def votes(held, observed, weight, allowed):
    choice, loss = [], []
    total = np.zeros_like(observed)
    for step in range(1, 33):
        errors = abs((total[:, None]+held)/step-observed[:, None])
        scores = (weight @ errors)/weight.sum()
        best = min(allowed, key=lambda i: (round(float(scores[i]), 10), i))
        choice.append(best)
        total += held[:, best]
        loss.append(float(scores[best]))
    return {"votes": choice, "validation_mae_pp": loss}


def select(data, engine=fit):
    held = np.empty((len(data.y), len(OPTIONS)))
    diagnostics = {}
    for family in sorted(set(data.family.tolist())):
        test = data.family == family
        scale, coef = engine(data, ~test)
        result = predictions(scale, coef, data.density[test], data.enabled[test], data.prior[test])
        held[test] = result
        diagnostics[family] = {"rows": int(test.sum()), "mae_pp": np.average(
            abs(result-data.y[test, None]), weights=data.weight[test], axis=0).tolist()}
    require(np.isfinite(held).all(), "invalid validation prediction")
    decisions = {method: votes(held, data.y, data.weight, allowed) for method, allowed in (
        ("transfer", list(range(len(OPTIONS)))),
        ("zero_prior", [i for i, v in enumerate(OPTIONS) if v[0] == 0]))}
    scale, coef = engine(data, np.ones(len(data.y), dtype=bool))
    return {"channels": list(CHANNELS), "options": OPTIONS, "folds": diagnostics,
            "selection": decisions, "scale": scale.tolist(), "coefficients": coef.tolist(),
            "rows": len(data.y), "max_density": data.density.max(axis=0).tolist()}


def forecast(fit_record, original, target):
    counts = np.array([fsum(s[j] for s in target["samples"])/3 for j in JOBS])
    d = np.array([density(target["features"][j], count)
                  for j, count in zip(JOBS, counts, strict=True)])
    scale, coef = (np.array(fit_record[k]) for k in ("scale", "coefficients"))
    rates, main = (coefficients(original, k) for k in ("field", "exposure"))
    median = model.controls(original, (), "standard")["historical"]
    historical = float(100*sum(median.values())/sum(model.means(original, "standard").values()))
    summary = {}
    for name, recipe in TARGETS.items():
        z = np.tile(activate(recipe), (len(JOBS), 1))
        x = features(d, z, scale)
        prior = z*d*rates
        values = {"zero": np.zeros(len(JOBS)), "historical": np.full(len(JOBS), historical),
                  "field": prior.sum(axis=1), "exposure": (z*d*main).sum(axis=1)}
        components = {}
        for method, selection in fit_record["selection"].items():
            ensemble = selection["votes"]
            v = coef[ensemble].mean(axis=0)
            induced = x*v
            total = (prior*np.mean([OPTIONS[i][0] for i in ensemble]) +
                     induced[:, :WIDTH] + induced[:, WIDTH:])
            values[method] = total.sum(axis=1)
            components[method] = {j: dict(zip(CHANNELS, total[k].tolist(), strict=True))
                                  for k, j in enumerate(JOBS)}
            via_matrix = predictions(scale, coef, d, z, values["field"])[:, ensemble].mean(axis=1)
            require(np.allclose(values[method], via_matrix, rtol=1e-10, atol=1e-10),
                    "channel contributions do not sum")
        require(set(values) == set(METHODS) and
                all(np.isfinite(v).all() and min(v) > -100 for v in values.values()),
                "invalid job forecast")
        summary[name] = {"job_pct": {m: dict(zip(JOBS, v.tolist(), strict=True))
                                     for m, v in values.items()},
                         "suite_pct": {m: float(np.average(v, weights=counts))
                                       for m, v in values.items()}, "channel_pp": components}
    return {"forecasts": summary, "extrapolation": {j: [name for name, flag in zip(
        CHANNELS, row > np.array(fit_record["max_density"]), strict=True) if flag]
        for j, row in zip(JOBS, d, strict=True)}, "stock_counts": dict(zip(JOBS, counts.tolist()))}
