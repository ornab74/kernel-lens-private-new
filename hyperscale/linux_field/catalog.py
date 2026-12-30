"""Extract matched profile fields from one or more registered Linux boot images."""

import argparse
import csv
from pathlib import Path

from .extract import (SYSTEM, digest, extract, fingerprint, image_record, read, require)
from .model import profile_changes
from .study import HERE, REFERENCE, record


def registered():
    """Keep the study configuration and require a corresponding profile boot."""
    config = digest(SYSTEM / "config/linux.config")
    images = {}
    with (SYSTEM / "results/builds.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["build"]
            if row["architecture"] != "x86_64":
                continue
            meta = read(SYSTEM / "builds" / key / "build.json")
            if meta["config"] != config or meta["release"] != "linux-6.12.123":
                continue
            if not (SYSTEM / "logs" / key / "profile/trial.json").is_file():
                continue
            require(row["sha256"] == meta["image"] and row["sha256"] not in images,
                    "inconsistent or ambiguous image registry")
            images[row["sha256"]] = key
    require("base" in images.values(), "missing reference profile")
    return images


def select(images, paths):
    selected = {"base"}
    if not paths:
        return sorted(images.values())
    for path in paths:
        key = images.get(digest(path))
        require(key is not None, f"no matching kernel and profile for {path.name}")
        image_record(path, read(SYSTEM / "builds" / key / "build.json"))
        selected.add(key)
    return sorted(selected)


def catalog(paths):
    reference = read(REFERENCE)
    require(reference["runtime"] == read(SYSTEM / "config/runtime.json"), "runtime mismatch")
    fields = {}
    frozen = read(HERE / "results/fields.json")
    for key in select(registered(), paths):
        result = extract(key, reference)
        if key in frozen:
            require(result == frozen[key], f"{key} disagrees with frozen study")
        fields[key] = result
        print(key, result["binary"]["image"][:12], result["calls"], "entries,",
              result["unknown"], "unknown", flush=True)
    profiles = profile_changes(fields)
    for key, response in profiles.items():
        print(key, response["change_in_entries"], "entry change from base")
    return {"fields": fields, "profiles": profiles, "fields_sha256": fingerprint(fields)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("images", type=Path, nargs="*", help="bzImages to add to the base field")
    cli.add_argument("--all", action="store_true", help="all compatible profiled x86-64 builds")
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--output", type=Path, help="save full fields and responses as JSON")
    modes.add_argument("--verify", type=Path, help="compare with a saved extraction")
    args = cli.parse_args()
    if bool(args.images) == args.all:
        cli.error("give one or more images or use --all")
    try:
        result = catalog(args.images)
        if args.output or args.verify:
            record(args.output or args.verify, result, bool(args.verify))
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
