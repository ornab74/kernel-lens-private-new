"""Exercise the released reader and monitor on 16 fresh, independent pairs."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from ..forward import design as forward
from ..transport import design as transport
from ..unseen import collect, design
from ..unseen.design import fingerprint, require
from ..unseen.records import (PANELS, digest, inspect_pack, parse, path_for, put, read, tag,
                              unpack, write_or_verify)
from . import monitor, qualify, reader


HERE = Path(__file__).resolve().parent
ROOT = HERE/"exercise"
SUBJECTS = {"6.12.123": "stock-sf", "6.12.122": "digits-bv",
            "6.12.100": "pair-sfv", "6.12.124": "mib-sbv"}
COHORTS = {**dict.fromkeys(design.RELEASES, design.DATA), transport.RELEASE: transport.DATA,
           forward.RELEASE: forward.DATA}


def pairs():
    for version, key in SUBJECTS.items():
        for index, panel in enumerate(PANELS):
            subjects = sorted(("reference", key), key=lambda k: fingerprint([version, panel, k]))
            yield [dict(release=version, panel=panel, build=name, cycle=1, block=index+1, slot=slot)
                   for slot, name in enumerate(subjects, 1)]


def registry(bundle, dest, images=None, *, freeze=False):
    """Cache the genuine CLI replies before measurement, replay them without a VM."""
    if freeze:
        require(images is not None and not (dest/"trials").exists(), "late or incomplete registration")
    data = monitor.verified_bundle(bundle)
    token = read(bundle.with_suffix(".json"))["bundle_id"]
    cases = {}
    for release, name in SUBJECTS.items():
        folder = COHORTS[release]
        sealed = read(folder/f"images-{release}.json")
        for k in ("reference", name):
            path = Path("builds")/release/(k+".json")
            if freeze and not (dest/path).exists():
                put(dest/path, (folder/path).read_bytes())
            require(digest(dest/path) == sealed["records"][k] == digest(folder/path)
                    and read(dest/path)["binary"]["image"] == sealed["images"][k], "wrong subject")
            if images is not None:
                require(reader.identity(images/release/k) == sealed["images"][k], "wrong restored image")
        key = sealed["images"][name]
        for panel in PANELS:
            replies = {}
            for research in (False, True):
                response = reader.request(data, key, panel, research=research)
                require(response["status"] in ("research_only", "lab_shadow") or
                        response.get("reason") == "missed_study_targets", "outside exercise scope")
                expected = 3 if response["status"] == "abstain" else 0
                response["bundle_id"] = token
                if freeze:
                    flags = ["--research"] if research else []
                    code, actual = qualify.invoke(bundle, "--image", images/release/name,
                                                  "--panel", panel, *flags)
                    require((code, actual) == (expected, response), "reader CLI disagreement")
                replies["research" if research else "default"] = {"exit": expected, "response": response}
            cases[release+"/"+panel] = replies
    lock = {"reader": digest(bundle), "assignments": list(pairs()), "cases": cases,
            "implementation": {file: digest(HERE/file) for file in
                               ("DRILL.md", "monitor.py", "reader.py", "drill.py", "qualify.py")}}
    write_or_verify(dest/"lock.json", lock, not freeze)
    print("Verified", len(cases), "registered requests and both response modes", flush=True)
    return lock, data


def run(bundle, dest, images, runtimes, scratch, workers):
    registry(bundle, dest, images)
    for p, runtime in runtimes.items():
        require(runtime is not None, "specify all four runtimes")
        collect.preflight(runtime, p)

    def execute(rows):
        v, p = rows[0]["release"], rows[0]["panel"]
        collect.run_schedule(rows, runtimes[p], p, v, images/v, dest, scratch, min(2, workers))

    with ThreadPoolExecutor(max_workers=max(1, workers//2)) as pool:
        list(pool.map(execute, pairs()))


def monitor_cli(bundle, image, panel, ref, new, expected):
    command = [sys.executable, "-B", "-m", "hyperscale.shadow.monitor", bundle, "--image", image,
               "--panel", panel, "--reference", ref, "--candidate", new]
    proc = subprocess.run(command, stdout=subprocess.PIPE, timeout=60)
    require(proc.returncode == (3 if expected["alerts"] else 0) and parse(proc.stdout) == expected,
            "monitor CLI disagrees")


def results(bundle, dest, images, verify):
    require(verify or images is not None, "exercise the CLI on restored images first")
    lock, data = registry(bundle, dest, images)
    forbidden = monitor.reserved()
    for root in set(COHORTS.values()):
        forbidden.update(read(root/"trial-hashes.json"))
    require({p for p in (dest/"trials").rglob("*.json.gz")} ==
            {path_for(dest, row) for rows in pairs() for row in rows}, "incomplete exercise")
    hashes, observations = {}, {}
    for rows in pairs():
        v, panel = rows[0]["release"], rows[0]["panel"]
        name = SUBJECTS[v]
        key = v+"/"+panel
        totals = {}
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for row in rows:
                k = row["build"]
                packet = path_for(dest, row)
                content = packet.read_bytes()
                image_hash = read(dest/"builds"/v/(k+".json"))["binary"]["image"]
                token = tag(inspect_pack(content, row, image_hash))
                require(token not in forbidden and token not in hashes, "unfresh measurement")
                hashes[token] = digest(packet)
                (folder/k).mkdir()
                for file, raw in unpack(content, row).items():
                    (folder/k/file).write_bytes(raw)
                with (folder/k/"counters.csv").open() as stream:
                    totals[k] = sum(int(r[1]) for r in list(csv.reader(stream))[1:])
            pinned = lock["cases"][key]["research"]["response"]
            ref, new = folder/"reference", folder/name
            doc = monitor.compare(data, lock["reader"], pinned["image_sha256"], panel, ref, new)
            if not verify:
                monitor_cli(bundle, images/v/name, panel, ref, new, doc)
            actual = 100*(totals[name]/totals["reference"]-1)
            require(not doc["overlaps_evaluation"] and abs(actual-doc["measured_pct"]) < 1e-9
                    and doc["forecast_pct"] == pinned["change_pct"]
                    and abs(abs(actual-pinned["change_pct"])-doc["error_pp"]) < 1e-9
                    and bool(pinned["failed_checks"]) == ("study_targets_missed" in doc["alerts"]),
                    "wrong monitor response")
            observations[key] = doc
    failed = {str(p.relative_to(dest)): digest(p) for p in (dest/"failures").rglob("*") if p.is_file()}
    checks = Counter(i for d in observations.values() for i in d["alerts"])
    report = {"lock": digest(dest/"lock.json"), "guest_records": hashes, "requests": observations,
              "failed_attempts": failed, "alerts": dict(checks),
              "operational_checks_passed": not failed, "production_authorized": False}
    write_or_verify(dest/"results.json", report, verify)
    print("Checked", len(hashes), "fresh records and", len(observations), "decisions", dict(checks))
    require(not failed, "recorded failed attempts require review")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("freeze", "collect", "score", "verify"))
    cli.add_argument("--bundle", type=Path, default=HERE/"lens.pyz")
    cli.add_argument("--dest", type=Path, default=ROOT)
    cli.add_argument("--images", type=Path)
    cli.add_argument("--scratch", type=Path)
    cli.add_argument("--workers", type=int, choices=(1, 2, 4), default=4)
    for p in PANELS:
        cli.add_argument("--"+p, type=Path)
    args = cli.parse_args()
    if args.stage != "verify" and args.images is None:
        cli.error("specify --images")
    roots = args.bundle.resolve(), args.dest.resolve(), args.images.absolute() if args.images else None
    if args.stage == "freeze":
        registry(*roots, freeze=True)
    elif args.stage == "collect":
        run(*roots, {p: getattr(args, p) for p in PANELS}, args.scratch, args.workers)
    else:
        results(*roots, args.stage == "verify")
