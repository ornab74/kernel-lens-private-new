"""Independent square-root GLS calculation for every validation fold and refit."""

from math import sqrt

import numpy as np

from ..unseen.design import require
from . import learn
from .design import JOBS, TARGETS


def whiten(matrix, block, weights):
    # The common direction of a group of m observations has covariance
    # eigenvalue m+1. All orthogonal contrasts have eigenvalue one.
    order = np.argsort(block, kind="stable")
    _, start, counts = np.unique(block[order], return_index=True, return_counts=True)
    result = matrix.copy()
    for size in set(counts.tolist()):
        index = order[start[counts == size, None]+np.arange(size)]
        require((weights[index] == weights[index[:, :1]]).all(), "unequal block weights")
        common = matrix[index].mean(axis=1)
        result[index] += (1/sqrt(1+size)-1)*common[:, None, :]
    return result*np.sqrt(weights[:, None])


def fit(data, train):
    d = data.density[train]
    rms = np.sqrt(np.einsum("ij,ij->j", d, d)/len(d))
    rms[rms == 0] = 1.
    z = data.enabled[train]
    x = np.hstack((z*d/rms, z*d/(d+rms)))
    observed = data.y[train]
    raw = np.column_stack((x, observed, observed-data.prior[train]))
    design = whiten(raw, data.block[train], data.weight[train])
    n = len(learn.CHANNELS)
    penalty = np.array([4. if "*" in k else 1. for k in learn.CHANNELS])
    penalty = np.r_[penalty, 2*penalty]
    y = design[:, -2:]
    estimates = np.zeros((len(learn.OPTIONS), 2*n))
    for index, (prior, kind, lam) in enumerate(learn.OPTIONS):
        if kind == "fixed" or prior == 0:
            continue
        length = n if kind == "linear" else 2*n
        augmented = np.vstack((design[:, :length], np.diag(np.sqrt(lam*penalty[:length]))))
        target = np.vstack((y, np.zeros((length, 2))))
        coeff, _, rank, _ = np.linalg.lstsq(augmented, target, rcond=None)
        require(rank == length, "rank deficient augmented fit")
        for p in (0, 1):
            estimates[learn.OPTIONS.index((p, kind, lam)), :length] = coeff[:, p]
    return rms, estimates


def verify(data, selected, forecast, original, target):
    checked = learn.select(data, engine=fit)
    fold_error = max(float(np.max(abs(np.array(fold["mae_pp"]) -
                                      selected["folds"][name]["mae_pp"])))
                     for name, fold in checked["folds"].items())
    coefficients = np.array(checked["coefficients"])
    require(fold_error < 1e-8 and np.allclose(coefficients, selected["coefficients"],
                                             atol=1e-8, rtol=1e-8), "different validation fit")
    peak = 0.
    for method, row in checked["selection"].items():
        require(row["votes"] == selected["selection"][method]["votes"], "different ensemble")
        # Reconstruct the scalar result directly, without the forecast feature
        # builder or matrix evaluation. Sum in units of instructions as well.
        votes = row["votes"]
        avg = coefficients[votes].mean(axis=0)
        fraction = sum(learn.OPTIONS[i][0] for i in votes)/len(votes)
        for name, recipe in TARGETS.items():
            rec = forecast["forecasts"][name]
            changed = total = 0.
            for j in JOBS:
                b = sum(s[j] for s in target["samples"])/3
                amount = 0.
                for i, (key, (terms, event)) in enumerate(learn.CHANNELS.items()):
                    effect = 0.
                    if all(t in recipe for t in terms):
                        count = target["features"][j][event]
                        rate = original["rates"]["field"][key]/original["scale"]
                        u = count*100/(b*checked["scale"][i])
                        effect = (rate*count*fraction +
                                  b*u*(avg[i]+avg[len(learn.CHANNELS)+i]/(1+u))/100)
                    amount += effect
                    peak = max(peak, abs(100*effect/b-rec["channel_pp"][method][j][key]))
                peak = max(peak, abs(100*amount/b-rec["job_pct"][method][j]))
                changed += amount
                total += b
            peak = max(peak, abs(100*changed/total-rec["suite_pct"][method]))
    require(peak < 1e-8, "different independent prediction")
    return {"groups": len(checked["folds"]), "options": len(learn.OPTIONS),
            "full_rank": True, "same_votes": True, "channel_job_and_suite_agreement_pp": 1e-8}
