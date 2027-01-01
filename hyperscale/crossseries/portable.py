"""Run each new-series forecast on a sealed image before collecting its labels."""

import argparse
from fractions import Fraction
from pathlib import Path

from ..shadow import package, qualify, reader
from ..unseen.design import require
from ..unseen.model import TERMS, means
from ..unseen.records import PANELS, digest, put, read, write_or_verify
from . import study
from .design import CANDIDATES, DATA, HERE, RELEASE, TARGETS


def collapse(stock, learned, update=None):
    """Fold ensemble weights, exposure scaling and calibration into each slope."""
    require(learned["terms"] == list(TERMS), "wrong parameter ordering")
    rates = stock["rates"]["field"]
    out = {}
    for p, jobs in PANELS.items():
        counts = means(stock, p)
        fit = learned["panels"][p]
        require(fit["jobs"] == list(jobs) and len(fit["votes"]) == 32, "missing projections")
        active = [learned["options"][k][0] for k in fit["votes"]]
        doc = {"field_weight": [sum(active), len(active)], "half_width_pp": None, "jobs": {}}
        for j, job in enumerate(jobs):
            hits = stock["features"][p][job]
            slopes = {}
            for t, (term, events) in enumerate(TERMS.items()):
                channels = [Fraction(100*hits[h]*rates[term+"/"+h], stock["scale"])/counts[job]
                            for h in events]
                weight = sum(map(abs, channels))/Fraction(str(fit["scales"][j][t]))
                selected = Fraction()
                for k in fit["votes"]:
                    _, mode, _ = learned["options"][k]
                    if mode != "none":
                        beta = Fraction(str(fit["coefficients"][str(k)][j][t]))
                        selected += beta if mode == "edit" else beta*weight
                shift = 0 if update is None else Fraction(str(update[p]["slopes"][term]))
                slopes[term] = str(selected/len(active)+sum(channels)*shift)
            doc["jobs"][job] = slopes
        out[p] = doc
    return out


def assemble(dest, stage):
    require(stage in ("cold", "updated"), "unknown inference stage")
    update = stage == "updated"
    stock, fit = read(dest/"target-reference.json"), read(dest/"learner.json")
    lock = dest/("update-lock.json" if update else "cold-lock.json")
    sealed = read(dest/f"images-{RELEASE}.json")
    forecasts = read(dest/(stage+".json"))
    meta = package.parameters(stock, digest(lock), [])
    meta["prospective_stage"] = stage
    meta["residuals"] = collapse(stock, fit, read(lock)["update"] if update else None)
    data = {**reader.BASE, "models": {stage: meta}, "images": {}}
    max_error = 0.
    for name, recipe in (TARGETS if update else CANDIDATES).items():
        key = sealed["images"][name]
        record = read(dest/"builds"/RELEASE/(name+".json"))
        require(record["components"] == list(recipe) and record["binary"]["image"] == key
                and key not in data["images"], "unrecognized build")
        panels = {}
        for p, jobs in PANELS.items():
            estimate = reader.projection(meta, p, recipe)
            expected = forecasts[p][name]
            errors = [abs(estimate["jobs_pct"][j]-expected["job_pct"][stage][j]) for j in jobs]
            errors.append(abs(estimate["change_pct"]-expected["suite_pct"][stage]))
            require(max(errors) <= 1e-8, "portable estimate disagrees with forecast")
            max_error = max(max_error, max(errors))
            panels[p] = reader.signature(estimate)
        data["images"][key] = {"name": name, "release": RELEASE, "components": list(recipe),
                               "model": stage, "verified_panels": panels}
    return data, max_error


def exercise(data, bundle, identifier, images):
    """Use actual images at registration. Replay without requiring the artifact checkout."""
    result = reader.self_test(data)
    require(qualify.invoke(bundle, "--self-test") == (0, {**result, "bundle_id": identifier}),
            "prospective reader self-test failed")
    answers = {}
    for key, entry in data["images"].items():
        for panel in entry["verified_panels"]:
            arguments = ["--panel", panel, "--jobs"]
            for research in (False, True):
                code = 0 if research else 3
                response = reader.request(data, key, panel, research, details=True)
                require(response["status"] == ("research_only" if research else "abstain")
                        and (research or (response["reason"] == "prospective_research_only"
                                          and "change_pct" not in response)), "unexpected authorization")
                response["bundle_id"] = identifier
                if images is not None:
                    flags = ["--research"] if research else []
                    actual = qualify.invoke(bundle, "--image", images/entry["name"], *arguments, *flags)
                    require(actual == (code, response), "CLI forecast differs")
                name = "/".join((entry["name"], panel, "research" if research else "default"))
                answers[name] = reader.checksum(reader.encode(response))
    case = next(iter(data["images"].values()))["name"]
    if images is not None:
        code, unknown = qualify.invoke(bundle, "--image", images/"reference", "--research")
        require(code == 3 and unknown["reason"] == "unknown_image", "reference admitted")
        code, disabled = qualify.invoke(bundle, "--image", images/case, "--research", disable=True)
        require(code == 3 and disabled["reason"] == "operator_disabled", "withdrawal failed")
    return {**result, "answers": answers, "reference": "unknown_image", "stop": "operator_disabled"}


def build(dest, stage, images=None, verify=True):
    if not verify:
        require(images is not None, "registration needs restored boot images")
        state = study.locked(dest)
        if stage == "cold":
            require(not (dest/"trials").exists(), "cannot record cold run after calibration")
        else:
            study.no_targets(dest)
            study.adapt(dest, state, True)
        require(all(reader.identity(images/k) == key for k, key in state[0].items()),
                "different restored image")
    data, error = assemble(dest, stage)
    raw, token = package.package(data)
    bundle = dest/(stage+".pyz")
    if not verify and not bundle.exists():
        put(bundle, raw)
    require(bundle.read_bytes() == raw, "different portable archive")
    result = exercise(data, bundle.resolve(), token, images.resolve() if images else None)
    receipt = {**result, "stage": stage, "lock": data["models"][stage]["lock_sha256"],
               "bundle_id": token, "sha256": digest(bundle), "bytes": len(raw),
               "max_abs_difference_pp": error,
               "implementation": {p.name: digest(p) for p in (HERE/"READER.md", Path(__file__),
                                  Path(reader.__file__), Path(package.__file__), Path(qualify.__file__))}}
    write_or_verify(dest/(stage+"-reader.json"), receipt, verify)
    print("Prospective reader", stage, receipt["image_panels"], "forecasts,",
          receipt["job_estimates"], "jobs, max difference", error, "points", flush=True)
    return {k: v for k, v in receipt.items() if k != "answers"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("cold", "updated"))
    parser.add_argument("--images", type=Path)
    parser.add_argument("--dest", type=Path, default=DATA)
    parser.add_argument("--verify", action="store_true")
    build(**vars(parser.parse_args()))
