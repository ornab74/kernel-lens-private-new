"""Predict one already profiled candidate from one new baseline guest."""

import argparse
import json
from pathlib import Path

from .compare import identify
from .extract import JOBS, checked_trial, digest, fingerprint, read, require
from .model import fit, overlap
from .study import HERE, REFERENCE, record, rounded
from .transfer import PANELS, panels


def forecast(image, baseline, panel, dest=HERE / "results"):
    catalog = read(dest / "catalog.json")
    archive = read(dest / "transfer.json")
    fields = catalog["fields"]
    require(digest(dest / "catalog.json") == archive["catalog_sha256"]
            and fingerprint(fields) == catalog["fields_sha256"], "mismatched profile catalog")
    build = identify(image, fields)
    require(panel in PANELS and build != "base" and build in PANELS[panel][1].values(),
            "candidate has no matched training groups for this panel")
    observed = checked_trial(baseline, fields["base"]["binary"], "measure", read(REFERENCE))
    tag = fingerprint(observed)
    data, ids = panels(fields)
    require(ids == archive["trials"], "training archive has changed")
    require(tag not in ids.values(), "expected a new reference trial outside the archive")
    history = data[panel]
    groups = [{"base": b, "change": t}
              for b, t in zip(history["base"], history[build], strict=True)]
    shares = overlap({"base": fields["base"], "tuned": fields[build]})
    model = fit(groups, shares)
    current = {j: observed["cases"][j]["kernel"] for j in JOBS}
    p = model.predict(current)
    adjustments = {j: p["estimated"][j] - model.candidate[j] for j in JOBS}
    require(sum(adjustments.values()) == p["total"] - p["count_mean"],
            "forecast adjustments do not reconcile")
    return {
        "panel": panel, "candidate": build, "image_sha256": fields[build]["binary"]["image"],
        "base_trial": tag, "paired_counts_sha256": fingerprint(groups),
        "predicted_change_pct": 100 * (p["total"] / p["reference"] - 1),
        "historical_median_pct": p["historical"],
        "count_mean_change_pct": 100 * (p["count_mean"] / p["reference"] - 1),
        "next_job": p["selected"], "predicted_instructions": p["estimated"],
        "adjustment_from_mean": adjustments,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("image", type=Path, help="registered candidate bzImage")
    cli.add_argument("baseline", type=Path, help="directory containing a new base trial")
    cli.add_argument("--panel", choices=PANELS, default="tuned")
    cli.add_argument("--output", type=Path, help="save a new JSON record instead of printing it")
    args = cli.parse_args()
    try:
        report = forecast(args.image, args.baseline, args.panel)
        if args.output:
            record(args.output, report, verify=False)
        else:
            print(json.dumps(rounded(report), indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
