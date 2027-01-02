"""Paired time ratios, moving-block intervals, and transparent language-generation costs."""
from argparse import ArgumentParser
from math import exp, log
import json
from pathlib import Path
from random import Random
from statistics import median

from shared import check, encode, filehash, record
from .bench import BLOCK, BOOTSTRAP, COUNT, RAW, SEED, TRACKS, verify
from .collect import ARCHIVE, HERE, panel
from .evaluate import OUTPUT

SUMMARY = HERE/"timing-results.json"
RATIOS = {"native_over_gcc": ("run_direct","run_gcc"), "native_over_tcc": ("run_direct","run_tcc"),
          "direct_over_teacher": ("write_direct","write_teacher")}


def resamples():
    rng = Random(SEED+1)
    for _ in range(BOOTSTRAP):
        out = []
        while len(out) < COUNT:
            start = rng.randrange(COUNT)
            out.extend((start+i)%COUNT for i in range(BLOCK))
        yield out[:COUNT]


def interval(value, samples):
    ys = sorted(samples)
    return dict(estimate=round(value,8), low=round(ys[len(ys)//40],8),
                high=round(ys[-len(ys)//40-1],8))


def geometric(nums):
    return exp(sum(log(n) for n in nums)/len(nums))


def ratios(tasks, times, key, draws):
    top, bottom = RATIOS[key]
    values, samples = {}, {}
    for t in tasks:
        x = [obs[top]/obs[bottom] for obs in times[t]]
        values[t] = median(x)
        samples[t] = [median([x[i] for i in pick]) for pick in draws]
    summary = interval(geometric(values.values()), [geometric([samples[t][i] for t in tasks])
                                                   for i in range(BOOTSTRAP)])
    summary["lower_time"] = sum(v < 1 for v in values.values())
    return summary, {t:interval(values[t],samples[t]) for t in tasks}


def language():
    collected = json.loads((ARCHIVE/"collection.json").read_bytes())
    results = json.loads((OUTPUT/"native.json").read_bytes())
    metrics = {}
    for name, group, target, text in panel():
        answer = results["answers"][name]
        chosen = answer["attempts"][-1]
        steps = len(answer["attempts"])
        rows = [json.loads((ARCHIVE/f"{name}-{i}.json").read_bytes()) for i in range(1,steps+1)]
        check(all(r["model"]["request"] == text for r in rows), "transcript identity")
        one_run = len({r["invocation"] for r in rows}) == 1
        wall = rows[-1]["since_start_ns"]-rows[0]["started_ns"] if one_run else None
        metrics[name] = dict(solved=chosen["solved"], steps=steps, group=group, wall_ns=wall,
                             first_model_ns=rows[0]["model"]["elapsed_ns"],
                             model_ns=sum(r["model"]["elapsed_ns"] for r in rows),
                             checks_ns=sum(r["outcome"]["check_ns"] for r in rows),
                             tokens=sum(r["model"]["usage"]["completion_tokens"] for r in rows))
    groups = {}
    for group in ("original","paraphrase","negative","all"):
        one = [r for r in metrics.values() if r["group"] == group or group == "all"]
        stats = {k:median([r[k] for r in one]) for k in ("model_ns","checks_ns","first_model_ns","tokens","steps")}
        timings = [r["wall_ns"] for r in one]
        stats["wall_ns"] = median(timings) if None not in timings else None
        groups[group] = dict(requests=len(one), answers=sum(r["steps"] for r in one),
                             tokens=sum(r["tokens"] for r in one), solved=sum(r["solved"] for r in one),
                             medians=stats)
    full = collected["final_invocation_ns"] if collected["invocations"] == 1 else None
    return dict(groups=groups, per_request=metrics, batch_ns=full,
                output_tokens_per_second=round(groups["all"]["tokens"]*1e9/full,4) if full else None)


def aggregate(raw=RAW):
    results = verify(raw)
    draws = list(resamples())
    tasks = results["tasks"]
    times = {t:[] for t in tasks}
    for row in results["observations"]:
        for obs in row:
            times[obs["task"]].append(obs["ns"])
    measurements, groups = {}, {}
    for track in TRACKS:
        names = sorted(k for k,v in tasks.items() if v["track"] == track)
        if not names:
            continue
        for t in names:
            medians = {key:median([r[key] for r in times[t]]) for key in times[t][0]}
            measurements[t] = dict(median_ns=medians, ratios={})
        group = dict(programs=len(names), median_of_median_ns={
            key:median([measurements[t]["median_ns"][key] for t in names]) for key in measurements[names[0]]["median_ns"]})
        for key in RATIOS:
            group[key], values = ratios(names,times,key,draws)
            for t in names:
                measurements[t]["ratios"][key] = values[t]
        groups[track] = group
    return dict(raw=filehash(raw), collection=filehash(ARCHIVE/"collection.json"), host=results["host"],
                language=language(), groups=groups, measurements=measurements, rounds=COUNT,
                measured_executions=COUNT*len(measurements)*3)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--raw", type=Path, default=RAW)
    cli.add_argument("--summary", type=Path, default=SUMMARY)
    args = cli.parse_args()
    stats = aggregate(args.raw)
    record(args.summary.resolve(), encode(stats), args.create)
    for track,row in stats["groups"].items():
        print(track, row["programs"], "programs", row["native_over_gcc"], row["native_over_tcc"])
    print(stats["measured_executions"], "measured executions")
