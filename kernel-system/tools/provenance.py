#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Record a clean upstream release and content-addressed source deltas."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import os
import stat

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "linux-6.12.123"
ARCHIVE_SHA = "392e4f76ff9c70efabf4dc6d35ed340934b8b8c58e1c02fe8e19c53d842d37d5"


def reference_build(key):
    if key in ("rvbase","rvstack"):
        return "rvbase"
    if key in ("armplus","armplusstack"):
        return "armplus"
    if key in ("armbase","armstack"):
        return "armbase"
    if key in ("broadbase","broadstack","broadcov","broadpilot","broadopt","zpages","joint"):
        return "broadbase"
    if key in ("plainbase","plainopt"):
        return "plainbase"
    return "base"


def config_name(key):
    if key in ("broadcov","broadpilot"):
        return key+".config"
    if key in ("coverage","refreshcov"):
        return "gcov.config"
    return {"armbase":"arm64.config","armplus":"armplus.config","rvbase":"riscv64.config","plainbase":"plain.config",
            "broadbase":"broad.config","base":"linux.config"}[reference_build(key)]


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def write_gz(path, data):
    Path(path).write_bytes(gzip.compress(canon(data), compresslevel=6, mtime=0))


def load_gz(path):
    return json.loads(gzip.decompress(Path(path).read_bytes()))


def inventory(src):
    result = {}
    for folder, dirs, names in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        for name in sorted(names):
            path = Path(folder) / name
            rel = path.relative_to(src).as_posix()
            if path.is_symlink():
                result[rel] = ["link", os.readlink(path)]
            elif path.is_file():
                st = path.stat()
                result[rel] = [st.st_size, digest(path)]
    return result


def check(src, release, allowed=None):
    orig = load_gz(release)["files"]
    current = inventory(src)
    delta = {p: current.get(p) for p in sorted(set(orig) | set(current))
             if current.get(p) != orig.get(p)}
    if allowed is not None and sorted(delta) != sorted(allowed):
        raise ValueError(f"tree change set mismatch: {list(delta)} vs {allowed}")
    return delta


def record(src, archive, out):
    if digest(archive) != ARCHIVE_SHA:
        raise ValueError("unexpected release")
    files = inventory(src.resolve())
    if "Makefile" not in files or not 65000 < len(files) < 150000:
        raise ValueError("incomplete Linux tree")
    data = dict(release=RELEASE, sha256=ARCHIVE_SHA, files=files)
    write_gz(out, data)
    print(len(files), "upstream entries", len([p for p in files if p.endswith((".c", ".S"))]),
          "C and assembly sources", digest(out))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("src", type=Path)
    p.add_argument("archive", type=Path)
    p.add_argument("out", type=Path)
    record(**vars(p.parse_args()))
