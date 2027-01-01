"""Rebuild a pinned workload input without modifying the original lab."""

import argparse
from pathlib import Path
import platform
import subprocess
import sys

from .design import LAB, require
from .records import PANELS, digest, read, write_or_verify


PACKAGES = {"host": "debian-host", "extras": "debian-extras", "exporter": "exporter-packages",
            "services": "application-packages", "pg-tools": "debian-postgres"}
ROLES = (*PANELS, "audit")


def verify(root, role):
    name = "runtime.json" if role == "standard" else role+"-runtime.json"
    expected = read(LAB / "config" / name)
    actual = read(root / "runtime.json")
    require(actual.keys() == expected.keys(), "wrong runtime file list")
    for k, h in expected.items():
        require(actual[k] == h == digest(root/k), f"{role} input differs: {k}")
    return {"role": role, "files": {k: {"bytes": (root/k).stat().st_size, "sha256": h}
                                     for k, h in expected.items()},
            "manifest_entries": len(read(root / "manifest.json"))}


def build(out, role, source, packages, objects=None):
    require(role in ROLES and platform.machine() == "x86_64", "expected x86-64 host")
    require(not out.exists(), "use a fresh output directory")
    need = {"standard": (), "audit": ("--audit",),
            "postgres": ("--postgres", packages/"pg-tools/local"),
            "exporter": ("--exporter", packages/"exporter/local/usr/bin/prometheus-node-exporter"),
            "applications": ("--applications", packages/"services/local", "--headers", objects)}
    require(role != "applications" or objects is not None,
            "applications requires the 6.12.123 build objects")
    subprocess.run([sys.executable, "-B", LAB/"tools/guest.py", source, out, "--prefix",
                    packages/"extras/local", "--busybox", packages/"host/local/usr/bin/busybox",
                    *need[role]], check=True)
    info = verify(out, role)
    info["builder"] = {k: digest(LAB/"tools"/k) for k in ("guest.py", "counter.c",
                                                        "appuser.py", "pguser.py")}
    info["compiler"] = subprocess.check_output(["gcc", "--version"], text=True).splitlines()[0]
    info["package_manifests"] = {k: digest(LAB/"config"/(v+".json")) for k, v in PACKAGES.items()}
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("fetch", "build", "verify"))
    parser.add_argument("path", type=Path, help="package root for fetch, runtime directory otherwise")
    parser.add_argument("--role", choices=ROLES)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--objects", type=Path)
    parser.add_argument("--packages", type=Path)
    parser.add_argument("--record", type=Path, help="write one proof of a successful rebuild")
    args = parser.parse_args()
    if args.stage == "fetch":
        for k, manifest in PACKAGES.items():
            subprocess.run([sys.executable, "-B", LAB/"tools/packages.py",
                            LAB/"config"/(manifest+".json"), args.path/k], check=True)
    else:
        if not args.role:
            parser.error("specify --role")
        if args.stage == "verify":
            if args.record:
                parser.error("only build writes a rebuild receipt")
            doc = verify(args.path, args.role)
        else:
            if not args.packages or not args.source:
                parser.error("specify --source and --packages")
            doc = build(args.path, args.role, args.source, args.packages, args.objects)
            if args.record:
                write_or_verify(args.record, doc)
        print(args.role, "matched", len(doc["files"]), "files and a manifest of",
              doc["manifest_entries"], "entries")
