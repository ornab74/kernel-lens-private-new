"""Second implementation of the forward fit, forecast and primary endpoint.

Use the published design, raw guest readers and earlier numerical cross-checks.
Do not call the residual learner, scorer or their data preparation routines.
"""

import argparse
from collections import defaultdict
from hashlib import sha256
from math import fsum
from pathlib import Path

import numpy as np

from ..transport import design as old
from ..transport.audit import arrays
from ..unseen import design as first
from ..unseen.audit import (COLS, DESIGN, PANELS, check_close, document, raw_counts,
                            raw_features, recorded)
from ..unseen.design import require
from .design import CANDIDATES, DATA, EXTRA, RELEASE, SEED, schedule

TERMS = tuple(dict.fromkeys(k for k, i in DESIGN))
LABELS = ("ensemble", "corrected", "empirical", "diagonal")
OPTIONS = [[a, p] for a in (1, 0) for p in (None, 128, 32, 8, 2, .5, .125)]


def indicators(rows):
    return np.array([[all(a in row for a in term.split("*")) for term in TERMS]
                     for row in rows], float).reshape(-1, 9)


def stock(root, p, model, edits):
    if root is None:
        return arrays(model, raw_features(p), p, edits)
    folder = root/"setup"/p
    features = raw_features(p, folder/"profile/profiles.tar.gz")
    ys = [raw_counts((f/"serial.txt").read_bytes(), (f/"counters.csv").read_bytes(), PANELS[p])
          for f in (folder/f"stock-{i}" for i in range(1, 4))]
    return arrays(model, features, p, edits, np.mean(ys, axis=0))


def gather(p, original, earlier, model):
    """Read all source responses again from original counter intervals."""
    rows = []
    for v, root in [*((v, original) for v in first.RELEASES), (old.RELEASE, earlier)]:
        plan = first.schedule(v, p) if root == original else old.schedule(p)
        names = first.RECIPES if root == original else old.CANDIDATES
        responses = {(r["block"], r["build"]): recorded(root/"trials"/v/p, r) for r in plan}
        exposure, weights = stock(None if root == original else earlier, p, model, names.values())
        priors = dict(zip(names, exposure.sum(axis=2).T, strict=True))
        for (b, key), y in responses.items():
            if key == "reference":
                continue
            base = responses[b, "reference"]
            z = names[key]
            mask = "".join(k[0] for k in ("smaps", "batch", "filemap", "vmlookup") if k in z)
            rows.append((v, (v, b), mask, z, 100*(y-base)/base,
                         100*(y.sum()-base.sum())/base.sum(), priors[key], weights))
    return rows


def direct(rows, jobs, diagonal):
    """Whiten by Cholesky and solve rectangular fits with explicit penalty rows."""
    x = indicators([r[3] for r in rows])
    jobs = len(jobs)
    y = np.array([r[4] for r in rows]).reshape(-1, jobs)
    f = np.array([r[6] for r in rows]).reshape(-1, jobs)
    data = np.hstack([x, y-f, y])
    if not diagonal:
        clusters = defaultdict(list)
        for i, r in enumerate(rows):
            clusters[r[1]].append(i)
        for idx in clusters.values():
            factor = np.linalg.cholesky(1+np.eye(len(idx)))
            data[idx] = np.linalg.solve(factor, data[idx])
    coefficients = np.zeros((14, 9, jobs))
    penalty = np.diag([2 if "*" in term else 1 for term in TERMS])
    for i in range(1, 7):
        matrix = np.vstack((data[:, :9], np.sqrt(OPTIONS[i][1])*penalty))
        targets = np.vstack((data[:, 9:], np.zeros((9, jobs*2))))
        solution = np.linalg.lstsq(matrix, targets, rcond=None)[0]
        coefficients[i], coefficients[7+i] = np.hsplit(solution, 2)
    return coefficients


def validate_panel(rows, jobs, doc, diagonal):
    masks = sorted({r[2] for r in rows})
    key = "diagonal_cv_mae_pp" if diagonal else "cv_mae_pp"
    require(sorted(doc[key]) == masks, "fold population changed")
    for mask in masks:
        val = [r for r in rows if r[2] == mask]
        references = {r[1] for r in val}
        train = [r for r in rows if r[1] not in references]
        require(len(train) == doc["folds"][mask]["training"]
                and len(val) == doc["folds"][mask]["validation"], "incorrect holdout")
        coef = direct(train, jobs, diagonal)
        features = indicators([r[3] for r in val])
        loss = []
        for (a, _), matrix in zip(OPTIONS, coef, strict=True):
            predicted = features @ matrix + a*np.array([r[6] for r in val])
            loss.append(np.mean([abs(v @ r[7]-r[5]) for r, v in zip(val, predicted, strict=True)]))
        check_close(loss, doc[key][mask], "purged out-of-fold estimates")
    fitted = direct(rows, jobs, diagonal)
    results = {}
    for name in (("diagonal",) if diagonal else LABELS[:-1]):
        options = {"empirical": range(7, 14), "corrected": range(7)}.get(name, range(14))
        votes = []
        model = doc["models"][name]
        for mask in masks:
            values = [round(fsum(doc[key][m][i] for m in masks if m != mask)/(len(masks)-1), 10)
                      for i in options]
            winner = options[values.index(min(values))]
            require(winner == model["votes"][mask], "wrong selection")
            votes.append(winner)
        n = sum(i < 7 for i in votes)
        require(n == model["field_votes"], "wrong prior weight")
        effect = np.mean(fitted[votes], axis=0)
        check_close(effect, model["correction_pct"], "vote-averaged slopes")
        results[name] = n/len(masks), effect
    return results


def forecasts(dest, original, earlier):
    trained = document(dest/"corrections.json")
    model = document(original/"model.json")
    update = document(earlier/"update.json")
    forecast = document(dest/"forecasts.json")
    require(trained["terms"] == list(TERMS) and trained["options"] == OPTIONS and
            update["channels"] == [k+"/"+COLS[i] for k, i in DESIGN], "different feature ordering")
    checked = {}
    for p, jobs in PANELS.items():
        rows = gather(p, original, earlier, model)
        values = {}
        for diagonal in (False, True):
            values.update(validate_panel(rows, jobs, trained["panels"][p], diagonal))
        names = list(CANDIDATES if p == "standard" else EXTRA)
        edits = [CANDIDATES[k] for k in names]
        z = indicators(edits)
        x, w = stock(dest, p, model, edits)
        mult = (np.array(update["by_job"]) if p == "standard" else
                np.tile(update["common"], (len(jobs), 1))) / update["quantization"]
        prior = x.sum(axis=2).T
        estimates = {"reprofiled": prior, "updated": (x*mult[:, None, :]).sum(axis=2).T}
        estimates.update({name: a*prior + z @ delta for name, (a, delta) in values.items()})
        for i, name in enumerate(names):
            item = forecast[p][name]
            for m, results in estimates.items():
                check_close(results[i], [item["job_pct"][m][j] for j in jobs], m+" by job", 1e-8)
                total = results[i] @ w
                check_close(total, item["suite_pct"][m], m+" by suite", 1e-8)
                checked[p, name, m] = float(total)
    return checked


def endpoints(dest, checked):
    """Read raw outcomes and independently resample gains for the three main contrasts."""
    doc = document(dest/"results.json")
    methods = ("reprofiled", "updated", "empirical")
    means = defaultdict(list)
    distribution = np.zeros((10000, len(methods)))
    for p in PANELS:
        rows = schedule(p)
        counts = {(r["block"], r["build"]): int(recorded(dest/"trials"/RELEASE/p, r).sum())
                  for r in rows}
        losses = defaultdict(list)
        gains = defaultdict(lambda: defaultdict(list))
        for r in rows:
            key, b = r["build"], r["block"]
            if key == "reference":
                continue
            truth = 100*(counts[b, key]/counts[b, "reference"]-1)
            for m in (*methods, "ensemble"):
                losses[m].append(abs(checked[p, key, m]-truth))
            label = "extra"
            if p == "standard":
                label = "large" if len(key.rsplit("-", 1)[1]) == 3 else "small"
            gains[r["cycle"], label][b].append([losses[m][-1]-losses["ensemble"][-1]
                                                for m in methods])
        for m, errors in losses.items():
            means[m].append(np.mean(errors))
            check_close(np.mean(errors), doc["by_panel"][p]["methods"][m]["mae_pp"], m, 1e-8)
        for (cycle, label), clusters in gains.items():
            sums = np.array([np.sum(clusters[b], axis=0) for b in sorted(clusters)])
            n = len(sums)
            for i in range(10000):
                raw = sha256(f"{SEED}|bootstrap|{p}|{cycle}|{label}|{i}".encode()).digest()
                indices = [int.from_bytes(raw[j:j+4], "big")*n//2**32 for j in range(0, n*4, 4)]
                distribution[i] += sums[indices].sum(axis=0)/(4*len(losses["ensemble"]))
    for m, values in means.items():
        check_close(np.mean(values), doc["macro_mae_pp"][m], m+" macro", 1e-8)
    for i, method in enumerate(methods):
        endpoints = np.sort(distribution[:, i])[[249, 9749]]
        check_close(endpoints, doc["block_gain_95_pp"]["macro"][method], "paired interval", 2e-8)


def run(dest, original, earlier, scores):
    checked = forecasts(dest, original, earlier)
    require(len(checked) == 336, "incomplete forecast checks")
    print("Verified 64 validation folds, 336 suite estimates and their job forecasts")
    if scores:
        endpoints(dest, checked)
        print("Verified forward primary loss and three block intervals from raw counters")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dest", type=Path, default=DATA)
    cli.add_argument("--original", type=Path, default=first.DATA)
    cli.add_argument("--earlier", type=Path, default=old.DATA)
    cli.add_argument("--scores", action="store_true")
    run(**vars(cli.parse_args()))
