"""Interleave clean and changed kernels. Keep all results including timeouts."""

import argparse
from collections import Counter
from math import isfinite
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from ..unseen import protocol, quality
from ..unseen.design import DATA as ORIGINAL, LAB, fingerprint, require
from ..unseen.records import (digest, pack, parse, put, read, reference, tag, unpack,
                              write_or_verify)


HERE = Path(__file__).resolve().parent
ROOT = HERE/"evidence"
RELEASE = "6.12.123"
SUBJECTS = ("reference", "digits-bf")
SEED = "kernel-lens/audit-repeat/6.12.123/v1"
LIMIT = 240


def schedule():
    seq = range(1, 31)
    first = set(sorted(seq, key=lambda k: fingerprint([SEED, k]))[:15])
    return [{"release": RELEASE, "pair": k, "slot": i, "build": name, "mode": "audit"}
            for k in seq for i, name in enumerate(SUBJECTS if k in first else SUBJECTS[::-1], 1)]


def registration(images=None):
    ids = protocol.check_lock(ORIGINAL, RELEASE)
    keys = {name: ids[name] for name in SUBJECTS}
    if images is not None:
        require(all(digest(images/name) == key for name, key in keys.items()),
                "different restored subjects")
    sources = [HERE/"PLAN.md", Path(__file__), LAB/"tools/run.py", Path(quality.__file__),
               LAB/"config/audit-runtime.json"]
    rejected, = (ORIGINAL/"failures"/RELEASE/"audit").glob("digits-bf-audit.json.gz.ba23afb3522eced1")
    recovered = ORIGINAL/"quality"/RELEASE/"digits-bf-audit.json.gz"
    return {"images": keys, "schedule": schedule(), "timeout_seconds": LIMIT,
            "sources": {str(k.relative_to(LAB.parent)): digest(k) for k in sources},
            "incident": digest(rejected), "later_success": digest(recovered),
            "emulator": {k: reference("standard")[k] for k in ("qemu", "qemu_sha256", "firmware")}}


def path(root, row):
    return root/"trials"/f'{row["pair"]:02d}-{row["slot"]}-{row["build"]}.json.gz'


def markers(raw):
    lines = raw.decode(errors="replace").splitlines()
    return {"boot_marker": f"LENS BOOT {RELEASE} 0-1" in lines,
            "rcu_stall": any("rcu:" in line and "detected stalls" in line for line in lines),
            "complete_marker": "LENS COMPLETE" in lines}


def execute(root, row, image, runtime, scratch):
    dest = path(root, row)
    require(not dest.exists(), "cannot replace a repetition")
    with TemporaryDirectory(dir=scratch) as tmp:
        folder = Path(tmp)
        started = monotonic()
        child = subprocess.run([sys.executable, "-B", LAB/"tools/run.py", image, runtime, folder,
                                "audit", "--suite", "standard", "--timeout", str(LIMIT),
                                "--cpus", "2"], capture_output=True)
        elapsed = monotonic()-started
        serial = folder/"serial.txt"
        if not serial.exists():
            put(serial, b"")
        if child.returncode == 0:
            raw = pack(row, folder, quality.FILES)
        else:
            write_or_verify(folder/"failure.json", {"returncode": child.returncode,
                            "driver_seconds": round(elapsed, 3),
                            "timeout": b"subprocess.TimeoutExpired:" in child.stderr})
            raw = pack(row, folder, ("serial.txt", "failure.json"))
        put(dest, raw)


def inspect(raw, row, key):
    try:
        files = unpack(raw, row, quality.FILES)
    except ValueError:
        files = unpack(raw, row, ("serial.txt", "failure.json"))
        failure = parse(files["failure.json"])
        require(type(failure["returncode"]) is int and failure["returncode"] != 0 and
                type(failure["timeout"]) is bool and isfinite(failure["driver_seconds"])
                and failure["driver_seconds"] > 0 and (not failure["timeout"] or
                failure["driver_seconds"] >= LIMIT), "incorrect failure evidence")
        return {**markers(files["serial.txt"]), **failure, "passed": False}
    checks = quality.inspect(raw, row, key)
    trial = parse(files["trial.json"])
    seconds = trial["host_elapsed_s"]
    return {**markers(files["serial.txt"]), "checks": checks, "trial": tag(trial),
            "host_seconds": seconds, "timeout": False, "passed": seconds <= LIMIT}


def collect_all(root, images, runtime, scratch):
    locked = registration(images)
    require(read(root/"lock.json") == locked, "audit lock mismatch")
    exe = shutil.which("qemu-system-x86_64")
    firmware = Path(os.environ.get("QEMU_DATA", "/usr/share/qemu"))/"qboot.rom"
    require(exe and digest(exe) == locked["emulator"]["qemu_sha256"]
            and digest(firmware) == locked["emulator"]["firmware"], "emulator or firmware changed")
    expected = read(LAB/"config/audit-runtime.json")
    require(read(runtime/"runtime.json") == expected and
            all(digest(runtime/k) == v for k, v in expected.items()), "wrong correctness guest")
    for row in schedule():
        subject = row["build"]
        dest = path(root, row)
        if not dest.exists():
            execute(root, row, images/subject, runtime, scratch)
        result = inspect(dest.read_bytes(), row, locked["images"][subject])
        print(dest.name, "pass" if result["passed"] else "failure", flush=True)


def summarize(rows):
    require(len(rows) == 60 and [{k: row[k] for k in spec} for spec, row in
            zip(schedule(), rows, strict=True)] == schedule(), "incomplete or reordered repetitions")
    identities = [r["trial"] for r in rows if "trial" in r]
    require(len(set(identities)) == len(identities), "repeated audit evidence")
    result = {}
    for name in SUBJECTS:
        cohort = [r for r in rows if r["build"] == name]
        times = [r["host_seconds"] for r in cohort if r["passed"]]
        missed = len(cohort)-len(times)
        result[name] = {"attempts": len(cohort), "missed": missed, "completed": len(times),
                        "timeouts": sum(r["timeout"] for r in cohort),
                        "missing_boot_marker": sum(not r["boot_marker"] for r in cohort),
                        "rcu_stalls": sum(r["rcu_stall"] for r in cohort),
                        "iid_upper95_if_no_failure": None if missed else round(1-.05**(1/len(times)), 8),
                        "median_seconds_completed": median(times) if times else None}
    table = Counter()
    for i in range(0, len(rows), 2):
        outcomes = {r["build"]: r["passed"] for r in rows[i:i+2]}
        table["/".join("pass" if outcomes[k] else "fail" for k in SUBJECTS)] += 1
    return {"subjects": result, "reference_then_changed": dict(table), "production_authorized": False}


def score(root, verify=True):
    contract = registration()
    require(read(root/"lock.json") == contract, "unexpected registration")
    require({path(root, r) for r in schedule()} ==
            {p for p in (root/"trials").rglob("*") if p.is_file()}, "unexpected repeat trials")
    rows = []
    for row in schedule():
        loc = path(root, row)
        check = inspect(loc.read_bytes(), row, contract["images"][row["build"]])
        rows.append({**row, **check, "sha256": digest(loc)})
    result = summarize(rows)
    write_or_verify(root/"results.json", {**result, "attempts": rows,
                                         "lock": digest(root/"lock.json")}, verify)
    print("Two-vCPU repetition", result, flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "collect", "score", "verify"))
    parser.add_argument("--images", type=Path)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--dest", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.stage == "freeze":
        require(args.images and not (args.dest/"trials").exists(), "late or incomplete registration")
        write_or_verify(args.dest/"lock.json", registration(args.images))
        print("Registered 30 interleaved pairs")
    elif args.stage == "collect":
        require(args.images and args.audit and args.scratch, "supply restored images, audit and scratch")
        collect_all(args.dest, args.images, args.audit, args.scratch)
    else:
        score(args.dest, args.stage == "verify")
