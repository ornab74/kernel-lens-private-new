"""Measure portable-reader costs and exercise abstention and rollback.

Timing values describe one run on this host. Integrity tests have exact
expectations. They run against the genuine release after package verification.
"""

import argparse
import json
from math import ceil
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns

from ..unseen.design import require
from ..unseen.records import digest, write_or_verify
from . import monitor, reader


def stats(values):
    v = sorted(values)
    return {"observations": len(v), "p50_ms": v[ceil(.5*len(v))-1]/1e6,
            "p95_ms": v[ceil(.95*len(v))-1]/1e6, "worst_ms": v[-1]/1e6}


def measure(cases, run):
    duration, cpu = [], []
    for case in cases:
        t0, c0 = perf_counter_ns(), process_time_ns()
        run(case)
        cpu.append(process_time_ns()-c0)
        duration.append(perf_counter_ns()-t0)
    return {"elapsed": stats(duration), "process_cpu": stats(cpu)}


def invoke(bundle, *args, disable=False):
    env = os.environ.copy()
    if disable:
        env["KERNEL_LENS_DISABLE"] = "1"
    proc = subprocess.run([sys.executable, "-I", "-S", bundle, *args],
                          capture_output=True, cwd=bundle.parent, timeout=30, env=env)
    out = json.loads(proc.stdout)
    require(out["production_authorized"] is False and out["measurement_required"] is True,
            "unsafe authorization")
    return proc.returncode, out


def checks(bundle, data, image):
    key = reader.identity(image)
    require(key in data["images"], "unregistered input")
    model = data["models"][data["images"][key]["model"]]
    expected = 3 if model["failed_checks"] else 0
    code, default = invoke(bundle, "--image", image)
    require(code == expected, "wrong gate")
    code, scoped = invoke(bundle, "--image", image, "--research")
    require(code == 0 and scoped["status"] == "research_only", "unavailable replay")
    code, wrong = invoke(bundle, "--image", image, "--panel", "other", "--research")
    require(code == 3 and wrong["reason"] == "unmeasured_combination", "unknown suite admitted")
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        changed = folder / "different"
        raw = bytearray(image.read_bytes())
        raw[-1] ^= 1
        changed.write_bytes(raw)
        code, altered = invoke(bundle, "--image", changed, "--research")
        require(code == 3 and altered["reason"] == "unknown_image", "unknown image admitted")
        code, disabled = invoke(bundle, "--image", image, "--research", disable=True)
        require(code == 3 and disabled["reason"] == "operator_disabled"
                and "change_pct" not in disabled, "withdrawal failed")
        code, again = invoke(bundle, "--image", image)
        require(again == default and code == expected, "immutable reader replay differed")
    return {"valid_default": default["status"], "explicit_replay": scoped["status"],
            "wrong_suite": wrong["reason"], "changed_image": altered["reason"],
            "withdrawn": disabled["reason"], "repeat_identical": True}


def qualify(bundle, image, rounds):
    data = monitor.verified_bundle(bundle)
    key = reader.identity(image)
    proven = checks(bundle, data, image)
    cases = [(sha, panel) for sha, entry in data["images"].items() for panel in entry["verified_panels"]]
    statuses = {}
    for sha, panel in cases:
        response = reader.request(data, sha, panel)
        require(response["production_authorized"] is False, "unexpected authorization")
        status = response["status"]
        statuses[status] = statuses.get(status, 0)+1
    # Warm code and page caches before timing. No disk I/O in the hot projection.
    reader.self_test(data)
    reader.identity(image)
    projection = measure(cases*rounds, lambda case: reader.request(
        data, case[0], case[1], research=True, details=True))
    hashing = measure([image]*rounds, reader.identity)
    cli = []
    for _ in range(rounds):
        t = perf_counter_ns()
        code, _ = invoke(bundle, "--image", image, "--research")
        cli.append(perf_counter_ns()-t)
        require(code == 0, "replay failed")
    return {"schema": 1, "python": platform.python_version(), "machine": platform.machine(),
            "bundle_sha256": digest(bundle), "image_sha256": key, "image_bytes": image.stat().st_size,
            "rounds": rounds, "scope_decisions": statuses, "checks": proven,
            "projection_from_digest": projection, "cached_image_hash": hashing,
            "fresh_interpreter_with_cached_image": stats(cli),
            "production_authorized": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=30)
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    if not 5 <= args.rounds <= 1000:
        parser.error("use 5 to 1000 rounds")
    result = qualify(args.bundle.resolve(), args.image.absolute(), args.rounds)
    if args.record:
        write_or_verify(args.record, result)
    print(json.dumps(result, indent=2, sort_keys=True))
