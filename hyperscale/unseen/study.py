"""Verify raw guest evidence, then score the locked cold-build forecasts."""

import argparse
from pathlib import Path

from .design import DATA, RELEASES, require, schedule
from .protocol import check_lock, freeze
from .quality import verify as verify_quality
from .records import (PANELS, counts, digest, inspect_pack, path_for, read, tag,
                      write_or_verify)
from .scoring import analyze, pairs, rounded


def measured(dest, release, panel, keys, seen):
    rows = schedule(release, panel)
    expected = {path_for(dest, row) for row in rows}
    found = set((dest / "trials" / release / panel).glob("*.json.gz"))
    require(found == expected, f"{release} {panel} measurements absent or unexpected")
    observations = []
    for row in rows:
        path = path_for(dest, row)
        trial = inspect_pack(path.read_bytes(), row, keys[row["build"]])
        token = tag(trial)
        require(token not in seen, "reused measurement")
        seen.add(token)
        observations.append({**row, "trial": token, "counts": counts(trial, panel),
                             "sha256": digest(path)})
    return observations


def run(dest, verify):
    # Reconstruct every forecast without reading a single test label.
    freeze(dest, True)
    locked = read(dest / "lock.json")
    forecasts = read(dest / "forecasts.json")
    seen = set(locked["training_observations"].values())
    unique, results, quality, manifests = set(), [], {}, {}
    for release in RELEASES:
        keys = check_lock(dest, release)
        manifests[release] = digest(dest / ("images-"+release+".json"))
        for key in keys:
            if key != "reference":
                doc = read(dest / "builds" / release / (key+".json"))
                require(doc["binary"]["text"] not in unique, "same code across releases")
                unique.add(doc["binary"]["text"])
        quality[release] = verify_quality(dest, release, keys)
        for panel in PANELS:
            results.extend(measured(dest, release, panel, keys, seen))
    require(len(results) == 444, "incomplete measurement cohort")
    comparison = pairs(results, forecasts)
    failures = sorted(str(p.relative_to(dest)) for p in (dest / "failures").glob("**/*")
                      if p.is_file())
    report = analyze(comparison, quality_passed=not failures)
    receipts = {r["trial"]: r["sha256"] for r in results}
    files = {"quality.json": quality, "trial-hashes.json": receipts,
             "pairs.json": rounded(comparison)}
    for name, values in files.items():
        write_or_verify(dest / name, values, verify)
    report.update({"inputs": manifests, "failed_attempts": failures,
                   "hashes": {name: digest(dest/name) for name in ["lock.json", *files]}})
    write_or_verify(dest / "results.json", rounded(report), verify)
    for p, result in report["by_panel"].items():
        print(p, result["pairs"], "pairs, MAE (pp)",
              {k: round(v["mae_pp"], 6) for k, v in result["methods"].items()})
    print("Block resampling", rounded(report["standard_block_bootstrap"]))
    print("Checks", report["checks"])
    print("Lab shadow eligible", report["lab_shadow_eligible"])
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("score", "verify", "gate"))
    cli.add_argument("--dest", type=Path, default=DATA)
    args = cli.parse_args()
    out = run(args.dest, args.stage != "score")
    if args.stage == "gate" and not out["lab_shadow_eligible"]:
        raise SystemExit(2)
