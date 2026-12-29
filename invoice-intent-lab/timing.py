"""Warm CPU microbenchmark. No compilation, candidate run, review or remote I/O."""

import gc
import platform
import sys
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from drafts import assignments
from learn import training
from shared import ROOT, load, save
from update import delta, index


def timed(fn, repeats=41):
    for _ in range(4):
        fn()
    series = []
    for _ in range(repeats):
        gc.collect()
        t0 = perf_counter_ns()
        answer = fn()
        series.append((perf_counter_ns() - t0) / 1e6)
        del answer
    return dict(
        median_ms=float(np.median(series)),
        p90_ms=float(np.quantile(series, 0.9)),
        trials_ms=series,
    )


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    frozen = ROOT / "frozen"
    model = load(frozen / "model.json")
    example = load(frozen / "summary.json")["example"]

    def assign():
        rows = list(assignments(example["seed"], model))
        return rows, index(rows)

    entries, lookup = assign()
    assert len(entries) == 8285

    def revise():
        return delta(model, lookup, example["ask"], example["offset"], False)

    assert len(revise()[1]) == 864
    meta = dict(
        machine=platform.machine(),
        python=platform.python_version(),
        numpy=np.__version__,
        unit="wall milliseconds, independent medians, four warmups, 41 observations",
        exclusions="No rendering, collection of evidence, review, distribution or storage of updated cases.",
    )
    for key, job in [
        ("fit_with_controls", training),
        ("assign_and_index", assign),
        ("one_scoped_update", revise),
    ]:
        meta[key] = timed(job)
        print(key, meta[key]["median_ms"], meta[key]["p90_ms"], flush=True)
    save(out / "timing.json", meta)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
