"""Run a fixed collection schedule in isolated QEMU guests with no host installs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from .design import DATA, LAB, RELEASES, calibration, require, schedule
from .records import (PANELS, digest, inspect_pack, pack, path_for, put, read,
                      reference, tag)


def preflight(runtime, panel):
    ref = reference(panel)
    exe = shutil.which("qemu-system-x86_64")
    fw = Path(os.environ.get("QEMU_DATA", "/usr/share/qemu")) / "qboot.rom"
    require(exe and digest(exe) == ref["qemu_sha256"] and digest(fw) == ref["firmware"],
            "unexpected emulator or firmware")
    require(read(runtime / "runtime.json") == ref["runtime"]
            and all(digest(runtime / k) == v for k, v in ref["runtime"].items()),
            "different guest runtime")


def run_guest(image, runtime, work, mode, panel, cpus=1):
    subprocess.run([sys.executable, "-B", str(LAB / "tools/run.py"), str(image), str(runtime),
                    str(work), mode, "--suite", panel, "--timeout", "3600",
                    "--cpus", str(cpus)], check=True, stdout=subprocess.DEVNULL)


def collect(runtime, panel, release, images, dest, scratch, workers, train, first, last):
    if train:
        require(panel == "standard" and release == "6.12.123" and not images,
                "calibration uses only the archived standard builds")
        rows = calibration()
    else:
        require(images is not None, "supply --images for held-out guests")
        from .protocol import check_lock
        check_lock(dest, release)
        rows = schedule(release, panel)
    run_schedule(rows, runtime, panel, release, images, dest, scratch, workers, train, first, last)


def run_schedule(rows, runtime, panel, release, images, dest, scratch, workers, train=False,
                 first=1, last=None):
    require(all(r["release"] == release and r["panel"] == panel for r in rows),
            "assignment belongs to a different cohort")
    preflight(runtime, panel)
    last = len(rows) if last is None else last
    require(1 <= first <= last <= len(rows), "invalid schedule slice")
    todo, seen, verified = [], set(), {}
    for number, row in enumerate(rows, 1):
        name = row["build"]
        if name not in verified:
            if train:
                image = LAB / "builds" / name / "bzImage"
                key = read(image.parent / "build.json")["image"]
            else:
                image = images / name
                key = read(dest / "builds" / release / (name+".json"))["binary"]["image"]
            require(digest(image) == key, f"image mismatch for {name}")
            verified[name] = image, key
        image, key = verified[name]
        path = path_for(dest, row, train)
        if path.exists():
            token = tag(inspect_pack(path.read_bytes(), row, key))
            require(token not in seen, "duplicate trial artifacts")
            seen.add(token)
        elif first <= number <= last:
            todo.append((number, row, path, image, key))
    print("preflight passed", release, panel, len(todo), "guests pending", flush=True)

    def execute(item):
        number, row, path, image, key = item
        with tempfile.TemporaryDirectory(dir=scratch, prefix="field-") as tmp:
            work = Path(tmp)
            try:
                run_guest(image, runtime, work, "measure", panel)
                raw = pack(row, work)
                trial = inspect_pack(raw, row, key)
                put(path, raw)
                print(f'{number}/{len(rows)} {path.name} verified, {trial["host_elapsed_s"]}s',
                      flush=True)
                return tag(trial)
            except Exception:
                # Retain unsuccessful attempts for review. Never label them as completed.
                log = work / "serial.txt"
                if log.is_file():
                    failure = dest / "failures" / release / panel / (path.name + "." + digest(log)[:16])
                    if not failure.exists():
                        put(failure, pack(row, work, ("serial.txt",)))
                    print(log.read_text(errors="replace")[-1000:], flush=True)
                raise

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for token in pool.map(execute, todo):
            require(token not in seen, "duplicate trial artifacts")
            seen.add(token)
    print("verified", len(seen), "of", len(rows), "distinct guests", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("runtime", type=Path)
    cli.add_argument("--panel", choices=PANELS, default="standard")
    cli.add_argument("--release", choices=RELEASES, default="6.12.123")
    cli.add_argument("--images", type=Path)
    cli.add_argument("--dest", type=Path, default=DATA)
    cli.add_argument("--scratch", type=Path)
    cli.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    cli.add_argument("--train", action="store_true")
    cli.add_argument("--first", type=int, default=1, help="first scheduled guest, inclusive")
    cli.add_argument("--last", type=int, help="last scheduled guest, inclusive")
    collect(**vars(cli.parse_args()))
