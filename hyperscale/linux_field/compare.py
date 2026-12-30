"""Identify two measured bzImages and propagate changes to a workload mix."""

import argparse
import json
from pathlib import Path
from statistics import median

from ..field_response import LinearField
from ..field_replay import ROLES, percent
from .extract import (JOBS, SYSTEM, digest, fingerprint, image_record, read, require)
from .model import profile_graph
from .study import HERE, guests, record, rounded, training


def identify(path, fields):
    image = digest(path)
    matches = [k for k, f in fields.items() if f["binary"]["image"] == image]
    require(len(matches) == 1, "no unique measured profile for this image")
    key = matches[0]
    meta = read(SYSTEM / "builds" / key / "build.json")
    require(image_record(path, meta) == fields[key]["binary"], "profile ELF mismatch")
    return key


def measured_change(old, new, original_mix, revised_mix):
    """Separate build effects at the old mix from workload effects on the new build."""
    require(old.keys() == new.keys() == original_mix.keys() == revised_mix.keys(),
            "unaligned workload panel")
    require(all(type(v) is int and v > 0 for counts in (old, new) for v in counts.values()),
            "expected positive kernel instruction counts")
    require(all(type(n) is int and n >= 0 for mix in (original_mix, revised_mix)
                for n in mix.values()), "expected nonnegative workload repetitions")

    def graph(counts):
        return LinearField([*counts, "suite"], ((job, "suite", n) for job, n in counts.items()))

    initial, revised = graph(old), graph(new)
    baseline = initial.solve(original_mix)["suite"]
    change = initial.compare(revised, original_mix, revised_mix, {"suite": 1})
    by_job = {j: change.by_link.get((j, "suite"), 0) for j in old}
    build_effect = sum(by_job.values())
    by_repeat = {j: change.by_source.get(j, 0) for j in old if original_mix[j] != revised_mix[j]}
    mix_effect = sum(by_repeat.values())
    require(baseline > 0 and build_effect + mix_effect == change.output_delta
            and baseline + change.output_delta == revised.solve(revised_mix)["suite"],
            "inconsistent instruction decomposition")
    return dict(reference=int(baseline), candidate=int(baseline + change.output_delta),
                build_delta=int(build_effect), mix_delta=int(mix_effect),
                change_pct=percent(baseline + change.output_delta, baseline),
                by_job={j: int(d) for j, d in by_job.items()},
                by_repeat={j: int(d) for j, d in by_repeat.items()})


def compare(before, after, repeat, fresh=False, dest=HERE / "results"):
    fields = read(dest / "fields.json")
    require(fingerprint(fields) == read(dest / "protocol.json")["extracted_fields_sha256"],
            "extracted fields changed")
    a, b = identify(before, fields), identify(after, fields)
    original = {job: 1 for job in JOBS}
    require(repeat.keys() <= original.keys(), "unrecognized workload")
    revised = {**original, **repeat}
    if fresh:
        require({a, b} <= {"base", "tuned"}, "fresh pairs cover only base and tuned")
        predictions, scores = read(dest / "predictions.json"), read(dest / "scores.json")
        require(predictions["protocol_sha256"] == digest(dest / "protocol.json")
                and scores["predictions_sha256"] == digest(dest / "predictions.json"),
                "mismatched forecast or scoring records")
        receipts = {"base": predictions["base_trials"], "tuned": scores["candidate_trials"]}

        def fresh_counts(build):
            trials = guests(dest, build, fields)
            require([key for key, _ in trials] == receipts[build], "changed guest measurements")
            return [x for _, x in trials]

        pairs = zip(fresh_counts(a), fresh_counts(b), strict=True)
    else:
        roles = {build: role for role, build in ROLES.items()}
        pairs = [(g[roles[a]], g[roles[b]]) for g in training()]
    rows = [measured_change(x, y, original, revised) for x, y in pairs]
    channels = {k for key in (a, b) for r in fields[key]["hits"].values() for k in r}
    left, right = (profile_graph(fields[key]["hits"], channels) for key in (a, b))
    calls = left.compare(right, original, revised, {"hits": 1})
    return {
        "reference": a, "candidate": b, "repetition_overrides": repeat,
        "image_sha256": {key: fields[key]["binary"]["image"] for key in (a, b)},
        "mix": "linear projection" if revised != original else "measured",
        "instruction_counts": "fresh" if fresh else "archive",
        "median_change_pct": median(r["change_pct"] for r in rows),
        "kernel_instruction_pairs": rows,
        "archived_profile_entry_delta": int(calls.output_delta),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("before", type=Path)
    cli.add_argument("after", type=Path)
    cli.add_argument("--repeat", nargs=2, metavar=("JOB", "COUNT"), action="append", default=[],
                     help="set the candidate repetition count of a workload, default 1")
    cli.add_argument("--fresh", action="store_true", help="use the eight new instruction pairs")
    cli.add_argument("--output", type=Path, help="save a new JSON record instead of printing it")
    args = cli.parse_args()
    try:
        overrides = {job: int(n) for job, n in args.repeat}
        require(len(overrides) == len(args.repeat), "duplicate workload override")
        report = compare(args.before, args.after, overrides, args.fresh)
        if args.output:
            record(args.output, report, verify=False)
        else:
            print(json.dumps(rounded(report), indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
