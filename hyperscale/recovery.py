"""Publish the completed and open slots before a failed guest is retried."""

import argparse

from .crossseries import design as cross
from .forward import design as forward
from .transport import design as transport
from .unseen import design as original, quality
from .unseen.design import require
from .unseen.records import PANELS, digest, path_for, read, write_or_verify
from .workloads import design as workloads


COHORTS = {**dict.fromkeys(original.RELEASES, original),
           **{v.RELEASE: v for v in (transport, forward, cross, workloads)}}


def locations(root, release, panel):
    design = COHORTS[release]
    if panel == "quality":
        rows = quality.assignments(release, design.ALL)
        return {quality.location(root, case): case for case in rows}
    if design is workloads:
        require(panel == workloads.PANEL, "unrecognized workload suite")
        rows = workloads.schedule()
    else:
        require(panel in PANELS, "unrecognized suite")
        rows = (design.schedule(release, panel) if design is original else design.schedule(panel))
    return {path_for(root, row): row for row in rows}


def slot_for(root, slots, record):
    if record.name == "row.json":
        assignment = read(record)
        return next((k for k, row in slots.items() if row == assignment), None)
    suffix = record.relative_to(root/"failures")
    if len(suffix.parts) != 3:
        return None
    release, group, name = suffix.parts
    return next((k for k, row in slots.items() if release == row["release"]
                 and row.get("mode", row.get("panel")) == group
                 and name.rpartition(".")[0] == k.name), None)


def record(root, release, panel):
    slots = locations(root, release, panel)
    here = root/"checkpoints"/release/panel
    existing = {k for k in slots if k.is_file()}
    rejected = {}
    for f in (root/"failures").rglob("*"):
        if f.is_file() and slot_for(root, slots, f) in slots.keys()-existing:
            rejected[str(f.relative_to(root))] = digest(f)
    require(rejected, "no rejection at an open slot")
    doc = {"release": release, "panel": panel, "rejected": rejected,
           "completed": {str(k.relative_to(root)): digest(k) for k in existing},
           "open": sorted(str(k.relative_to(root)) for k in slots.keys()-existing)}
    name = here/f"{1+len(list(here.glob('*.json'))):02d}.json"
    write_or_verify(name, doc)
    print(name.relative_to(root), len(existing), "completed,", len(doc["open"]), "open,",
          len(rejected), "rejection records")
    return name


def verify(root, complete=True):
    results = {}
    for f in sorted((root/"checkpoints").rglob("*")):
        if not f.is_file():
            continue
        doc = read(f)
        release, panel = doc["release"], doc["panel"]
        slots = locations(root, release, panel)
        occupied = set(doc["completed"])
        pending = set(doc["open"])
        require(f.parent == root/"checkpoints"/release/panel and f.suffix == ".json"
                and doc["rejected"] and not pending & occupied and sorted(pending) == doc["open"]
                and occupied | pending == {str(k.relative_to(root)) for k in slots},
                "inconsistent recovery population")
        for key, value in doc["rejected"].items():
            path = root/key
            require(path.resolve().is_relative_to((root/"failures").resolve())
                    and digest(path) == value and slot_for(root, slots, path) in {root/k for k in pending},
                    "checkpoint no longer matches a failed attempt")
        require(all(digest(root/k) == v for k, v in doc["completed"].items()),
                "pre-retry observation changed")
        if complete:
            require(all((root/k).is_file() for k in pending), "recovery incomplete")
        results[str(f.relative_to(root))] = {"completed": len(occupied), "open": len(pending),
                                             "rejections": len(doc["rejected"])}
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("record", "check", "verify"))
    cli.add_argument("release", choices=COHORTS)
    cli.add_argument("--panel", choices=(*PANELS, workloads.PANEL, "quality"))
    args = cli.parse_args()
    folder = COHORTS[args.release].DATA
    if args.stage == "record":
        if not args.panel:
            cli.error("a checkpoint requires --panel")
        record(folder, args.release, args.panel)
    print(verify(folder, args.stage == "verify"))
