"""Create a deterministic offline reader only after replaying the evidence."""

import argparse
from io import BytesIO
from pathlib import Path
import subprocess
import sys
import zipfile

from . import reader
from ..forward import design as forward
from ..unseen.design import DATA, RELEASES, require
from ..unseen.records import PANELS, digest, put, read, write_or_verify
from ..transport.design import DATA as SECOND, RELEASE


def parameters(raw, lock_hash, failures, learned=None, band=None):
    rates = raw["rates"]["field"]
    multipliers = dict.fromkeys(rates, 1)
    units = 1
    local = {}
    if learned:
        units = learned["quantization"]
        channels = learned["channels"]
        require(set(channels) == set(rates), "different correction terms")
        multipliers = dict(zip(channels, learned["common"], strict=True))
        local = {k: dict(zip(channels, row, strict=True)) for k, row in
                 zip(learned["jobs"], learned["by_job"], strict=True)}
        require(set(local) == set(PANELS["standard"]), "unrecognized job corrections")
    jobs = {}
    for panel, labels in PANELS.items():
        pooled = raw["counts"][panel]["base"]
        jobs[panel] = {name: {"count": [pooled["sums"][name], pooled["n"]],
                              "features": raw["features"][panel][name]} for name in labels}
        if panel == "standard":
            for name, values in local.items():
                jobs[panel][name]["multipliers"] = values
    return {"lock_sha256": lock_hash, "failed_checks": sorted(failures), "jobs": jobs,
            "unit": units, "multipliers": multipliers, "rates": rates, "scale": raw["scale"],
            "historical_width_pp": band}


def include(bundle, dest, release, key, predictor):
    """Presence of measured cells determines scope. Outcomes never serve as model inputs."""
    forecasts = read(dest/"forecasts.json")
    selected = {p: set() for p in PANELS}
    for r in read(dest/"pairs.json"):
        if r.get("release", release) == release:
            selected[r["panel"]].add(r["build"])
    sealed = read(dest/("images-"+release+".json"))
    for name, token in sealed["images"].items():
        if name == "reference":
            continue
        require(token not in bundle["images"] and name in selected["standard"],
                "unverified or repeated identity")
        build = read(dest/"builds"/release/(name+".json"))
        require(build["binary"]["image"] == token, "different image")
        entry = {"release": release, "model": key, "name": name,
                 "components": build["components"], "verified_panels": {}}
        for panel, names in selected.items():
            if name in names:
                record = forecasts[panel][name]
                value = [record["suite_pct"][predictor], record["job_pct"][predictor]]
                entry["verified_panels"][panel] = reader.checksum(reader.encode(value))
        bundle["images"][token] = entry


def residuals(learned):
    """Store decimal slopes losslessly in a dependency-free representation."""
    terms = learned["terms"]
    params = {}
    for panel, jobs in PANELS.items():
        doc = learned["panels"][panel]
        require(doc["jobs"] == list(jobs), "different residual job inventory")
        model = doc["models"]["ensemble"]
        n = len(model["votes"])
        require(n == 8 and 0 <= model["field_votes"] <= n, "missing residual votes")
        matrix = model["correction_pct"]
        require(len(matrix) == len(terms) and all(len(x) == len(jobs) for x in matrix),
                "different correction matrix")
        params[panel] = {"field_weight": [model["field_votes"], n],
                         "half_width_pp": doc["band"]["half_width_pp"],
                         "jobs": {j: {term: str(row[i]) for term, row in zip(terms, matrix, strict=True)}
                                  for i, j in enumerate(jobs)}}
    return params


def assemble(first=DATA, second=SECOND, third=forward.DATA):
    from ..unseen import audit, uncertainty
    from ..transport import audit as audit_transfer
    from ..forward import audit as audit_forward
    from ..forward.study import score
    # The last study replays every record of both previous studies.
    latest = score(third, first, second, True)
    report = read(second/"results.json")
    audit.run(first, True)
    audit_transfer.run(second, first, True)
    audit_forward.run(third, first, second, True)
    bands = uncertainty.lock(first, True)
    uncertainty.evaluate(first, bands, True)
    baseline = read(first/"results.json")
    failures = [k for k, ok in baseline["checks"].items() if not ok]
    missed_transfer = [k for k, ok in report["checks"].items() if not ok]
    missed_forward = [k for k, ok in latest["checks"].items() if not ok]
    forward_model = parameters(read(third/"target-reference.json"), digest(third/"lock.json"),
                               missed_forward)
    forward_model["residuals"] = residuals(read(third/"corrections.json"))
    data = {**reader.BASE, "images": {}, "models": {
        "ensemble": forward_model,
        "field": parameters(read(first/"model.json"), digest(first/"lock.json"), failures,
                            band=bands["half_widths_pp"]["90"]),
        "updated": parameters(read(second/"target-reference.json"), digest(second/"lock.json"),
                              missed_transfer, read(second/"update.json"))}}
    for release in RELEASES:
        include(data, first, release, "field", "field")
    include(data, second, RELEASE, "updated", "updated")
    include(data, third, forward.RELEASE, "ensemble", "ensemble")
    tests = reader.self_test(data)
    require((tests["images"], tests["image_panels"], tests["job_estimates"]) == (116, 188, 4396),
            "incomplete release scope")
    return data


def package(data):
    """Deterministic ZIP_STORED bundle with fixed permissions and timestamps."""
    payload = reader.encode(data)
    token = reader.checksum(payload)
    require(len(payload) <= reader.MAX_DATA, "model exceeds reader limit")
    code = Path(reader.__file__).read_bytes()
    placeholder = b"EXPECTED = None"
    require(code.count(placeholder) == 1, "ambiguous model digest")
    code = code.replace(placeholder, f'EXPECTED = "{token}"'.encode())
    out = BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, content in (("__main__.py", code), ("model.json", payload)):
            item = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, content)
    return out.getvalue(), token


def release(out, first=DATA, second=SECOND, third=forward.DATA, verify=False):
    data = assemble(first, second, third)
    raw, token = package(data)
    require(raw == package(data)[0], "nondeterministic archive")
    if verify or out.exists():
        require(out.read_bytes() == raw, "archive differs")
    else:
        put(out, raw)
    test = {**reader.self_test(data), "bundle_id": token}
    result = subprocess.check_output([sys.executable, "-I", "-S", out, "--self-test"])
    require(result == reader.encode(test), "standalone replay differs")
    manifest = {**test, "bytes": len(raw), "sha256": reader.checksum(raw),
                "reader_sha256": digest(Path(reader.__file__)),
                "locks": {k: m["lock_sha256"] for k, m in data["models"].items()},
                "failed_checks": {k: m["failed_checks"] for k, m in data["models"].items()}}
    write_or_verify(out.with_suffix(".json"), manifest, verify)
    print("Verified reader", manifest["sha256"], "bytes", len(raw))
    return manifest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--first", type=Path, default=DATA)
    cli.add_argument("--second", type=Path, default=SECOND)
    cli.add_argument("--third", type=Path, default=forward.DATA)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if args.out.suffix != ".pyz":
        cli.error("output must end in .pyz")
    release(**vars(args))
