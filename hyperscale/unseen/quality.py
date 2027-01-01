"""Run and verify independent per-image correctness checks in disposable guests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile

from .collect import run_guest
from .design import ALL, DATA, LAB, RELEASES, require
from .records import (PANELS, digest, pack, put, read, reference, unpack, validate)


FILES = ("serial.txt", "trial.json")


def assignments(release, names=ALL):
    for name in names:
        for mode in ("kunit", "audit"):
            yield {"release": release, "build": name, "mode": mode}


def location(dest, case):
    return dest / "quality" / case["release"] / f'{case["build"]}-{case["mode"]}.json.gz'


def inspect(raw, case, key, *, kunit_expected=None):
    mode = case["mode"]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for f, data in unpack(raw, case, FILES).items():
            (folder / f).write_bytes(data)
        log = (folder / "serial.txt").read_text()
        actual = read(folder / "trial.json")
        ref = reference("standard")
        require(actual["schema"] == 1 and actual["mode"] == mode and actual["image"] == key
                and type(actual["host_elapsed_s"]) in (int, float) and actual["host_elapsed_s"] > 0
                and actual["cpus"] == (2 if mode == "audit" else 1)
                and actual["artifacts"] == {"serial.txt": digest(folder / "serial.txt")}
                and all(actual[k] == ref[k] for k in ("qemu_sha256", "qemu", "firmware")),
                "incorrect quality evidence")
        reconstructed = validate(log, ["noop", *PANELS["standard"]], mode, folder)
        require(all(actual[k] == v for k, v in reconstructed.items()), "quality record changed")
        if mode == "kunit":
            expected = (read(LAB / "logs/base/kunit/trial.json")
                        if kunit_expected is None else kunit_expected)
            require(f'Linux version {case["release"]} ' in log and all(
                actual[k] == expected[k] for k in ("passed", "skipped", "suites")),
                "different KUnit coverage or kernel version")
            return {"suites": len(actual["suites"]), "passed": len(actual["passed"]),
                    "skipped": len(actual["skipped"])}
        expected = read(LAB / "logs/validation/base/trial.json")
        require(mode == "audit" and f'LENS BOOT {case["release"]} 0-1' in log.splitlines()
                and actual["checks"] == expected["checks"]
                and actual["runtime"] == read(LAB / "config/audit-runtime.json")
                and actual["audit"][0]["schema"] == expected["audit"][0]["schema"]
                and actual["audit"][1]["bytes"] == expected["audit"][1]["bytes"],
                "inconsistent two-CPU contracts")
        return {"verified_pages": actual["audit"][1]["verified_pages"],
                "swap_in": actual["audit"][1]["swap_in"], "jobs": len(actual["cases"])-1}


def verify(dest, release, keys, *, names=ALL, kunit_expected=None):
    records = {}
    require(set(keys) == set(names), "wrong quality population")
    expected = {location(dest, c) for c in assignments(release, names)}
    require(set((dest / "quality" / release).glob("*.json.gz")) == expected,
            "quality evidence missing or unexpected")
    for case in assignments(release, names):
        path = location(dest, case)
        result = inspect(path.read_bytes(), case, keys[case["build"]], kunit_expected=kunit_expected)
        records[path.name] = dict(result, sha256=digest(path))
    return records


def collect(dest, runtime, release, images, scratch, workers):
    from .protocol import check_lock
    keys = check_lock(dest, release)
    run_checks(dest, runtime, release, images, scratch, workers, keys)


def run_checks(dest, runtime, release, images, scratch, workers, keys, *, names=ALL,
               kunit_expected=None):
    require(set(keys) == set(names), "wrong quality population")
    expected = read(LAB / "config/audit-runtime.json")
    require(read(runtime / "runtime.json") == expected
            and all(digest(runtime / path) == h for path, h in expected.items()),
            "audit runtime mismatch")
    for name, key in keys.items():
        require(digest(images / name) == key, "wrong image for quality run")

    def execute(case):
        path, key = location(dest, case), keys[case["build"]]
        if path.exists():
            inspect(path.read_bytes(), case, key, kunit_expected=kunit_expected)
            return
        with tempfile.TemporaryDirectory(dir=scratch, prefix="quality-") as tmp:
            work = Path(tmp)
            mode = case["mode"]
            try:
                run_guest(images / case["build"], runtime, work, mode, "standard",
                          cpus=2 if mode == "audit" else 1)
                raw = pack(case, work, FILES)
                result = inspect(raw, case, key, kunit_expected=kunit_expected)
                put(path, raw)
                print(path.name, result, flush=True)
            except Exception:
                log = work / "serial.txt"
                if log.is_file():
                    failure = dest / "failures" / release / mode / (path.name+"."+digest(log)[:16])
                    if not failure.exists():
                        put(failure, pack(case, work, ("serial.txt",)))
                    print(log.read_text(errors="replace")[-1000:], flush=True)
                raise

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(execute, assignments(release, names)))
    records = verify(dest, release, keys, names=names, kunit_expected=kunit_expected)
    print("Verified", len(records), "quality guests", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("runtime", type=Path)
    cli.add_argument("--release", choices=RELEASES, default="6.12.123")
    cli.add_argument("--images", type=Path, required=True)
    cli.add_argument("--dest", type=Path, default=DATA)
    cli.add_argument("--scratch", type=Path)
    cli.add_argument("--workers", type=int, choices=range(1, 4), default=2)
    collect(**vars(cli.parse_args()))
