"""Separate the forecast lock, image identities and subsequent scoring."""

import argparse
from hashlib import sha256
from pathlib import Path

from .build import config_bytes
from .design import (ALL, DATA, FILES, HERE, LAB, RECIPES, RELEASES, calibration,
                     fingerprint, require, schedule)
from .model import fit, predictions
from .records import PANELS, digest, read, write_or_verify
from .training import training


CODE = ("design.py", "training.py", "model.py", "records.py", "collect.py", "build.py",
        "scoring.py", "protocol.py", "quality.py", "study.py", "PLAN.md")


def sources():
    files = [HERE / k for k in CODE] + [
        HERE.parent / k for k in ("field_response.py", "linux_field/extract.py",
                                   "linux_field/collect.py")]
    files += [LAB / "tools" / k for k in ("fields.py", "provenance.py", "run.py",
                                         "counter.c", "appuser.py", "pguser.py")]
    files += [LAB / "guest/cases.tsv", LAB / "config/linux.config"]
    files += [LAB / "patches" / (key+".patch") for key in FILES]
    return {str(p.relative_to(HERE.parents[1])): digest(p) for p in files}


def freeze(dest, verify):
    if not verify:
        require(not (dest / "trials").exists() and not (dest / "quality").exists(),
                "cannot lock predictions after candidate collection")
    expected = {p["block"] for p in calibration()}
    data = training(dest)
    model = fit(data)
    predicted = predictions(model)
    protocol = {
        "schema": 1, "releases": RELEASES, "components": RECIPES,
        "primary": "equal-weight standard pair MAE, field vs standalone sum",
        "calibration_blocks": len(expected), "calibration_rows": len(calibration()),
        "training_rows": len(data["observations"]), "training_sha256": fingerprint(data),
        "reference_profiles": data["reference_profiles"],
        "training_images": data["training_images"],
        "training_observations": data["observations"],
        "code": sources(),
        "schedule_sha256": {r: {p: fingerprint(schedule(r, p)) for p in PANELS}
                            for r in RELEASES},
    }
    for name, value in (("model", model), ("forecasts", predicted)):
        path = dest / (name+".json")
        write_or_verify(path, value, verify)
        protocol[name+"_sha256"] = digest(path)
    write_or_verify(dest / "lock.json", protocol, verify)
    print("Verified" if verify else "Locked", len(data["observations"]), "training trials,",
          "forecast digest", protocol["forecasts_sha256"], flush=True)


def image_keys(dest, release, *, config_for=config_bytes, sources=RELEASES, recipes=ALL):
    """Match the factorial design to unique, separately attested linked images."""
    known = {read(path)["text"] for path in (LAB / "builds").glob("*/build.json")}
    folder = dest / "builds" / release
    records = {k: read(folder / (k+".json")) for k in recipes}
    require({f.stem for f in folder.glob("*.json")} == recipes.keys(), "unexpected build records")
    inputs = records["reference"]["originals"]
    require(set(inputs) == set(FILES.values()), "missing source identities")
    hashes, versions = {}, {}
    for name, recipe in recipes.items():
        doc = records[name]
        binary = doc["binary"]
        require(doc["release"] == release and doc["source"] == sources[release]
                and doc["config"] == sha256(config_for(release)).hexdigest()
                and doc["modules"] and doc["compiler"] == records["reference"]["compiler"],
                "wrong source, options, compiler or modules")
        require(doc["components"] == list(recipe) and doc["originals"] == inputs
                and set(doc["changed"]) == {FILES[c] for c in recipe}
                and doc["patches"] == {c: digest(LAB / "patches" / (c+".patch")) for c in recipe},
                "wrong edit combination")
        for c in recipe:
            h = doc["changed"][FILES[c]]
            require(h != inputs[FILES[c]] and versions.setdefault(c, h) == h,
                    "conflicting edit identity")
        require(name == "reference" or binary["text"] not in known, "repeated candidate code")
        known.add(binary["text"])
        hashes[name] = binary["image"]
    require(len(set(hashes.values())) == len(recipes), "repeated boot image")
    return hashes


def seal(dest, release, verify, *, config_for=config_bytes, sources=RELEASES, recipes=ALL):
    folder = dest / "builds" / release
    keys = image_keys(dest, release, config_for=config_for, sources=sources, recipes=recipes)
    seal = {"release": release, "images": keys,
            "records": {k: digest(folder / (k+".json")) for k in recipes}}
    path = dest / ("images-"+release+".json")
    if not verify:
        require(not (dest/"trials"/release).exists() and not (dest/"quality"/release).exists(),
                "cannot seal a measured cohort")
    write_or_verify(path, seal, verify)
    return seal["images"]


def check_lock(dest, release):
    lock = read(dest / "lock.json")
    require(lock["code"] == sources() and lock["releases"] == RELEASES
            and lock["model_sha256"] == digest(dest / "model.json")
            and lock["forecasts_sha256"] == digest(dest / "forecasts.json"),
            "forecast lock mismatch")
    for panel in PANELS:
        require(lock["schedule_sha256"][release][panel] == fingerprint(schedule(release, panel)),
                "allocation mismatch")
    return seal(dest, release, True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("freeze", "verify", "seal"))
    cli.add_argument("--dest", type=Path, default=DATA)
    cli.add_argument("--release", choices=RELEASES)
    args = cli.parse_args()
    if args.stage == "seal":
        if not args.release:
            cli.error("specify --release")
        print("Sealed", len(seal(args.dest, args.release, False)), "images for", args.release)
    else:
        freeze(args.dest, args.stage == "verify")
