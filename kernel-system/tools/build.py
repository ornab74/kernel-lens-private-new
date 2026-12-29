#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build an independent, registered Linux change in a dedicated scratch tree."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import difflib
from provenance import ROOT, digest, load_gz, config_name
from index import index


def patch_files(patch):
    lines = patch.read_text().splitlines()
    paths = [line[6:].split("\t")[0] for line in lines if line.startswith("+++ b/")]
    if not paths or any(p.startswith("/") or ".." in Path(p).parts or
                        not p.endswith((".c", ".h", ".S")) for p in paths):
        raise ValueError("use an in-tree source change")
    return paths


def variant(src, obj, slug, images, dest=None, jobs=4):
    arm = slug.startswith("arm")
    riscv = slug in ("rvbase","rvstack")
    arch = "arm64" if arm else "riscv64" if riscv else "x86_64"
    src, obj = src.resolve(), obj.resolve()
    dest = ROOT if dest is None else dest.resolve()
    config = ROOT / "config" / config_name(slug)
    release_file = ROOT / "config/release.json.gz"
    release = load_gz(release_file)["files"]
    patch = dest / "patches" / (slug + ".patch")
    files = [] if slug in ("base", "armbase", "armplus", "rvbase", "plainbase", "broadbase") else patch_files(patch)
    out = dest / "builds" / slug
    if (out / "build.json").exists() or (images / slug).exists():
        raise FileExistsError(slug)
    if (obj / ".config").exists():
        if digest(obj / ".config") != digest(config):
            raise ValueError("different kernel config")
    else:
        obj.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(config, obj / ".config")
    originals = {}
    for p in files:
        if digest(src / p) != release[p][1]:
            raise ValueError("scratch source is not clean: " + p)
        originals[p] = (src / p).read_bytes()
    env = dict(os.environ, KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC",
               KBUILD_BUILD_USER="lab", KBUILD_BUILD_HOST="offline", KBUILD_BUILD_VERSION="1")
    log = dest / "logs" / (slug + "-build.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    images.mkdir(parents=True, exist_ok=True)
    # The patch is authored locally. Apply to a temporary copy of the listed files.
    # Only install those bytes if the scratch tree is clean, and only revert our bytes.
    staged = {}
    if files:
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            for p, data in originals.items():
                (stage / p).parent.mkdir(parents=True, exist_ok=True)
                (stage / p).write_bytes(data)
            subprocess.run(["patch", "-p1", "-F0", "--batch", "--forward", "-i",
                            str(patch.resolve())], cwd=stage, check=True)
            staged = {p: (stage / p).read_bytes() for p in files}
    try:
        for p in files:
            if (src / p).read_bytes() != originals[p]:
                raise ValueError("source changed while preparing")
            (src / p).write_bytes(staged[p])
        with log.open("wb") as f:
            goals = ["CROSS_COMPILE=aarch64-linux-gnu-","Image","modules"] if arm else ["bzImage", "modules"]
            if riscv:
                goals=["CROSS_COMPILE=riscv64-linux-gnu-","Image","modules"]
            subprocess.run(["make", "-C", str(src), "O=" + str(obj), "ARCH=" + ("riscv" if riscv else arch),
                            f"-j{jobs}", *(["KCFLAGS=-g1"] if slug in ("broadbase","broadstack","zpages","armplus","armplusstack","rvbase","rvstack") else []),
                            *goals], env=env,
                           stdout=f, stderr=subprocess.STDOUT, check=True)
        print("linked", slug, flush=True)
        meta = index(src, obj, out, files, config, release_file, arch)
        shutil.copyfile(obj / "vmlinux", images / slug)
        if digest(images / slug) != meta["elf"]:
            raise ValueError("debug ELF mismatch after copy")
    finally:
        for p in files:
            if (src / p).read_bytes() == staged[p]:
                (src / p).write_bytes(originals[p])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("obj", type=Path)
    ap.add_argument("slug")
    ap.add_argument("images", type=Path)
    ap.add_argument("--dest", type=Path)
    ap.add_argument("-j", "--jobs", type=int, default=4)
    variant(**vars(ap.parse_args()))
