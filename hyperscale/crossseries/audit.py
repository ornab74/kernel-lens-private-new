"""Independently refit from raw counters and profiles using whitened least squares.

This implementation uses the older numerical audits and registered allocations.
It imports neither the new learner nor its score or trial reader.
"""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from math import fsum
from pathlib import Path

import numpy as np

from ..forward import audit as earlier, design as third
from ..transport import design as second
from ..unseen import design as first
from ..unseen.audit import DESIGN, PANELS, SINGLES, check_close, document, raw_counts, recorded
from ..unseen.design import require
from .design import ANCHOR, CANDIDATES, DATA, RELEASE, SEED, TARGETS, schedule


SOURCES = {**dict.fromkeys(first.RELEASES, None), second.RELEASE: second.DATA, third.RELEASE: third.DATA}
OPTIONS = [(p, name, k) for p in (0, 1) for name, k in
           (("none", None), ("edit", 32), ("edit", 2), ("edit", .125),
            ("event", 32), ("event", 2), ("event", .125))]


def fields(dest, p, model):
    """Profile every event channel, then separate signed and unsigned sums."""
    group = np.array([[term == label for label in earlier.TERMS] for term, _ in DESIGN], float)
    info = {}
    for v, folder in {**SOURCES, RELEASE: dest}.items():
        contributions, weights = earlier.stock(folder, p, model, [SINGLES])
        full = contributions[:, 0]
        info[v] = (full @ group, abs(full) @ group, weights)
    return info


def source_rows(p, model, info):
    rows = earlier.gather(p, first.DATA, second.DATA, model)
    root = third.DATA/"trials"/third.RELEASE/p
    raw = {(r["block"], r["build"]): recorded(root, r) for r in third.schedule(p)}
    signed, _, mix = info[third.RELEASE]
    for (b, key), y in raw.items():
        if key == "reference":
            continue
        base = raw[b, "reference"]
        z = third.CANDIDATES[key]
        mask = "".join(k[0] for k in third.MEMORY if k in z)
        rows.append((third.RELEASE, (third.RELEASE, b), mask, z,
                     100*(y-base)/base, 100*(y.sum()-base.sum())/base.sum(),
                     signed @ earlier.indicators([z])[0], mix))
    return rows


def direct(rows, info):
    """Cholesky of the full noise blocks, then rectangular SVD, job by job."""
    versions = Counter(r[0] for r in rows)
    normal = np.maximum(1e-6, np.max([info[v][1] for v in versions], axis=0))
    design = earlier.indicators([r[3] for r in rows])
    by_job = np.array([info[r[0]][1]/normal for r in rows])*design[:, None, :]
    y = np.array([r[4] for r in rows])
    f = np.array([r[6] for r in rows])
    data = np.hstack([design, by_job.reshape(len(rows), -1), y, y-f])
    blocks = defaultdict(list)
    for i, r in enumerate(rows):
        blocks[r[1]].append(i)
    for members in blocks.values():
        v = rows[members[0]][0]
        cov = (np.eye(len(members))+1)*(len(versions)*versions[v]/len(rows))
        data[members] = np.linalg.solve(np.linalg.cholesky(cov), data[members])
    penalty = np.diag([2 if "*" in t else 1 for t in earlier.TERMS])
    weights = np.zeros((len(OPTIONS), y.shape[1], 9))
    for job in range(y.shape[1]):
        for i in range(1, 7):
            _, name, value = OPTIONS[i]
            start = 0 if name == "edit" else (job+1)*9
            a = np.vstack([data[:, start:start+9], penalty*np.sqrt(value)])
            targets = data[:, [job-2*y.shape[1], job-y.shape[1]]]
            b = np.vstack((targets, np.zeros((9, 2))))
            solution, _, rank, _ = np.linalg.lstsq(a, b, rcond=None)
            require(rank == 9, "rank deficient correction")
            weights[i, job], weights[i+7, job] = solution.T
    return normal, weights


def predict(fitted, row, info):
    scale, slopes = fitted
    v, _, _, z, _, _, base, _ = row
    active = earlier.indicators([z])[0]
    design = np.array([active*(info[v][1]/scale if name == "event" else np.ones_like(scale))
                       for _, name, _ in OPTIONS])
    return (design*slopes).sum(axis=2)+np.outer([p for p, _, _ in OPTIONS], base)


def votes(rows, info, report):
    errors = []
    for v in SOURCES:
        fit = direct([r for r in rows if r[0] != v], info)
        diff = [predict(fit, r, info) @ r[7]-r[5] for r in rows if r[0] == v]
        require(len(diff) == report["folds"][v]["validation"], "wrong training fold")
        errors.append(np.stack(diff).T)
    active = [np.zeros(a.shape[1]) for a in errors]
    winners = []
    for i in range(32):
        losses = np.mean([np.mean(abs(a+x), axis=1) for a, x in zip(errors, active, strict=True)],
                         axis=0)/(i+1)
        check_close(min(losses), report["training_mae_pp"][i], "source validation")
        choice = report["votes"][i]
        check_close(losses[choice], min(losses), "voting choice")
        for current, residual in zip(active, errors, strict=True):
            current += residual[choice]
        winners.append(choice)
    return winners


def refit(rows, jobs, report):
    validation = {}
    for mask in sorted({r[2] for r in rows}):
        sample = [r for r in rows if r[2] == mask]
        controls = {r[1] for r in sample}
        coef = earlier.direct([r for r in rows if r[1] not in controls], jobs, False)
        x = earlier.indicators([r[3] for r in sample])
        terms = np.array([r[6] for r in sample])
        loss = []
        for (a, _), residual in zip(earlier.OPTIONS, coef, strict=True):
            response = x @ residual + a*terms
            loss.append(np.mean([abs(y @ r[7]-r[5]) for y, r in zip(response, sample, strict=True)]))
        validation[mask] = np.array(loss)
        check_close(loss, report["cv_mae_pp"][mask], "refit comparison")
    actual = report["models"]["ensemble"]
    choices = []
    for key in validation:
        risk = np.mean([v for k, v in validation.items() if k != key], axis=0)
        i = actual["votes"][key]
        check_close(risk[i], min(risk), "refit vote")
        choices.append(i)
    delta = earlier.direct(rows, jobs, False)[choices].mean(axis=0)
    check_close(delta, actual["correction_pct"], "expanded comparison")
    return sum(i < 7 for i in choices)/len(choices), delta


def check_cold(dest, panel, model, report, forecasts):
    info = fields(dest, panel, model)
    rows = source_rows(panel, model, info)
    require(len(rows) == report["rows"], "inconsistent refit population")
    choice = votes(rows, info, report)
    full = direct(rows, info)
    check_close(full[0], report["scales"], "exposure scale")
    for k, values in report["coefficients"].items():
        check_close(full[1][int(k)], values, "coefficient")
    w, slope = refit(rows, PANELS[panel], report["refit"])
    signed, _, mix = info[RELEASE]
    projected = {}
    for name, z in CANDIDATES.items():
        x = earlier.indicators([z])[0]
        f = signed @ x
        example = (RELEASE, None, None, z, None, None, f, mix)
        y = predict(full, example, info)[choice].mean(axis=0)
        item = forecasts[name]
        for key, result in [("cold", y), ("refit", w*f+x @ slope), ("reprofiled", f)]:
            check_close(result, [item["job_pct"][key][j] for j in PANELS[panel]], "new jobs")
            check_close(result @ mix, item["suite_pct"][key], "new suite")
        projected[name] = y
    return signed, mix, projected


def check_update(dest, panel, signed, mix, cold, estimates):
    root = dest/"trials"/RELEASE/panel
    raw = {r["build"]: recorded(root, r).sum() for r in schedule(panel, True)}
    error = 100*(raw[ANCHOR]/raw["reference"]-1)-cold[ANCHOR] @ mix
    sizes = []
    for i in (1, 2, 3):
        folder = dest/"setup"/panel/f"stock-{i}"
        sizes.append(raw_counts((folder/"serial.txt").read_bytes(),
                                (folder/"counters.csv").read_bytes(), PANELS[panel]).sum())
    d = max(.0001, 2e4*np.var(sizes, ddof=1)/np.mean(sizes)**2)
    h = mix @ signed*earlier.indicators([CANDIDATES[ANCHOR]])[0]
    # Reproduce the rank-one update as a penalized least-squares problem.
    x = np.vstack((h/np.sqrt(d), 5*np.eye(len(h))))
    u = np.linalg.lstsq(x, np.r_[error/np.sqrt(d), np.zeros(len(h))], rcond=None)[0]
    for k, z in TARGETS.items():
        adjusted = cold[k]+signed @ (earlier.indicators([z])[0]*u)
        check_close(adjusted, [estimates[k]["job_pct"]["updated"][j] for j in PANELS[panel]],
                    "posterior update", 2e-8)
        check_close(adjusted @ mix, estimates[k]["suite_pct"]["updated"], "updated suite")
        check_close(cold[k] @ mix+error, estimates[k]["suite_pct"]["copied"], "copy")


def endpoints(dest, forecasts):
    results = document(dest/"results.json")
    metrics = list(results["macro_mae_pp"])
    boot = np.zeros((10000, len(metrics)))
    values = []
    for p in PANELS:
        raw = {(r["block"], r["build"]): recorded(dest/"trials"/RELEASE/p, r).sum()
               for r in schedule(p)}
        for cycle in (1, 2, 3):
            errors = []
            for b in range(4*cycle-3, 4*cycle+1):
                control = raw[b, "reference"]
                labels = {k: 100*(n/control-1) for (a, k), n in raw.items()
                          if a == b and k != "reference"}
                errors.append([fsum(abs(forecasts[p][k]["suite_pct"][m]-y)
                                    for k, y in labels.items())/3 for m in metrics])
            values.extend(errors)
            prefix = f"{SEED}|resample|{p}|{cycle}|"
            index = [[j & 3 for j in sha256((prefix+str(i)).encode()).digest()[:4]]
                     for i in range(10000)]
            boot += np.asarray(errors)[index].mean(axis=1)/12
        check_close(np.mean(values[-12:], axis=0),
                    [results["by_panel"][p]["methods"][m]["mae_pp"] for m in metrics], "panel MAE")
    check_close(np.mean(values, axis=0), [results["macro_mae_pp"][k] for k in metrics], "macro MAE")
    for k, comparisons in results["block_gain_95_pp"].items():
        for m, bounds in comparisons.items():
            change = sorted(boot[:, metrics.index(m)]-boot[:, metrics.index(k)])
            check_close([change[249], change[9749]], bounds, "control block interval")


def run(dest, update=False, scores=False):
    cold, fitted = document(dest/"cold.json"), document(dest/"learner.json")
    model = document(first.DATA/"model.json")
    require(fitted["options"] == list(map(list, OPTIONS)), "changed cold options")
    if update or scores:
        revised = document(dest/"updated.json")
    for p in PANELS:
        original = check_cold(dest, p, model, fitted["panels"][p], cold[p])
        if update or scores:
            check_update(dest, p, *original, revised[p])
    if scores:
        endpoints(dest, revised)
    print("Cross-series audit passed", "including evaluation" if scores else
          "including update" if update else "for cold forecasts")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dest", type=Path, default=DATA)
    cli.add_argument("--update", action="store_true")
    cli.add_argument("--scores", action="store_true")
    run(**vars(cli.parse_args()))
