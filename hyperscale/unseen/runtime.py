"""Rebuild a pinned workload input without modifying the original lab."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

from .design import LAB, require
from .records import PANELS, digest, read, write_or_verify


PACKAGES = {"host": "debian-host", "extras": "debian-extras", "exporter": "exporter-packages",
            "services": "application-packages", "pg-tools": "debian-postgres"}
ROLES = (*PANELS, "audit")
FIXTURE_SOURCE = "/workspace/scratch/kernel-system/linux-6.12.123"
FIXTURE_OBJECTS = "/workspace/scratch/kernel-system/build"
FIXTURE_HEADERS = "/workspace/scratch/kernel/local/usr/include"


def normalize_commands(paths, source, objects, manifest):
    """Normalize only generated Kbuild path records in the disposable copy."""
    changed = []
    for path in sorted(paths.rglob(".*.cmd")):
        key = "linux/" + path.relative_to(paths).as_posix()
        expected = manifest[key][2]
        before = path.read_bytes()
        if sha256(before).hexdigest() == expected:
            continue
        updated = before.replace(os.fsencode(source.resolve()), FIXTURE_SOURCE.encode())
        updated = updated.replace(os.fsencode(objects.resolve()), FIXTURE_OBJECTS.encode())
        require(sha256(updated).hexdigest() == expected, "content differs beyond paths in "+key)
        path.write_bytes(updated)
        changed.append(key)
    return changed


def fixture_objects(temp, source, objects, packages):
    """Rebuild the historical fixture without modifying the kernel objects."""
    manifest = read(LAB / "config/applications-manifest.json")
    require(digest(objects/".config") == digest(LAB/"config/linux.config"),
            "expected standard 6.12.123 object directory")
    paths = temp/"objects"
    for directory in ("include/generated", "arch/x86/include/generated"):
        shutil.copytree(objects/directory, paths/directory)
    for name in (".config", "Module.symvers", "include/config/auto.conf", "include/config/kernel.release",
                 "scripts/module.lds", "scripts/basic/fixdep", "scripts/mod/modpost"):
        (paths/name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(objects/name, paths/name)
    changed = normalize_commands(paths, source, objects, manifest)
    tool = "tools/objtool/objtool"
    expected = manifest["linux/"+tool][2]
    binary = objects/tool
    remap = digest(binary) != expected
    if remap:
        # GCC records source, output and include locations in host-tool DWARF.
        # Use the original names for this copy of the fixture only.
        output = temp/"tool-build"
        output.mkdir()
        shutil.copy2(objects/".config", output/".config")
        prefixes = [(source.absolute(), FIXTURE_SOURCE), (output.absolute(), FIXTURE_OBJECTS),
                    (packages/"host/local/usr/include", FIXTURE_HEADERS)]
        maps = sorted({(str(prefix), old) for path, old in prefixes
                       for prefix in (path.absolute(), path.resolve())})
        options = " ".join(f"-ffile-prefix-map={old}={new}" for old, new in maps)
        subprocess.run(["make", "-s", "-C", source.resolve(), "ARCH=x86_64", "-j2",
                        "O="+str(output.resolve()), "HOSTCFLAGS="+options, "tools/objtool"],
                       check=True, env=dict(os.environ, LC_ALL="C"))
        binary = output/tool
        require(digest(binary) == expected, "objtool differs after path mapping")
    (paths/tool).parent.mkdir(parents=True)
    shutil.copy2(binary, paths/tool)
    return paths, {"normalized_command_records": changed, "rebuilt_objtool": remap}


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
    with tempfile.TemporaryDirectory(dir=out.parent) as temporary:
        if role == "applications":
            headers, mapping = fixture_objects(Path(temporary), source, objects, packages)
            need[role] = (*need[role][:-1], headers)
        subprocess.run([sys.executable, "-B", LAB/"tools/guest.py", source, out, "--prefix",
                        packages/"extras/local", "--busybox", packages/"host/local/usr/bin/busybox",
                        *need[role]], check=True)
    info = verify(out, role)
    if role == "applications":
        info["fixture_paths"] = mapping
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
