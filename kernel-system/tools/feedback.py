#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a kernel with the same release and config using observed branch counts."""
from pathlib import Path
import os
import sys
import argparse
from contextlib import nullcontext
import shutil
import subprocess
import json
from provenance import ROOT, digest, write_gz
from surface import read, save, tag
from index import index


def report(folder, inputs, destination):
    records = sorted((read(f) for f in folder.rglob("*.o.json")), key=lambda r:r["object"])
    if not records:
        raise ValueError("no compiler feedback logs")
    result = derive(records, inputs)
    destination.mkdir(parents=True, exist_ok=True)
    write_gz(destination / "gcc.json.gz", records)
    save(destination / "compiler.json", result)
    print("applied", result["applied"], "fallback", result["fallback"],
          "functions", result["confirmed_functions"], "edges", result["confirmed_arcs"], flush=True)


def derive(records, inputs):
    pending = set(inputs["files"])
    for row in records:
        key = str(Path(row["object"]).with_suffix(".gcda"))
        pending.remove(key)
        if row["input"] != inputs["files"][key]["feedback"]:
            raise ValueError(key)
    applied = [r for r in records if r["status"] == "applied"]
    if not applied:
        raise ValueError("no accepted object feedback")
    result = dict(active_profiles=inputs["active"], applied=len(applied),
                  fallback=len(records)-len(applied), unused=sorted(pending),
                  confirmed_arcs=sum(r["arcs"] for r in applied),
                  confirmed_functions=sum(r["functions"] for r in applied),
                  training=tag(inputs))
    for row in records:
        if row["status"] not in ("applied", "fallback"):
            raise ValueError("unrecognized GCC result")
        if row["status"]=="applied" and (row["arcs"]<=0 or row["functions"]<=0):
            raise ValueError("unconfirmed feedback")
    return result


def build(src, obj, images, directory, jobs, dest, key):
    src, obj, dest = src.resolve(), obj.resolve(), dest.resolve()
    out = dest / "builds" / key
    inputs = dest / "config/feedback.json"
    config = ROOT / ("config/plain.config" if key=="plainopt" else "config/linux.config")
    if (out / "build.json").exists():
        raise FileExistsError(out)
    if not (obj / ".config").is_file():
        shutil.copyfile(config, obj / ".config")
    if digest(obj / ".config") != digest(config):
        raise ValueError("different kernel config")
    wrapper = ROOT / "tools/feedback-cc"
    metadata = read(inputs)
    for rel, spec in metadata["files"].items():
        if digest(obj / rel) != spec["feedback"]:
            raise ValueError("bad training input " + rel)
    env = dict(os.environ, KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC",
               KBUILD_BUILD_USER="lab", KBUILD_BUILD_HOST="offline", KBUILD_BUILD_VERSION="1",
               LENS_OBJECTS=str(obj), LENS_REPORT=str(directory.resolve()), LENS_INPUT=str(inputs))
    log = dest / "logs" / (key + "-build.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    if key=="guided":
        phase=nullcontext([])
    else:
        from policy import variant
        phase=variant(src,obj,dest,key,directory.resolve(),env)
    # Register the same source-path adapter in the original and replayed GCC
    # commands. On the recorded build the source prefix is already canonical.
    from linepaths import original
    adapter=original(obj,src,env,key,dest)
    with phase as files:
        with log.open("wb") as f:
            subprocess.run(["make", "-C", str(src), "O=" + str(obj), "ARCH=x86_64",
                            "CC=" + str(wrapper), *adapter, f"-j{jobs}", "bzImage", "modules"], env=env,
                           stdout=f, stderr=subprocess.STDOUT, check=True)
        report(directory, metadata, dest / "results" / key)
        meta = index(src, obj, out, files, config, ROOT / "config/release.json.gz")
        images.mkdir(exist_ok=True, parents=True)
        if (images / key).exists():
            raise FileExistsError("debug ELF already exists")
        shutil.copyfile(obj / "vmlinux", images / key)
        if digest(images / key) != meta["elf"]:
            raise ValueError("copy mismatch")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("src", "obj", "images", "directory"):
        p.add_argument(name, type=Path)
    p.add_argument("-j", "--jobs", type=int, default=4)
    p.add_argument("--dest", type=Path, default=ROOT)
    p.add_argument("--key", default="guided")
    build(**vars(p.parse_args()))
