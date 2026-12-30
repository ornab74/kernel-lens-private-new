"""Freeze an archive fit, predict fresh guests, score and independently replay."""

import argparse
from fractions import Fraction
import json
from pathlib import Path

from ..field_replay import ROLES, check_interactions, load_groups
from .collect import PAIRS, SYSTEM
from .extract import (JOBS, checked_trial, digest, extract_all, fingerprint,
                      read, require)
from .model import archive_replay, fit, overlap, profile_changes, score, summarize


HERE = Path(__file__).resolve().parent
REFERENCE = SYSTEM / "logs/tuned/p01-base/trial.json"


def rounded(obj):
    """Keep all comparisons exact. Round once when serializing the report."""
    if isinstance(obj, Fraction):
        return round(float(obj), 12)
    if isinstance(obj, dict):
        return {k: rounded(v) for k, v in obj.items()}
    if isinstance(obj, (tuple, list)):
        return [rounded(v) for v in obj]
    return obj


def record(path, value, verify):
    data = (json.dumps(rounded(value), indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    if verify or path.exists():
        require(path.read_bytes() == data, f"frozen result mismatch in {path.name}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
    print("Verified" if verify else "Recorded", path.name, digest(path)[:16], flush=True)


def training():
    groups = load_groups()
    check_interactions(groups)
    reference = read(REFERENCE)
    contrasts = read(SYSTEM / "results/tuned/components.json")["contrasts"]
    trials = {"base": contrasts["base_change"]["baseline_ids"]}
    trials.update({k: contrasts["base_" + k]["trial_ids"] for k in ROLES if k != "base"})
    for role, build in ROLES.items():
        meta = read(SYSTEM / "builds" / build / "build.json")
        for i, group in enumerate(groups, 1):
            directory = SYSTEM / "logs/tuned" / f"p{i:02d}-{role}"
            trial = checked_trial(directory, meta, "measure", reference)
            require(fingerprint(trial) == trials[role][i-1], "historical trial mismatch")
            require(group[role] == {j: trial["cases"][j]["kernel"] for j in JOBS},
                    "historical count mismatch")
    return groups


def guests(dest, build, fields):
    reference = read(REFERENCE)
    entries = []
    for i in range(1, PAIRS + 1):
        folder = dest / build / f"{i:02d}"
        trial = checked_trial(folder, fields[build]["binary"], "measure", reference)
        entries.append((fingerprint(trial), {j: trial["cases"][j]["kernel"] for j in JOBS}))
    require(len({tag for tag, _ in entries}) == PAIRS, "duplicate guest record")
    return entries


def protocol(groups, fields, model):
    return {
        "design": "7 archived groups for fitting, then 8 fresh base and 8 fresh tuned guests",
        "target": "100 * (summed tuned kernel instructions / summed base instructions - 1)",
        "primary": "field vs historical_median, mean absolute error in percentage points",
        "secondary": "count mean, one revealed job, uniform one-job expectation and zero",
        "pairing": "match by preassigned guest number, all workloads except noop",
        "training_counts_sha256": fingerprint(groups),
        "extracted_fields_sha256": fingerprint(fields),
        "sources": {str(p.relative_to(HERE.parents[1])): digest(p) for p in (
            HERE / "extract.py", HERE / "collect.py", HERE / "model.py", HERE / "study.py",
            HERE.parent / "field_response.py", HERE.parent / "field_calculus.py",
            HERE.parent / "field_replay.py", SYSTEM / "tools/fields.py", SYSTEM / "tools/run.py",
            SYSTEM / "tools/provenance.py", SYSTEM / "guest/cases.tsv")},
        "fit": vars(model),
    }


def run(stage, dest):
    verify = stage == "verify"
    groups = training()
    if stage in ("prepare", "verify"):
        fields = extract_all()
        record(dest / "fields.json", fields, verify)
        record(dest / "profiles.json", profile_changes(fields), verify)
        archive = archive_replay(groups, overlap(fields))
        record(dest / "archive.json", archive, verify)
        print("Archive MAE", rounded(archive["mean_mae_pp"]), flush=True)
    else:
        fields = read(dest / "fields.json")
        for key, data in fields.items():
            require(digest(SYSTEM / "builds" / key / "bzImage") == data["binary"]["image"],
                    "image changed since extraction")
    model = fit(groups, overlap(fields))
    record(dest / "protocol.json", protocol(groups, fields, model), stage != "prepare")
    if stage == "prepare":
        return
    baseline = guests(dest, "base", fields)
    forecasts = [model.predict(counts) for _, counts in baseline]
    frozen = {"protocol_sha256": digest(dest / "protocol.json"),
              "base_trials": [t for t, _ in baseline], "forecasts": forecasts}
    record(dest / "predictions.json", frozen, stage != "predict")
    if stage == "predict":
        return
    # Do not open any fresh candidate outcomes until the predictions have matched.
    observed = guests(dest, "tuned", fields)
    rows = [score(p, counts, model) for p, (_, counts) in zip(forecasts, observed)]
    result = {"predictions_sha256": digest(dest / "predictions.json"),
              "candidate_trials": [t for t, _ in observed], "rows": rows,
              "summary": summarize(rows)}
    record(dest / "scores.json", result, verify)
    print("Fresh groups", rounded(result["summary"]), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=["prepare", "predict", "score", "verify"])
    cli.add_argument("dest", type=Path, nargs="?", default=HERE / "results")
    run(**vars(cli.parse_args()))
