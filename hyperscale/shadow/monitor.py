"""Check an offline reference and candidate against a pinned forecast.

Inputs are the original run.py measurement directories. The independent
measurement is always required. Alerts are for human review only.
"""

import argparse
import os
from pathlib import Path

from ..forward import design as forward
from ..transport.design import DATA as SECOND, RELEASE
from ..unseen.design import DATA, require
from ..unseen.records import PANELS, check, counts, digest, read, tag, write_or_verify
from ..unseen.scoring import ratio
from . import reader


def verified_bundle(path):
    require("KERNEL_LENS_DISABLE" not in os.environ, "operator_disabled")
    manifest = read(path.with_suffix(".json"))
    require(digest(path) == manifest["sha256"] and path.stat().st_size == manifest["bytes"]
            and digest(Path(reader.__file__)) == manifest["reader_sha256"], "wrong reader")
    data = reader.load(path, manifest["bundle_id"])
    require(reader.self_test(data) == {k: manifest[k] for k in
            ("schema", "status", "images", "image_panels", "job_estimates",
             "measurement_required", "production_authorized")}, "self-test results differ")
    return data


def diagnostics(forecast, control, candidate):
    require(set(control) == set(candidate) == set(forecast["jobs_pct"]), "unaligned jobs")
    actual = ratio(sum(candidate.values()), sum(control.values()))
    error = abs(actual - forecast["change_pct"])
    job_errors = {j: abs(ratio(candidate[j], control[j])-v)
                  for j, v in forecast["jobs_pct"].items()}
    alerts = []
    if forecast["failed_checks"]:
        alerts.append("study_targets_missed")
    if error > .50:
        alerts.append("individual_error_over_half_point")
    if "historical_band_pct" in forecast:
        lo, hi = forecast["historical_band_pct"]
        if not lo <= actual <= hi:
            alerts.append("outside_historical_band")
    if forecast["change_pct"] and forecast["change_pct"]*actual <= 0:
        alerts.append("direction_disagrees")
    worst = max(sorted(job_errors), key=job_errors.get)
    return {**reader.BASE, "status": "review" if alerts else "recorded",
            "alerts": alerts, "forecast_pct": forecast["change_pct"],
            "measured_pct": round(actual, 12), "error_pp": round(error, 12),
            "largest_job_error": {"job": worst, "pp": round(job_errors[worst], 12)}}


def reserved():
    """Historical calibration or setup data may never serve as a fresh observation."""
    original = read(DATA/"lock.json")
    keys = set(original["training_observations"].values())
    for path in (SECOND, forward.DATA):
        keys.update(v["trial"] for v in read(path/"lock.json")["stock_inputs"].values())
    return keys


def observe(bundle, image, panel, reference, candidate):
    data = verified_bundle(bundle)
    return compare(data, digest(bundle), reader.identity(image), panel, reference, candidate)


def compare(data, bundle_hash, key, panel, reference, candidate):
    """Compare observations after verifying the reader and resolving the image identity."""
    require("KERNEL_LENS_DISABLE" not in os.environ, "operator_disabled")
    prediction = reader.request(data, key, panel, research=True, details=True)
    require(prediction["status"] == "research_only", "unknown image or workload combination")
    release = prediction["release"]
    dest = {RELEASE: SECOND, forward.RELEASE: forward.DATA}.get(release, DATA)
    keys = read(dest / ("images-"+release+".json"))["images"]
    require(digest(dest/"lock.json") == prediction["lock_sha256"]
            and keys[prediction["build"]] == key and keys["reference"] != key,
            "wrong experiment or model")
    control = check(reference, panel, release, keys["reference"])
    treatment = check(candidate, panel, release, key)
    events = [tag(control), tag(treatment)]
    require(reserved().isdisjoint(events), "setup or training observations reused")
    old = set(read(dest/"trial-hashes.json"))
    overlap = bool(old.intersection(events))
    if overlap:
        require(any([r["reference"], r["candidate"]] == events for r in read(dest/"pairs.json")),
                "saved measurements may only be replayed in their original block")
    return {**diagnostics(prediction, counts(control, panel), counts(treatment, panel)),
            "release": release, "build": prediction["build"], "panel": panel,
            "image_sha256": key, "bundle_sha256": bundle_hash,
            "reference_trial": events[0], "candidate_trial": events[1],
            "overlaps_evaluation": overlap}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("bundle", type=Path)
    cli.add_argument("--image", type=Path, required=True)
    cli.add_argument("--panel", choices=PANELS, default="standard")
    cli.add_argument("--reference", type=Path, required=True, help="stock run.py output")
    cli.add_argument("--candidate", type=Path, required=True, help="candidate run.py output")
    cli.add_argument("--record", type=Path)
    args = cli.parse_args()
    doc = observe(args.bundle, args.image, args.panel, args.reference, args.candidate)
    if args.record:
        write_or_verify(args.record, doc)
    print(reader.encode(doc).decode(), end="")
    if doc["alerts"]:
        raise SystemExit(3)
