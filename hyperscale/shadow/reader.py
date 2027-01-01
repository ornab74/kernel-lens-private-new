"""Read a known boot image as bytes and forecast a registered workload mix."""

import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import zipfile


EXPECTED = None
MAX_IMAGE = 64 * 1024**2
MAX_DATA = 2 * 1024**2
BASE = {"schema": 1, "production_authorized": False, "measurement_required": True}


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode()


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def identity(image):
    """Only inspect a bounded, regular file. Do not decompress it or run it."""
    if image.is_symlink() or not image.is_file():
        raise ValueError("expected_regular_image")
    fd = os.open(image, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as f:
        before = os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_IMAGE:
            raise ValueError("invalid_image_size")
        h = hashlib.sha256()
        n = 0
        while chunk := f.read(1024**2):
            n += len(chunk)
            if n > before.st_size:
                raise ValueError("image_changed")
            h.update(chunk)
        after = os.fstat(f.fileno())
        if (n != before.st_size or n != after.st_size or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("image_changed")
        return h.hexdigest()


def load(path, expected):
    with zipfile.ZipFile(path) as archive:
        if sorted(archive.namelist()) != ["__main__.py", "model.json"]:
            raise ValueError("unexpected_bundle_contents")
        part = archive.getinfo("model.json")
        if part.file_size > MAX_DATA or part.compress_type != zipfile.ZIP_STORED:
            raise ValueError("unexpected_model_size")
        raw = archive.read(part)
    if checksum(raw) != expected:
        raise ValueError("model_checksum_mismatch")
    data = json.loads(raw)
    if data["schema"] != 1 or data["production_authorized"] is not False or encode(data) != raw:
        raise ValueError("invalid_bundle")
    return data


def projection(model, panel, components):
    """Evaluate the active field terms directly, in exact physical units."""
    total = Fraction()
    base = Fraction()
    by_job, by_term = {}, {}
    rates = model["rates"]
    shared = model["multipliers"]
    active = [label for label in rates if set(label.split("/")[0].split("*")) <= set(components)]
    if not active:
        raise ValueError("no_active_components")
    adjustment = model.get("residuals", {}).get(panel)
    weight = Fraction(*adjustment["field_weight"]) if adjustment else 1
    if not 0 <= weight <= 1:
        raise ValueError("invalid_prior_weight")
    terms = sorted({label.split("/")[0] for label in active})
    for job, values in model["jobs"][panel].items():
        stock = Fraction(*values["count"])
        multipliers = values.get("multipliers", shared)
        delta = Fraction()
        for label in active:
            term, event = label.split("/")
            hits = values["features"][event]
            scale = multipliers[label]
            if (type(hits) is not int or hits < 0 or type(scale) is not int
                    or not 0 <= scale <= 2*model["unit"]):
                raise ValueError("invalid_model_parameter")
            v = weight*Fraction(hits*rates[label]*scale, model["scale"]*model["unit"])
            by_term[term] = by_term.get(term, 0) + v
            delta += v
        if adjustment:
            # A correction applies once to each active edit or product, even for
            # terms represented by more than one function in the original field.
            for term in terms:
                slope = Fraction(adjustment["jobs"][job][term])
                correction = stock*slope/100
                by_term[term] += correction
                delta += correction
        if stock <= 0 or stock+delta <= 0:
            raise ValueError("invalid_estimate")
        by_job[job] = round(float(100*delta/stock), 12)
        total += delta
        base += stock
    if total != sum(by_term.values()):
        raise ValueError("inconsistent_contributions")
    return {"change_pct": round(float(100*total/base), 12), "jobs_pct": by_job,
            "term_instructions": {k: round(float(v), 6) for k, v in by_term.items()}}


def signature(values):
    return checksum(encode([values["change_pct"], values["jobs_pct"]]))


def request(data, sha, panel, research=False, details=False):
    result = {**BASE, "image_sha256": sha, "panel": panel}
    entry = data["images"].get(sha)
    if entry is None:
        return {**result, "status": "abstain", "reason": "unknown_image"}
    if panel not in entry["verified_panels"]:
        return {**result, "status": "abstain", "reason": "unmeasured_combination"}
    model = data["models"][entry["model"]]
    result.update(release=entry["release"], build=entry["name"], components=entry["components"],
                  lock_sha256=model["lock_sha256"], failed_checks=model["failed_checks"])
    if model.get("prospective_stage"):
        result["forecast_stage"] = model["prospective_stage"]
        if not research:
            return {**result, "status": "abstain", "reason": "prospective_research_only"}
    if model["failed_checks"] and not research:
        return {**result, "status": "abstain", "reason": "missed_study_targets"}
    estimate = projection(model, panel, entry["components"])
    if signature(estimate) != entry["verified_panels"][panel]:
        raise ValueError("forecast_does_not_match_lock")
    if not details:
        estimate.pop("jobs_pct")
    w = model.get("historical_width_pp") if panel == "standard" else None
    if "residuals" in model:
        w = model["residuals"][panel]["half_width_pp"]
    if w is not None:
        x = estimate["change_pct"]
        estimate["historical_band_pct"] = [round(x-w, 12), round(x+w, 12)]
        estimate["band_direction"] = ("withheld" if abs(x) <= w else
                                      "decrease" if x < 0 else "increase")
    return {**result, "status": "research_only" if research else "lab_shadow",
            "quantity": "guest_kernel_instructions", **estimate}


def self_test(data):
    cases = jobs = 0
    for sha, entry in data["images"].items():
        for panel in entry["verified_panels"]:
            est = request(data, sha, panel, research=True, details=True)
            if est["status"] != "research_only":
                raise ValueError("self_test_failed")
            cases += 1
            jobs += len(est["jobs_pct"])
    if cases == 0 or jobs == 0:
        raise ValueError("empty_model")
    return {**BASE, "status": "verified", "images": len(data["images"]),
            "image_panels": cases, "job_estimates": jobs}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    inputs = cli.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--image", type=Path)
    inputs.add_argument("--self-test", action="store_true")
    inputs.add_argument("--list", action="store_true")
    cli.add_argument("--panel", default="standard")
    cli.add_argument("--jobs", action="store_true", help="include per-job estimates")
    cli.add_argument("--research", action="store_true",
                     help="inspect a registered estimate even if its study missed targets")
    args = cli.parse_args()
    if "KERNEL_LENS_DISABLE" in os.environ:
        print(encode({**BASE, "status": "abstain", "reason": "operator_disabled",
                      "bundle_id": EXPECTED}).decode(), end="")
        return 3
    try:
        data = load(Path(sys.argv[0]), EXPECTED)
        if args.self_test:
            response = self_test(data)
        elif args.list:
            response = {**BASE, "status": "scope", "images": {
                sha: {"build": v["name"], "release": v["release"],
                      "panels": sorted(v["verified_panels"])} for sha, v in data["images"].items()}}
        else:
            response = request(data, identity(args.image), args.panel, args.research, args.jobs)
        code = 3 if response["status"] == "abstain" else 0
    except (KeyError, TypeError, ValueError, ArithmeticError, OSError, zipfile.BadZipFile) as error:
        response = {**BASE, "status": "error",
                    "reason": str(error) if type(error) is ValueError else "invalid_input_or_bundle"}
        code = 4
    print(encode({**response, "bundle_id": EXPECTED}).decode(), end="")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
