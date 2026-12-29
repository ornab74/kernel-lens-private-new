"""A follow-up test with identities of all 576 new source amounts hidden.

The two scalar targets are released without the list of source amounts or
their digit bags. A separate audit checks afterward for repeats. No revised
application is invoked. This evaluation is separate from the main benchmark.
"""
import argparse
import csv
from pathlib import Path
import numpy as np
from generator import training_data, fit, bag, hit, save
from study import sample_plan, METHODS, csv_out
from layout import Reference, measurements


def anonymous_goals(source):
    fields = np.empty((24,24,2))
    filled = set()
    with source.open(newline="") as f:
        for row in csv.DictReader(f):
            i, k = int(row["profile"]), int(row["request"]) - 12
            if not(0 <= i < 24 and 0 <= k < 24) or (i,k) in filled:
                raise ValueError("Invalid goal index")
            fields[i,k] = [float(row["edge"]), float(row["ink"])]
            filled.add((i,k))
    if len(filled) != 576:
        raise ValueError("Incomplete fields")
    return fields


def blind_plan(fields):
    meta, data, known = training_data()
    proposals = []
    for h, x in enumerate(data):
        model = fit(meta['training_amounts'],x)
        for slot, target in enumerate(fields[h]):
            plans = sample_plan(model, fields[h], known, h, slot, 0, 12)
            for name, attempts in zip(METHODS, plans):
                choice = attempts[-1]
                accept = not name.endswith("_checked") or choice["estimate_in_band"]
                proposals.append(dict(profile=h,request=slot+12,method=name,amount=choice["amount"],
                                  planned=int(accept),goal_edge=target[0],goal_mass=target[1]))
    return proposals


def evaluate(frozen, source):
    historical = [set() for _ in range(24)]
    prior = [set() for _ in range(24)]
    with source.open(newline="") as f:
        for row in csv.DictReader(f):
            historical[int(row['profile'])].add(bag(row["amount"]))
            prior[int(row['profile'])].add(row["amount"])
    env = Reference()
    rows, metrics = [], {}
    for plan in frozen:
        profile, amount = plan['profile'], plan['amount']
        duplicate = bag(amount) in historical[profile]
        exact = amount in prior[profile]
        passed = False
        if plan['planned']:
            output = measurements(env.render(profile, amount))
            passed = hit(output, [plan['goal_edge'],plan['goal_mass']])
        rows.append(dict(**plan, same_composition=int(duplicate), exact_repeat=int(exact),
                         layout_hit=int(passed), novel_hit=int(passed and not duplicate)))
    for method in METHODS:
        data=[r for r in rows if r['method']==method]
        metrics[method]=dict(tasks=len(data),**{k:sum(r[k] for r in data)
            for k in ('planned','layout_hit','novel_hit','same_composition','exact_repeat')})
    return dict(reference_renders=env.calls, candidate_renders=0, policies=metrics), rows


def main(output):
    source=Path(__file__).parent/"results"/"extra_goals.csv"
    output.mkdir(parents=True,exist_ok=False)
    frozen=blind_plan(anonymous_goals(source))
    csv_out(output/"proposed.csv",frozen)
    metrics,rows=evaluate(frozen,source)
    save(output/'summary.json',metrics)
    csv_out(output/'audit.csv',rows)
    print(metrics)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    main(p.parse_args().output)
