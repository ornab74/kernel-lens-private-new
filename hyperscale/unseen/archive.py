"""Stage new immutable data in a separate checkout of the artifacts branch.

This command runs locally and does not push. Existing blobs are immutable.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import restore

from .design import DATA, RELEASES, require
from .records import digest, put, read


def parts(checkout, source, expected, group):
    require(digest(source) == expected, f"unverified artifact {source.name}")
    item = {"size": source.stat().st_size, "sha256": expected, "group": group, "parts": []}
    with source.open("rb") as f:
        while data := f.read(restore.MAX):
            target = f'parts/{expected}/{len(item["parts"]):04d}'
            path = checkout / target
            require(path.resolve() == path, "indirect artifact path")
            if not path.exists():
                put(path, data)
            token = sha256(data).hexdigest()
            require(digest(path) == token, "existing part differs")
            item["parts"].append({"size": len(data), "sha256": token, "path": target})
    return item


def stage(checkout, additions):
    branch = subprocess.check_output(["git", "-C", checkout, "branch", "--show-current"],
                                     text=True).strip()
    require(branch == "artifacts", "use a separate artifacts branch checkout")
    manifest = checkout / "manifest.json"
    doc = read(manifest)
    restore.verify_manifest(manifest.read_bytes(), checkout)
    for path, source, expected, group in additions:
        restore.checked_path(checkout, path)
        item = parts(checkout, source, expected, group)
        require(doc["files"].setdefault(path, item) == item, "conflicting manifest entry")
    raw = (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode()
    files = restore.verify_manifest(raw, checkout)
    for path, _, _, _ in additions:
        restore.unpack(files[path], checkout / path, lambda p: (checkout / p).read_bytes(),
                       verify_only=True)
    manifest.write_bytes(raw)
    note = checkout / "README.md"
    marker = "## Linux workload transfer study"
    prefix = note.read_text().split(marker)[0].rstrip()
    groups = sorted({v["group"] for v in files.values() if v["group"].startswith("field-")})
    text = [prefix, "", marker, "",
            "The [experiment guide](https://github.com/ornab74/kernel-lens-private-new/tree/main/"
            "hyperscale/unseen) documents the sources, build options, forecasts and checks. "
            "Each image delta reconstructs a verified Linux boot image using the historical "
            "base in the main branch. The source for Linux 6.12.123 is in the source group. "
            "The GPL-2.0-only edits and build recipes are on the main branch.", "",
            "In a regular clone on the main branch, restore the desired group.", ""]
    text.extend(f"    python3 restore.py --group {g}" for g in groups)
    note.write_text("\n".join(text) + "\n")
    print("Verified", len(additions), "staged artifacts", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("checkout", type=Path)
    cli.add_argument("--release", choices=RELEASES, required=True)
    cli.add_argument("--deltas", type=Path)
    cli.add_argument("--source", type=Path)
    args = cli.parse_args()
    version = args.release
    items = []
    if args.source:
        items.append((f"downloads/linux-field/linux-{version}.tar.xz", args.source,
                      RELEASES[version], "field-source"))
    if args.deltas:
        for name, entry in read(DATA / f"deltas-{version}.json").items():
            items.append((f"downloads/linux-field/{version}/{name}.bsdiff",
                          args.deltas / (name+".bsdiff"), entry["delta"], "field-"+version))
    if not items:
        cli.error("specify --deltas or --source")
    stage(args.checkout.resolve(), items)
