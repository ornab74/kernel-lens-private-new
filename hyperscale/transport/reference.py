"""Register and validate the *stock only* inputs to release adaptation."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tarfile
import tempfile

from ..linux_field.extract import resolve
from ..unseen import quality
from ..unseen.collect import preflight, run_guest
from ..unseen.design import require
from ..unseen.protocol import seal
from ..unseen.records import (PANELS, RAW, check, counts, digest, pack, parse, put,
                              read, tag, unpack)
from ..unseen.training import ANCHORS, exposures
from . import design


def profile(folder, panel, *, jobs=None):
    """Recount eight unambiguous ftrace names from the new reference."""
    jobs = PANELS[panel] if jobs is None else jobs
    names = ["noop", *jobs]
    with tarfile.open(folder / "profiles.tar.gz") as archive:
        remaining = {"functions", *(j+".trace" for j in names)}
        entries = {}
        for m in archive:
            require(m.name in remaining and m.isfile() and m.size <= 32*1024**2,
                    "wrong profile archive")
            remaining.remove(m.name)
            entries[m.name] = archive.extractfile(m).read().decode()
        require(not remaining, "profile entries missing")
    functions = [s.split()[0] for s in entries["functions"].splitlines() if s.strip()]
    unique = Counter(k[:30] for k in functions)
    for symbol, _ in ANCHORS.values():
        require(symbol in functions and unique[symbol] == 1, "unknown or ambiguous "+symbol)
    raw = {j: entries[j+".trace"] for j in names}
    hits, unknown, _ = resolve(raw, functions, [])
    require(not any(k in row for k, _ in ANCHORS.values() for row in unknown.values()),
            "unresolved reference anchor")
    return {j: exposures(hits[j]) for j in jobs}


def labels(panel):
    return [(panel, "profile", "profile"),
            *((panel, f"stock-{i}", "measure") for i in range(1, 4))]


def stock_folder(dest, panel, name):
    return dest / "setup" / panel / name


def inputs(dest, source, key, seen, cohort=design):
    """Update the reference only. Keep previous model parameters frozen."""
    recorded, features, totals = {}, {}, {}
    for panel in PANELS:
        samples = []
        for _, name, mode in labels(panel):
            folder = stock_folder(dest, panel, name)
            trial = check(folder, panel, cohort.RELEASE, key, mode)
            trial_id = tag(trial)
            require(trial_id not in seen, "repeated reference observation")
            seen.add(trial_id)
            recorded[panel+"/"+name] = {"trial": trial_id, "digest": digest(folder / "trial.json")}
            if mode == "measure":
                samples.append(counts(trial, panel))
            else:
                features[panel] = profile(folder, panel)
        totals[panel] = {**source["counts"][panel], "base": {
            "n": len(samples), "sums": {j: sum(s[j] for s in samples) for j in PANELS[panel]}}}
    return {**source, "features": features, "counts": totals}, recorded


def inventory(dest, key, cohort=design):
    case = {"release": cohort.RELEASE, "build": "reference", "mode": "kunit"}
    raw = (dest / "setup/kunit.json.gz").read_bytes()
    recorded = parse(unpack(raw, case, quality.FILES)["trial.json"])
    quality.inspect(raw, case, key, kunit_expected=recorded)
    require(set(recorded["suites"]) == set(read(quality.LAB / "logs/base/kunit/trial.json")["suites"]),
            "different set of KUnit suites")
    return {k: recorded[k] for k in ("passed", "suites", "skipped")}


def collect(dest, images, runtime, panel, scratch, workers, kunit, cohort=design):
    keys = seal(dest, cohort.RELEASE, True, **cohort.PARAMETERS)
    key = keys["reference"]
    image = images / "reference"
    require(digest(image) == key, "wrong reference")
    preflight(runtime, panel)
    if kunit:
        path = dest / "setup/kunit.json.gz"
        case = {"release": cohort.RELEASE, "build": "reference", "mode": "kunit"}
        if not path.exists():
            with tempfile.TemporaryDirectory(dir=scratch) as tmp:
                work = Path(tmp)
                run_guest(image, runtime, work, "kunit", "standard")
                put(path, pack(case, work, quality.FILES))
        print("Reference KUnit", {k: len(v) for k, v in inventory(dest, key, cohort).items()},
              flush=True)

    def execute(item):
        _, name, mode = item
        out = stock_folder(dest, panel, name)
        if not (out / "trial.json").exists():
            with tempfile.TemporaryDirectory(dir=scratch) as tmp:
                work = Path(tmp)
                try:
                    run_guest(image, runtime, work, mode, panel)
                    check(work, panel, cohort.RELEASE, key, mode)
                    files = RAW if mode == "measure" else ("profiles.tar.gz", "serial.txt", "trial.json")
                    for file in files:
                        put(out / file, (work / file).read_bytes())
                except Exception:
                    path = work / "serial.txt"
                    if path.exists():
                        log = dest / "failures/setup" / panel / (name+"-"+digest(path)[:16]+".txt")
                        if not log.exists():
                            put(log, path.read_bytes())
                    raise
        check(out, panel, cohort.RELEASE, key, mode)
        if mode == "profile":
            profile(out, panel)
        print(panel, name, "verified", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(execute, labels(panel)))


def main(cohort=design):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("runtime", type=Path)
    cli.add_argument("--dest", type=Path, default=cohort.DATA)
    cli.add_argument("--images", type=Path, required=True)
    cli.add_argument("--panel", default="standard", choices=PANELS)
    cli.add_argument("--scratch", type=Path)
    cli.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    cli.add_argument("--kunit", action="store_true")
    args = cli.parse_args()
    if args.kunit and args.panel != "standard":
        cli.error("register the KUnit inventory with the standard suite")
    collect(**vars(args), cohort=cohort)


if __name__ == "__main__":
    main()
