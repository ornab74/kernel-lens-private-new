"""Compile a compact, pre-evaluation model from the shared correction coefficients."""

import argparse
from fractions import Fraction
from pathlib import Path

from ..crossseries import portable as previous
from ..shadow import package, qualify, reader
from ..unseen.design import DATA as ORIGINAL, require
from ..unseen.records import digest, put, read, write_or_verify
from . import learn, study
from .design import DATA, HERE, JOBS, PANEL, RELEASE, TARGETS


def project(stock, fit, target, token):
    names = fit["channels"]
    votes = fit["selection"]["transfer"]["votes"]
    require(names == list(learn.CHANNELS) and len(votes) == 32, "invalid workload terms")
    coefficients = fit["coefficients"]
    mean = [sum(Fraction(str(coefficients[i][k])) for i in votes)/len(votes)
            for k in range(2*len(names))]
    slopes, jobs = {}, {}
    for j in JOBS:
        b = sum(sample[j] for sample in target["samples"])
        hits = target["features"][j]
        jobs[j] = {"count": [b, 3], "features": hits}
        effect = {}
        for k, label in enumerate(names):
            term, event = label.split("/")
            u = Fraction(hits[event]*300, b)/Fraction(str(fit["scale"][k]))
            shift = u*mean[k]+u/(1+u)*mean[k+len(names)]
            effect[term] = effect.get(term, 0)+shift
        slopes[j] = {term: str(x) for term, x in effect.items()}
    adjustment = {"field_weight": [sum(fit["options"][i][0] for i in votes), len(votes)],
                  "half_width_pp": None, "jobs": slopes}
    return {"jobs": {PANEL: jobs}, "rates": stock["rates"]["field"],
            "multipliers": dict.fromkeys(names, 1), "scale": stock["scale"], "unit": 1,
            "residuals": {PANEL: adjustment}, "lock_sha256": token, "failed_checks": [],
            "prospective_stage": PANEL}


def build(dest, images=None, verify=True):
    keys, _, target = study.setup(dest)
    require(read(dest/"lock.json") == study.lock(dest) and target == read(dest/"setup.json"),
            "unverified forecast inputs")
    if images is not None:
        require(all(reader.identity(images/k) == v for k, v in keys.items()), "different boot image")
    if not verify:
        require(images is not None and not (dest/"trials").exists() and
                not any(study.path(dest, row).exists() for row in study.guests.subjects("quality")),
                "prospective packaging requires restored, unmeasured changes")
    model = project(read(ORIGINAL/"model.json"), read(dest/"learner.json"), target,
                    digest(dest/"lock.json"))
    data = {**reader.BASE, "models": {PANEL: model}, "images": {}}
    peak = 0.
    forecasts = read(dest/"forecasts.json")["forecasts"]
    for name, recipe in TARGETS.items():
        estimate = reader.projection(model, PANEL, recipe)
        row = forecasts[name]
        peak = max(peak, abs(estimate["change_pct"]-row["suite_pct"]["transfer"]),
                   *(abs(estimate["jobs_pct"][j]-row["job_pct"]["transfer"][j]) for j in JOBS))
        data["images"][keys[name]] = {"name": name, "model": PANEL, "release": RELEASE,
                                      "components": list(recipe), "verified_panels":
                                      {PANEL: reader.signature(estimate)}}
    require(peak <= 1e-8, "portable forecasts differ")
    raw, token = package.package(data)
    bundle = dest/"workloads.pyz"
    if not verify and not bundle.exists():
        put(bundle, raw)
    require(bundle.read_bytes() == raw, "different workload reader")
    answers = previous.exercise(data, bundle.resolve(), token, images.resolve() if images else None)
    require(answers["job_estimates"] == 96 and answers["images"] == 12,
            "incomplete workload reader")
    implementation = (HERE/"READER.md", Path(__file__), Path(previous.__file__),
                      Path(reader.__file__), Path(package.__file__), Path(qualify.__file__))
    result = {**answers, "sha256": digest(bundle), "lock": model["lock_sha256"],
              "max_abs_difference_pp": peak, "bundle_id": token, "implementation":
              {str(p.relative_to(HERE.parent)): digest(p) for p in implementation}}
    write_or_verify(dest/"workloads-reader.json", result, verify)
    print("Verified twelve workload forecasts and 96 job estimates", peak, flush=True)
    return {k: v for k, v in result.items() if k != "answers"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path)
    parser.add_argument("--dest", type=Path, default=DATA)
    parser.add_argument("--verify", action="store_true")
    build(**vars(parser.parse_args()))
