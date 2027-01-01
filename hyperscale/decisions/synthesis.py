"""Reconcile five distinct estimands and compare eight prespecified paired gains."""

import argparse
from collections import defaultdict
from hashlib import sha256
from math import fsum, isfinite
from pathlib import Path

import numpy as np

from ..unseen.design import require
from ..unseen.records import digest, put, read, write_or_verify
from ..unseen.scoring import rounded


HERE = Path(__file__).resolve().parent
OUT = HERE/"results"
DRAWS = 80_000
# Study, focal method, contrasts, total pairs, primary pairs, blocks, suites.
DESIGN = (
    ("unseen", "field", ("sum",), 348, 240, 60, 1),
    ("transport", "updated", ("field", "reprofiled"), 144, 72, 24, 1),
    ("forward", "ensemble", ("reprofiled", "updated"), 206, 206, 62, 4),
    ("crossseries", "cold", ("refit",), 144, 144, 48, 4),
    ("workloads", "transfer", ("field", "zero"), 60, 60, 20, 1),
)


def population(study, rows, report):
    if study == "unseen":
        rows = [r for r in rows if r["panel"] == "standard"]
        section = report["by_panel"]["standard"]["methods"]
    elif study == "transport":
        rows = [r for r in rows if r["panel"] == "standard" and not r["anchor"]]
        section = report["cohorts"]["new"]["methods"]
    elif study == "workloads":
        section = report["primary"]
    else:
        return rows, report["macro_mae_pp"]
    return rows, {m: v["mae_pp"] for m, v in section.items()}


def losses(row, estimates):
    """Recompute loss from counts, avoiding absolute error of a job average."""
    if estimates is None:
        observed = 100*(row["candidate_count"]/row["base_count"]-1)
        result = {m: abs(value-observed) for m, value in row["predictions_pct"].items()}
        expected = row["error_pp"]
    else:
        base, new = row["base"], row["candidate_counts"]
        require(len(base) == 8 and base.keys() == new.keys(), "wrong jobs in transfer")
        truth = {j: 100*(new[j]/base[j]-1) for j in base}
        pred = estimates[row["build"]]["job_pct"]
        require(all(v.keys() == base.keys() for v in pred.values()), "incomplete transfer forecast")
        result = {m: fsum(abs(v[j]-truth[j]) for j in base)/8 for m, v in pred.items()}
        expected = row["job_mae_pp"]
    require(expected.keys() == result.keys() and all(
        isfinite(v) and abs(v-expected[m]) < 1e-8 for m, v in result.items()), "inconsistent losses")
    return result


def layout(rows):
    """One unit per control, partitioned by suite, release, cycle and memory stratum."""
    groups, panels, controls, candidates = defaultdict(list), defaultdict(list), {}, set()
    for i, r in enumerate(rows):
        p = r.get("panel", "workloads")
        key = p, r.get("release", ""), r["cycle"], r.get("stratum", ""), r["block"]
        require(r["candidate"] not in candidates, "repeated candidate guest")
        candidates.add(r["candidate"])
        require(controls.setdefault(r["reference"], key) == key, "reference reused across blocks")
        groups[key].append(i)
        panels[p].append(i)
    require(len(controls) == len(groups) and candidates.isdisjoint(controls),
            "inconsistent shared reference")
    strata = defaultdict(list)
    for key, indices in sorted(groups.items()):
        strata[key[:-1]].append(indices)
    require(all(len(v) >= 2 and len({len(i) for i in v}) == 1 for v in strata.values()),
            "unbalanced or singleton stratum")
    return panels, strata


def measure(study, rows, methods, selected, draws=DRAWS):
    """Paired stratified resampling. Every block carries its original number of rows."""
    panels, strata = layout(rows)
    model, *baselines = selected
    data = np.asarray([[r[b]-r[model] for b in baselines] for r in methods], dtype=float)
    point = {k: fsum(fsum(methods[i][k] for i in indices)/len(indices)
                     for indices in panels.values())/len(panels) for k in methods[0]}
    full = np.array([point[b]-point[model] for b in baselines])
    seed = sha256(("kernel-lens/contrasts/v1/"+study).encode()).digest()[:16]
    rng = np.random.Generator(np.random.PCG64(int.from_bytes(seed, "big")))
    samples = np.zeros((draws, len(baselines)))
    deleted = []
    for (panel, *_), groups in sorted(strata.items()):
        size, count = len(groups[0]), len(groups)
        original = data[panels[panel]]
        n = len(original)
        sums = data[np.asarray(groups)].sum(axis=1)
        removed = (original.sum(axis=0)-sums)/(n-size)
        deleted.extend(full+(removed-original.mean(axis=0))/len(panels))
        ids = rng.integers(0, count, size=(draws, count))
        samples += sums[ids].sum(axis=1)/(n*len(panels))
    samples.sort(axis=0)
    require(draws % 320 == 0 and len(deleted) > 0, "inexact interval ranks")
    omit = np.array(deleted)
    result = {}
    for i, name in enumerate(baselines):
        low, high = float(min(omit[:, i])), float(max(omit[:, i]))
        def interval(divisor):
            k = draws//divisor
            return samples[[k-1, draws-k-1], i].tolist()
        result[name] = {
            "gain_pp": float(full[i]),
            "relative_gain_pct": float(full[i]*100/point[name]) if point[name] else None,
            "interval_95_pp": interval(40), "interval_99_375_pp": interval(320),
            "omit_one_block_pp": [low, high],
            "single_block_sensitive": bool(low <= 0 <= high or low*full[i] <= 0)}
    return point, result, len(deleted), len(panels)


def evaluate(spec, root):
    study, method, contrasts, total, count, blocks, panels = spec
    folder = root/study/"evidence"
    report, pairs = read(folder/"results.json"), read(folder/"pairs.json")
    inputs = report["hashes"] if "hashes" in report else report["inputs"]
    require(all(digest(folder/f) == h for f, h in inputs.items()) and "pairs.json" in inputs
            and len(pairs) == total and report["production_authorized"] is False,
            "unverified study records")
    extra = {}
    if study == "workloads":
        file = "forecasts.json"
        extra[file] = digest(folder/file)
        require(read(folder/"lock.json")["files"][file] == extra[file], "forecast changed")
        estimates = read(folder/file)["forecasts"]
    else:
        estimates = None
    rows, expected = population(study, pairs, report)
    require(len(rows) == count, "incomplete primary population")
    values = [losses(r, estimates) for r in rows]
    require(all(v.keys() == expected.keys() for v in values), "different method set")
    point, differences, nb, npanels = measure(study, rows, values, (method, *contrasts))
    require(nb == blocks and npanels == panels and
            all(abs(v-expected[m]) < 1e-8 for m, v in point.items()),
            "study losses or population differ")
    return {"method": method, "pairs": count, "blocks": blocks, "suites": panels,
            "mae_pp": point, "contrasts": differences,
            "misses": sorted(k for k, v in report["checks"].items() if not v),
            "files": {f: digest(folder/f) for f in ("pairs.json", "results.json", *extra)}}


def run(verify=False):
    from .synthesis_plot import render
    require(sum(len(s[2]) for s in DESIGN) == 8, "adjustment requires eight contrasts")
    values = rounded({s[0]: evaluate(s, HERE.parent) for s in DESIGN})
    summary = {"studies": values, "bootstrap_replicates": DRAWS, "contrasts": 8,
               "inputs": {f: digest(HERE/f) for f in ("SYNTHESIS.md", "synthesis.py")},
               "production_authorized": False}
    write_or_verify(OUT/"synthesis.json", summary, verify)
    for filename, content in render(values, DESIGN).items():
        path = OUT/filename
        if verify or path.exists():
            require(path.read_bytes() == content, "changed synthesis file "+filename)
        else:
            put(path, content)
    return values


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    for k, report in run(**vars(cli.parse_args())).items():
        print(k, report["method"], report["mae_pp"][report["method"]], report["misses"])
