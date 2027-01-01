"""Collect and independently replay application, profile and correctness guests."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from ..crossseries import guests as shared
from ..transport import reference as stock
from ..unseen import collect, protocol, quality
from ..unseen.design import LAB, fingerprint, require
from ..unseen.records import (RAW, digest, pack, path_for, put, read, reference, tag,
                              unpack, validate, write_or_verify)
from . import runtime
from .design import ALL, JOBS, PANEL, PARAMETERS, RELEASE, TARGETS, schedule


STAGES = ("setup", "evaluate", "quality")


def subjects(stage):
    require(stage in STAGES, "unknown guest stage")
    if stage == "setup":
        for _, name, mode in stock.labels(PANEL):
            yield dict(release=RELEASE, panel=PANEL, build="reference", name=name, mode=mode)
        yield from quality.assignments(RELEASE, ("reference",))
    elif stage == "quality":
        yield from quality.assignments(RELEASE, TARGETS)
    else:
        yield from schedule()


def inspect(folder, row, key, contract):
    mode = row.get("mode", "measure")
    require(row["build"] == "reference" or contract is not None, "missing stock contracts")
    if mode in ("audit", "kunit"):
        return shared.inspect(folder, "standard", key, mode, contract, release=RELEASE)
    trial = read(folder/"trial.json")
    ref = reference("standard")
    require(trial["schema"] == 1 and trial["image"] == key and trial["mode"] == mode
            and trial["cpus"] == 1 and trial["runtime"] == runtime.load()
            and trial.get("arch", "x86_64") == "x86_64" and "suite" not in trial
            and type(trial["host_elapsed_s"]) in (float, int) and trial["host_elapsed_s"] > 0
            and all(trial[k] == ref[k] for k in ("qemu", "firmware", "qemu_sha256")),
            "changed guest or measurement identity")
    files = shared.PROFILE if mode == "profile" else RAW
    require(trial["artifacts"] == {k: digest(folder/k) for k in files if k != "trial.json"},
            "changed workload evidence")
    log = (folder/"serial.txt").read_text()
    require([s for s in log.splitlines() if s.startswith("LENS BOOT ")] ==
            [f"LENS BOOT {RELEASE} 0"], "different release")
    parsed = validate(log, ["noop", *JOBS], mode, folder)
    require(all(trial[k] == v for k, v in parsed.items()), "different job results")
    runtime.answers(parsed["checks"])
    schema = parsed["checks"]["invariants"]
    require(re.fullmatch("[0-9a-f]{64}", schema) and
            (contract is None or schema == contract["invariants"]), "unexpected /proc schema")
    return trial


def item(dest, row, key, contract):
    loc = shared.path(dest, row)
    if "name" in row:
        return inspect(loc, row, key, contract), digest(loc/"trial.json")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name, data in unpack(loc.read_bytes(), row, quality.FILES if "mode" in row else RAW).items():
            (folder/name).write_bytes(data)
        return inspect(folder, row, key, contract), digest(loc)


def inputs(dest, key, seen):
    samples, schema, contracts, hashes = [], set(), {}, {}
    for row in subjects("setup"):
        trial, token = item(dest, row, key, None)
        identity = tag(trial)
        require(identity not in seen, "duplicate setup observation")
        seen.add(identity)
        loc = shared.path(dest, row)
        hashes[str(loc.relative_to(dest))] = {"sha256": token, "trial": identity}
        if row["mode"] == "kunit":
            contracts["kunit"] = {k: trial[k] for k in ("passed", "skipped", "suites")}
            continue
        schema.add(trial["checks"]["invariants"])
        if row["mode"] == "audit":
            contracts["audit"] = trial["audit"][0]["schema"]
        elif row["mode"] == "profile":
            features = stock.profile(loc, PANEL, jobs=JOBS)
        else:
            samples.append({j: trial["cases"][j]["kernel"] for j in JOBS})
    require(len(schema) == 1 and len(samples) == 3 and len(hashes) == 6,
            "inconsistent or incomplete setup")
    contracts["invariants"], = schema
    return {"features": features, "samples": samples, "contracts": contracts, "receipts": hashes}


def rejected(dest):
    return shared.failures(dest, population=subjects, stages=STAGES)


def run(stage, dest, images, standard, jobs, audit, scratch, workers, contract):
    keys = protocol.seal(dest, RELEASE, True, **PARAMETERS)
    require(all(digest(images/k) == v for k, v in keys.items()), "different input images")
    require(stage == "setup" or contract is not None, "missing setup")
    collect.preflight(standard, "standard")
    for folder, manifest in [(jobs, runtime.load()), (audit, read(LAB/"config/audit-runtime.json"))]:
        require(read(folder/"runtime.json") == manifest and
                all(digest(folder/k) == v for k, v in manifest.items()), "different runtime")

    def execute(row):
        mode, name = row.get("mode", "measure"), row["build"]
        loc = shared.path(dest, row)
        end = loc/"trial.json" if "name" in row else loc
        if not end.exists():
            with TemporaryDirectory(dir=scratch) as tmp:
                folder = Path(tmp)
                try:
                    if row.get("panel") == PANEL:
                        runtime.boot(images/name, jobs, folder, mode)
                    else:
                        collect.run_guest(images/name, audit, folder, mode, "standard",
                                          cpus=2 if mode == "audit" else 1)
                    inspect(folder, row, keys[name], contract)
                    if mode == "profile":
                        stock.profile(folder, PANEL, jobs=JOBS)
                    if "name" in row:
                        for f in shared.PROFILE if mode == "profile" else RAW:
                            put(loc/f, (folder/f).read_bytes())
                    else:
                        put(loc, pack(row, folder, quality.FILES if "mode" in row else RAW))
                except Exception:
                    recorded = {k: digest(folder/k) for k in set(shared.PROFILE) | set(RAW)
                                if (folder/k).is_file()}
                    where = dest/"failures"/(fingerprint(row)+"."+fingerprint(recorded))
                    if not where.exists():
                        write_or_verify(where/"row.json", row)
                        for k in recorded:
                            put(where/k, (folder/k).read_bytes())
                    raise
        trial, _ = item(dest, row, keys[name], contract)
        print("Verified", loc.relative_to(dest), flush=True)
        return tag(trial)

    rows = list(subjects(stage))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        tokens = list(pool.map(execute, rows))
    require(len(set(tokens)) == len(tokens) == len(rows), "repeated observation")
    print("Verified", stage, len(tokens), "distinct guests", flush=True)
