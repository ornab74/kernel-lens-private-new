"""Replay the fixed estimator on other complete, matched seven-group archives."""

import argparse
import csv
from pathlib import Path

from .extract import JOBS, SYSTEM, checked_trial, digest, fingerprint, read, require
from .model import archive_replay, overlap
from .study import HERE, REFERENCE, record, rounded


# Use the same reference in each comparison within an experiment. Some
# candidates occur in two experiments with different sets of guest boots.
PANELS = {
    "tuned": ("p{:02d}-", {"base": "base", "source": "stack", "compiler": "locality",
                            "change": "tuned"}),
    "adapted": ("p{:02d}-", {"base": "base", "previous": "tuned", "change": "adapted"}),
    "formatter-transfer": ("group-{:02d}-", {k: k for k in
                           ("base", "digits", "stack", "pairwrite", "reportpair")}),
}


def panels(fields):
    reference = read(REFERENCE)
    trials, tags, indexed = {}, set(), {}
    for name, (template, roles) in PANELS.items():
        lengths = {}
        for i in range(1, 8):
            for role, build in roles.items():
                path = name + "/" + template.format(i) + role
                trial = checked_trial(SYSTEM / "logs" / path, fields[build]["binary"],
                                      "measure", reference)
                tag = fingerprint(trial)
                require(tag not in tags, "repeated historical trial")
                tags.add(tag)
                values = {j: trial["cases"][j]["kernel"] for j in JOBS}
                lengths.setdefault(build, []).append(values)
                indexed[path] = (tag, build, values.copy())
        trials[name] = lengths
    with (SYSTEM / "results/instruction-counts.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            if row["path"] not in indexed or row["job"] == "noop":
                continue
            tag, build, counts = indexed[row["path"]]
            require(row["trial"] == tag and row["build"] == build
                    and row["image"] == fields[build]["binary"]["image"]
                    and row["control"] == "0" and row["suite"] == "standard"
                    and counts.pop(row["job"], None) == int(row["kernel"]),
                    "workload index disagrees with source trial")
    require(not any(counts for _, _, counts in indexed.values()), "missing indexed workload")
    return trials, {path: tag for path, (tag, _, _) in indexed.items()}


def replay(path):
    catalog = read(path)
    fields = catalog["fields"]
    require(fingerprint(fields) == catalog["fields_sha256"], "catalog mismatch")
    trials, tags = panels(fields)
    reports = {}
    for panel, values in trials.items():
        for build, observed in values.items():
            if build == "base":
                continue
            groups = [{"base": b, "change": t}
                      for b, t in zip(values["base"], observed, strict=True)]
            # Supply the candidate in the estimator's second profile slot.
            shares = overlap({"base": fields["base"], "tuned": fields[build]})
            report = archive_replay(groups, shares)
            if (panel, build) == ("tuned", "tuned"):
                require(rounded(report) == read(HERE / "results/archive.json"),
                        "failed to reproduce primary archive")
            key = panel + "/" + build
            reports[key] = report
            print(key, rounded(report["mean_mae_pp"]), flush=True)
    return {"catalog_sha256": digest(path), "trials": tags, "comparisons": reports}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--catalog", type=Path, default=HERE / "results/catalog.json")
    cli.add_argument("--output", type=Path, default=HERE / "results/transfer.json")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    record(args.output, replay(args.catalog), args.verify)
