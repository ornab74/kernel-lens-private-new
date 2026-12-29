"""Compare legal invoice generation methods, with no access to candidate outcomes."""
import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from generator import (load, save, seed, fit, propose, fresh, hit, bag, Uniform,
                       old_data)
from layout import Reference, measurements, build, invoice_batch, digest

METHODS = ["uniform", "displaced", "conditioned", "uniform_checked", "conditioned_checked"]


def csv_out(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def new_requests(ref, known):
    """Collect fresh ordinary reference targets. Only the archived layout runs here."""
    data, audit = [], []
    with TemporaryDirectory() as d:
        archive = build(d, "archive")
        executable = digest(archive.read_bytes())
        for h in range(24):
            rng = np.random.default_rng([9457, h])
            seen = known.copy()
            money = []
            for _ in range(24):
                amount, _, _ = fresh(Uniform(), rng, seen)
                money.append(amount)
                seen.add(bag(amount))
            planes = invoice_batch(archive, ref.verify(h), money)
            y = np.stack([measurements(p) for p in planes])
            audit.extend(dict(profile=h, request=i+12, amount=amount,
                              edge=int(row[0]), ink=row[1])
                         for i, (row, amount) in enumerate(zip(y, money)))
            data.append((y, seen))
    return data, audit, executable


def sample_plan(model, goals, seen, profile, slot, repeat, offset):
    """Return five independent policy choices made before any reference check."""
    target = goals[slot]
    def rng():
        return seed(profile, slot + offset, repeat)
    uniform = propose(model, Uniform(), target, rng(), seen)
    direct = propose(model, model.condition(target), target, rng(), seen)
    displaced = propose(model, model.condition(goals[(slot+1) % len(goals)]),
                        target, rng(), seen, limit=1)
    return (uniform[:1], displaced, direct[:1], uniform, direct)


def run_block(label, targets, models, ref, repeats, offset):
    all_rows = []
    for h, (goals, seen) in enumerate(targets):
        for slot, goal in enumerate(goals):
            for r in range(repeats):
                plans = sample_plan(models[h], goals, seen, h, slot, r, offset)
                for method, proposals in zip(METHODS, plans):
                    choice = proposals[-1]
                    use = (not method.endswith('_checked')) or choice['estimate_in_band']
                    amount = choice['amount']
                    if bag(amount) in seen:
                        raise AssertionError("Composition reused")
                    measured, passed = None, False
                    if use:
                        measured = measurements(ref.render(h, amount))
                        passed = hit(measured, goal)
                    all_rows.append(dict(
                        suite=label, profile=h, request=slot+offset, repeat=r, method=method,
                        target_edge=int(goal[0]), target_ink=goal[1], fresh_draws=len(proposals),
                        all_draws=sum(v["draws"] for v in proposals),
                        last_proposal=amount, predicted_edge=choice['predicted'][0],
                        predicted_ink=choice['predicted'][1], rendered=int(use),
                        measured_edge=int(measured[0]) if use else "",
                        measured_ink=measured[1] if use else "", hit=int(passed)))
    return all_rows


def summarize(rows):
    result = {}
    for method in METHODS:
        sub = [r for r in rows if r['method'] == method]
        n, good = len(sub), sum(r['hit'] for r in sub)
        rendered = sum(r['rendered'] for r in sub)
        small = [sum(r['hit'] for r in sub if r["profile"] == h) /
                 sum(r["profile"] == h for r in sub) for h in range(24)]
        result[method] = dict(tasks=n, hits=good, rate=good/n, reference_renders=rendered,
                              abstained=n-rendered, reference_misses=rendered-good,
                              mean_fresh_draws=sum(r["fresh_draws"] for r in sub)/n,
                              mean_total_draws=sum(r["all_draws"] for r in sub)/n,
                              min_profile_rate=min(small), max_profile_rate=max(small),
                              profile_rates=small)
    return result


def main(output):
    output.mkdir(parents=True, exist_ok=False)
    ref = Reference()
    meta, pairs, requests, seen = old_data()
    models = [fit(meta["training_amounts"], x) for x in pairs]
    extra, audit, exe = new_requests(ref, seen)
    csv_out(output/'extra_goals.csv', audit)
    archival = [(goals, seen) for goals in requests]
    blocks, totals = [], {"archive_build_sha256": exe,
                         "additional_target_renders_on_archive": len(audit),
                         "additional_archive_processes": len(extra),
                         "candidate_evaluations_in_benchmark": 0}
    for args in [('archived', archival, 8, 0), ('fresh', extra, 1, 12)]:
        label, goals, reps, offset = args
        rows = run_block(label, goals, models, ref, reps, offset)
        results = summarize(rows)
        totals[label] = results
        blocks.extend(rows)
        print(label, flush=True)
        for k, row in results.items():
            print(k, row["hits"], "/", row["tasks"], 'draws', round(row['mean_fresh_draws'], 2),
                  "abstentions", row["abstained"], "reference renders", row["reference_renders"], flush=True)
    measured = sum(r["rendered"] for r in blocks)
    if measured != ref.calls:
        raise AssertionError("Reference call accounting mismatch")
    totals["all_benchmark_reference_renders"] = measured
    save(output/'summary.json', totals)
    csv_out(output/'observations.csv', blocks)
    by_profile = []
    for h,p in enumerate(meta['profiles']):
        for title in ('archived', 'fresh'):
            by_profile.append(dict(suite=title, profile=h, **p, **{
                key:totals[title][key]["profile_rates"][h] for key in METHODS}))
    csv_out(output/'by_profile.csv', by_profile)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    main(parser.parse_args().results)
