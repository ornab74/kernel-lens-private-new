"""Reproduce the workload studies, offline reader and post-release checks."""

import argparse
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import subprocess
import tarfile
from tempfile import TemporaryDirectory

import restore

from . import recovery as checkpoints
from .crossseries import audit as new_audit, design as crossseries, portable, study as new_study
from .decisions import figures, study as decisions, synthesis, view
from .forward import design as forward
from .measurement import line_endings, markers, replay as measured
from .repeatability import study as repeats
from .shadow import drill, package
from .signatures import verify as upstream
from .transport import design as transport
from .unseen import build, design as first, images, protocol, quality, retain, runtime
from .unseen.design import DATA, LAB, fingerprint, require
from .unseen.model import TRAIN
from .unseen.records import LIMIT, PANELS, digest, path_for, read, unpack, write_or_verify
from .unseen.scoring import rounded
from .workloads import design as workloads, portable as work_reader, study as applications


ROOT = Path(__file__).resolve().parent
BUNDLE = ROOT/"shadow/lens.pyz"
RECEIPT = ROOT/"release.json"
SUBJECTS = {**dict.fromkeys(first.RELEASES), transport.RELEASE: transport,
            forward.RELEASE: forward, crossseries.RELEASE: crossseries,
            workloads.RELEASE: workloads}


def runtime_receipts():
    manifests = {}
    folder = DATA/"runtimes"
    for role in runtime.ROLES:
        receipt = read(folder/(role+".json"))
        prefix = "" if role == "standard" else role+"-"
        files = read(LAB/"config"/(prefix+"runtime.json"))
        if role == "audit":
            params = {**read(LAB/"config/manifest.json"), **read(folder/"audit-overlay.json")}
            raw = (json.dumps(params, indent=1, sort_keys=True)+"\n").encode()
        else:
            raw = (LAB/"config"/(prefix+"manifest.json")).read_bytes()
        require(sha256(raw).hexdigest() == files["manifest.json"]
                and len(json.loads(raw)) == receipt["manifest_entries"]
                and files == {k: v["sha256"] for k, v in receipt["files"].items()}
                and receipt["role"] == role, "runtime receipt differs for "+role)
        require(receipt["builder"] == {k: digest(LAB/"tools"/k) for k in
                                       ("guest.py", "counter.c", "appuser.py", "pguser.py")}
                and receipt["package_manifests"] ==
                {k: digest(LAB/"config"/(v+".json")) for k, v in runtime.PACKAGES.items()},
                "different runtime inputs")
        manifests[role] = receipt["manifest_entries"]
    return manifests


def objects(release):
    """Reconcile the initial build, the incremental return and the storage graph."""
    cohort = SUBJECTS[release]
    root = cohort.DATA if cohort else DATA
    options = cohort.PARAMETERS if cohort else {}
    keys = protocol.seal(root, release, True, **options)
    folder = root/"builds"/release
    reference = read(folder/"reference.json")
    stock = read(root/f"return-to-stock-{release}.json")
    initial = {**reference["modules"], "arch/x86/boot/bzImage": keys["reference"],
               "vmlinux": reference["debug_elf"]}
    require(stock["release"] == release and not stock["differences"]
            and stock["last"] == list(keys)[-1] and stock["after_return"] == initial
            and stock["first_record"] == digest(folder/"reference.json")
            and stock["last_record"] == digest(folder/(stock["last"]+".json")),
            "reference rebuild differs")
    index = read(root/f"deltas-{release}.json")
    require(index.keys() == keys.keys(), "image storage incomplete")
    sizes, hashes = [], set()
    for name, key in keys.items():
        record = read(folder/(name+".json"))
        parent = keys["reference"] if cohort and name != "reference" else images.BASE_HASH
        item = index[name]
        require(item["image"] == key and item.get("parent", images.BASE_HASH) == parent
                and item["bytes"] > 0 and record["modules"].keys() == reference["modules"].keys(),
                "published build mismatch")
        sizes.append(record["binary"]["image_bytes"])
        hashes.add(record["binary"]["text"])
    require(len(hashes) == len(keys), "repeated code")
    return {"images": len(keys), "boot_bytes": sum(sizes), "source": reference["source"],
            "delta_bytes": sum(r["bytes"] for r in index.values()),
            "modules_per_image": len(reference["modules"]), "return_checks": len(initial)}


def check_edits(release, archive, root, keys):
    """Independently bind every logged source edit to the signed tar stream."""
    wanted = {f"linux-{release}/{name}": name for name in set(first.FILES.values())}
    originals = {}
    with tarfile.open(archive, "r|xz") as stream:
        for entry in stream:
            if entry.name not in wanted:
                continue
            name = wanted[entry.name]
            require(entry.isfile() and 0 < entry.size < 8*1024**2 and name not in originals,
                    "unexpected source member")
            originals[name] = stream.extractfile(entry).read()
    require(originals.keys() == set(wanted.values()), "missing source for patch")
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work/"tmp").mkdir()
        edits = build.stage(originals, work)
    hashes = {k: sha256(v).hexdigest() for k, v in originals.items()}
    for name in keys:
        doc = read(root/"builds"/release/(name+".json"))
        changes = {first.FILES[k]: sha256(edits[k]).hexdigest() for k in doc["components"]}
        require(doc["originals"] == hashes and changes == doc["changed"]
                and len(changes) == len(doc["components"]), "signed source and build record disagree")


def census():
    """Separate images, executable sections and edit combinations across all releases."""
    historical = {read(p)["text"] for p in (LAB/"builds").glob("*/build.json")}
    seen = {frozenset(z) for z in TRAIN.values()}
    added = {"original_training": len(seen)}
    code, ids, known_references = set(), set(), []
    modules = changed = 0
    for v, cohort in SUBJECTS.items():
        size = len(seen)
        root = cohort.DATA if cohort else DATA
        names = cohort.ALL if cohort else first.ALL
        for name in names:
            doc = read(root/"builds"/v/(name+".json"))
            item = doc["binary"]
            require(item["image"] not in ids and item["text"] not in code,
                    "repeated image or executable section across releases")
            if name != "reference":
                changed += 1
                require(item["text"] not in historical, "changed image repeats historical code")
            elif item["text"] in historical:
                known_references.append(v)
            code.add(item["text"])
            ids.add(item["image"])
            seen.add(frozenset(doc["components"]))
            modules += len(doc["modules"])
        added[v] = len(seen)-size
    expected = {frozenset(z) for z in forward.grid().values()}
    require(seen == expected and len(seen) == 96 and len(ids) == 147 and changed == 141,
            "unexpected population of edits")
    return {"unique_boot_images": len(ids), "unique_executable_sections": len(code),
            "changed_images": changed, "module_records": modules, "distinct_recipes": len(seen),
            "first_occurrences_in_study_order": added,
            "reference_code_seen_in_history": known_references}


def archive(store, ref):
    """Stream a trusted, already fetched artifacts revision without a worktree."""
    def git(*args):
        return subprocess.check_output(["git", "-C", store, *args])

    commit = git("rev-parse", "--verify", "--end-of-options", ref+"^{commit}").decode().strip()
    blob = lambda path: git("show", commit+":"+path)
    raw = blob("manifest.json")
    signatures = {}
    with TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        files = restore.verify_manifest(raw, work)
        for release, cohort in SUBJECTS.items():
            root = cohort.DATA if cohort else DATA
            name = f"linux-{release}.tar.xz"
            index = read(root/f"deltas-{release}.json")
            path = ("kernel-lab/" if release == "6.12.123" else "downloads/linux-field/")+name
            require(files[path]["sha256"] == objects(release)["source"], "wrong source archive")
            with TemporaryDirectory(dir=work) as directory:
                source = Path(directory)/name
                restore.unpack(files[path], source, blob)
                signatures[release] = upstream.verify(release, source)
                check_edits(release, source, root, index)
            for key, doc in index.items():
                path = f"downloads/linux-field/{release}/{key}.bsdiff"
                item = files[path]
                require(item["size"] == doc["bytes"] and item["sha256"] == doc["delta"]
                        and item["group"] == "field-"+release, "different remote image")
                restore.unpack(item, restore.checked_path(work, path), blob)
            with redirect_stdout(StringIO()), TemporaryDirectory(dir=work) as output:
                images.process("restore", work/"downloads/linux-field"/release, Path(output), release,
                               dest=root, recipes=cohort.ALL if cohort else first.ALL,
                               linked=bool(cohort))
            print("Verified signature, source edits and reconstructed", len(index), "images for", release,
                  flush=True)
    return {"commit": commit, "manifest_sha256": sha256(raw).hexdigest()}, signatures


def check_anchor(anchor):
    require(set(anchor) == {"commit", "manifest_sha256"}
            and re.fullmatch("[0-9a-f]{40}", anchor["commit"])
            and re.fullmatch("[0-9a-f]{64}", anchor["manifest_sha256"]),
            "invalid artifact anchor")


def attempts(root, rows, checks=()):
    """Count rejected guests separately. Match each log to a genuine scheduled slot."""
    slots = {(r["release"], r["panel"], path_for(root, r).name): r for r in rows}
    slots.update({(r["release"], r["mode"], quality.location(root, r).name): r for r in checks})
    rejected = {}
    for log in sorted((root/"failures").rglob("*")):
        if not log.is_file():
            continue
        require(log.stat().st_size < LIMIT, "oversize failed attempt")
        folder = log.relative_to(root/"failures")
        require(len(folder.parts) == 3, "wrong failure path")
        if folder.parts[0] == "setup":
            token = digest(log)
            require(root in (transport.DATA, forward.DATA) and folder.parts[1] in PANELS
                    and re.fullmatch(r"(stock-[123]|profile)-"+token[:16]+r"\.txt", log.name),
                    "unregistered setup failure")
            rejected[str(log.relative_to(root))] = token
            continue
        name, _, token = log.name.rpartition(".")
        assignment = slots.get((*folder.parts[:2], name))
        require(assignment is not None, "unregistered failed attempt")
        serial = unpack(log.read_bytes(), assignment, ("serial.txt",))["serial.txt"]
        key = sha256(serial).hexdigest()
        require(key[:16] == token, "changed failed serial")
        rejected[str(log.relative_to(root))] = key
    retain.verify(root)
    captured = set()
    for path in sorted((root/"diagnostics").glob("*.json")):
        doc = read(path)
        require(rejected.get(doc["rejection"]) == doc["serial_sha256"],
                "unregistered diagnostic")
        captured.add(doc["rejection"])
    return {"rejected": len(rejected), "counter_streams_retained": len(captured),
            "serial_sha256": rejected}


def recovery(root):
    """A public checkpoint preceded the first retry. All 19 digests must still agree."""
    prior = read(root/"pre-retry-6.12.123-applications.json")
    scheduled = first.schedule("6.12.123", "applications")
    preserved = {str(path_for(root, r).relative_to(root)) for r in scheduled
                 if r["block"] <= 5 and (r["block"], r["slot"]) != (4, 4)}
    require(set(prior) == preserved and len(prior) == 19
            and all(digest(root/name) == key for name, key in prior.items()),
            "a pre-retry record changed")
    return len(prior)


def attempt_history():
    history = {}
    for name, (root, _) in retain.STUDIES.items():
        if name == "drill":
            history[name] = attempts(root, (row for pair in drill.pairs() for row in pair))
        else:
            cohort = {"unseen": first, "transport": transport, "forward": forward}[name]
            releases = first.RELEASES if cohort is first else (cohort.RELEASE,)
            rows = (r for v in releases for p in PANELS
                    for r in (first.schedule(v, p) if cohort is first else cohort.schedule(p)))
            checks = (r for v in releases for r in quality.assignments(v, cohort.ALL))
            history[name] = attempts(root, rows, checks)
    history["unseen"]["pre_retry_records_verified"] = recovery(DATA)
    return history


def inventory():
    """Cover the published evidence and its implementation, excluding local caches."""
    selected = {ROOT/"release.py", ROOT/"field_response.py", ROOT.parent/"restore.py"}
    selected.update(p for p in (ROOT/"timeline.py", ROOT/"timeline.json", ROOT/"recovery.py")
                    if p.is_file())
    selected.update(p for p in (ROOT/"signatures").glob("*") if p.suffix in (".py", ".gpg", ".sign"))
    selected.update(ROOT.glob("test_field*.py"))
    for directory in ("unseen", "transport", "forward", "crossseries", "decisions", "shadow",
                      "measurement", "workloads", "repeatability"):
        root = ROOT/directory
        selected.update(root.glob("*.py"))
        for name in ("PLAN.md", "SYNTHESIS.md", "UNCERTAINTY.md", "DRILL.md", "FORWARD.md",
                     "METHODS.md", "READER.md", "RECONCILIATION.md",
                     "linux-6.12.100.config", "linux-6.14.11.config", "linux-6.13.12.config",
                     "config.sha256", "runtime.json", "MARKERS.md", "markers.c",
                     "explorer.html.in", "Workload-Evidence.html",
                     "lens.pyz", "lens.json", "timing.json"):
            if (root/name).exists():
                selected.add(root/name)
        for name in ("evidence", "results", "exercise"):
            selected.update(p for p in (root/name).rglob("*") if p.is_file()
                            and "__pycache__" not in p.parts)
    require(all(not p.is_symlink() for p in selected), "ambiguous evidence path")
    records = {str(p.relative_to(ROOT.parent)): digest(p) for p in selected}
    return {"files": len(records), "sha256": fingerprint(records)}


def timing(manifest):
    report = read(ROOT/"shadow/timing.json")
    stats = report["checks"]
    require(report["bundle_sha256"] == manifest["sha256"] and report["rounds"] >= 30
            and sum(report["scope_decisions"].values()) == manifest["image_panels"]
            and report["production_authorized"] is False and stats["repeat_identical"] is True
            and stats["wrong_suite"] == "unmeasured_combination"
            and stats["changed_image"] == "unknown_image" and stats["withdrawn"] == "operator_disabled"
            and stats["explicit_replay"] == "research_only", "incomplete reader qualification")
    for name, scale in (("projection_from_digest", manifest["image_panels"]),
                        ("cached_image_hash", 1), ("fresh_interpreter_with_cached_image", 1)):
        result = report[name]
        for t in ([result] if "observations" in result else result.values()):
            require(t["observations"] == scale*report["rounds"] and
                    0 < t["p50_ms"] <= t["p95_ms"] <= t["worst_ms"], "bad timing data")


def replay():
    # Reconstruct every upstream forecast and result before executing the bundle.
    manifest = package.release(BUNDLE, verify=True)
    timing(manifest)
    extra = new_study.score(crossseries.DATA, True)
    new_audit.run(crossseries.DATA, scores=True)
    extension = applications.score(workloads.DATA, True)
    prospective = {s: portable.build(crossseries.DATA, s) for s in ("cold", "updated")}
    prospective["workloads"] = work_reader.build(workloads.DATA)
    intervals = measured.run(True)
    repeated = repeats.score(repeats.ROOT)
    instrument = markers.score(markers.ROOT)
    normalized = line_endings.run()
    catalog = {v: objects(v) for v in SUBJECTS}
    for v, folder in drill.COHORTS.items():
        doc = rounded(decisions.process(folder, v))
        write_or_verify(ROOT/"decisions/results"/(v+".json"), doc, True)
    require(view.render(view.dataset()) == (ROOT/"decisions/Workload-Evidence.html").read_bytes(),
            "different explorer")
    figures.run(True)
    synthesis.run(True)
    drill.results(BUNDLE, drill.ROOT, None, True)
    slots = [r for p in PANELS for seq in
             [*(first.schedule(v, p) for v in first.RELEASES), transport.schedule(p),
              forward.schedule(p), crossseries.schedule(p)]
             for r in seq]
    totals = {"evaluation_guests": len(slots), "pairs": sum(r["build"] != "reference" for r in slots),
              "job_intervals": sum(len(PANELS[r["panel"]]) for r in slots),
              "quality_guests": sum(2*d["images"] for d in catalog.values()),
              "calibration_guests": len(first.calibration())+
                                    sum(len(crossseries.schedule(p, True)) for p in PANELS),
              "monitor_guests": 2*len(list(drill.pairs())),
              "setup_guests": sum(len(read(c.DATA/"lock.json")["stock_inputs"]) for c in
                                  (transport, forward))+
                              sum("name" in r for r in new_study.guests.subjects("setup"))}
    history = attempt_history()
    history["crossseries"] = {"rejected": len(extra["failed_attempts"]),
                              "files": extra["failed_attempts"]}
    history["workloads"] = {"rejected": len(extension["failed_attempts"]),
                            "files": extension["failed_attempts"]}
    for study in (first, transport, forward, crossseries, workloads):
        history[study.HERE.name]["checkpoints"] = checkpoints.verify(study.DATA)
    totals["archived_rejections"] = sum(doc["rejected"] for doc in history.values())
    require(intervals["counts"]["comparisons"] == totals["pairs"]
            and intervals["counts"]["intervals"] == totals["job_intervals"]+totals["evaluation_guests"],
            "interval and guest totals disagree")
    # The additional panel has a separate program manifest and population.
    # The historical stability study and its original units remain unchanged.
    new_slots = workloads.schedule()
    totals["evaluation_guests"] += len(new_slots)
    totals["pairs"] += sum(r["build"] != "reference" for r in new_slots)
    totals["job_intervals"] += len(workloads.JOBS)*len(new_slots)
    totals["setup_guests"] += sum("name" in r for r in applications.guests.subjects("setup"))
    totals["all_guests"] = sum(v for k, v in totals.items() if k.endswith("_guests"))
    require(totals["quality_guests"] == 294 and totals["all_guests"] == 1634 and
            totals["evaluation_guests"] == 1176 and totals["pairs"] == 902
            and totals["job_intervals"] == 25896, "unexpected release totals")
    missed = sorted(k for k, passed in extra["checks"].items() if not passed)
    return {"schema": 1, "scope": "Linux x86-64 QEMU TCG", "builds": catalog, "population": census(),
            "runtime_entries": runtime_receipts(), "counts": totals, "reader": manifest,
            "attempts": history, "inventory": inventory(), "cross_series_failed_checks": missed,
            "supplemental_boot_repetitions": repeated,
            "parallel_counter_diagnostic": instrument,
            "post_hoc_serial_reconciliation": normalized,
            "workload_failed_checks": sorted(k for k, v in extension["checks"].items() if not v),
            "userspace_review_flags": intervals["review_intervals"]+
                                      len(intervals["extended_workflows"]["review"]),
            "prospective_readers": prospective,
            "production_authorized": False}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("record", "verify", "gate"))
    cli.add_argument("--artifacts", help="also reconstruct all images from this local Git ref")
    cli.add_argument("--store", type=Path, default=ROOT.parent)
    args = cli.parse_args()
    if args.stage == "record" and not args.artifacts:
        cli.error("a release record requires archive verification")
    receipt = replay()
    if args.artifacts:
        receipt["artifacts"], receipt["upstream_signatures"] = archive(args.store, args.artifacts)
    else:
        saved = read(RECEIPT)
        receipt["artifacts"] = saved["artifacts"]
        receipt["upstream_signatures"] = {
            v: upstream.receipt(v, saved["upstream_signatures"][v]["signature_date"]) for v in SUBJECTS}
    check_anchor(receipt["artifacts"])
    write_or_verify(RECEIPT, receipt, args.stage != "record")
    print("Replay verified", receipt["counts"])
    print("Study targets missed", receipt["reader"]["failed_checks"])
    print("Cross-series targets missed", receipt["cross_series_failed_checks"])
    print("New workload targets missed", receipt["workload_failed_checks"])
    print("Production deployment remains disabled.")
    if args.stage == "gate" and (receipt["cross_series_failed_checks"] or receipt["workload_failed_checks"] or
                                 any(receipt["reader"]["failed_checks"].values())):
        raise SystemExit(2)
