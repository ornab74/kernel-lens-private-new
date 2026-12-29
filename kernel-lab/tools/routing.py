# SPDX-License-Identifier: GPL-2.0-only
"""Freeze an offline workload policy before measuring a third synthetic cohort."""

import argparse
import json
from collections import defaultdict
from hashlib import sha256
from statistics import mean
from pathlib import Path
import numpy as np
from fields import ROOT, evaluate
from pool import make, POOL
from refine import additional, challenge, EXTENDED, NORMAL, N_FRESH
from train import write_csv
from learn import read
from measure import measurement


def decide():
    first = read(ROOT / "results/fields.csv")[:POOL]
    model = json.loads((ROOT / "models/refined.json").read_text())
    if list(EXTENDED) != model["features"]:
        raise ValueError("wrong model")
    preds = defaultdict(list)
    for row in first:
        kind, v = make(int(row["seed"]))
        vec = [float(row[k]) for k in EXTENDED[:-7]] + additional(v)
        forecast = mean(evaluate(t, vec) for t in model["trees"])
        preds[kind].append(forecast)
    rules = {}
    for family, p in sorted(preds.items()):
        p95 = float(np.percentile(p, 95))
        rules[family] = dict(
            support=len(p),
            mean_ratio=mean(p),
            p95_ratio=p95,
            use_hint=len(p) >= 32 and mean(p) < 0.90 and p95 <= 1.05,
        )
    return rules


def audit(dest):
    rules = decide()
    dest.mkdir(parents=True, exist_ok=True)
    policy = json.dumps(rules, indent=2) + "\n"
    (dest / "policy.json").write_text(policy)
    print("Fixed group decisions", sha256(policy.encode()).hexdigest(), flush=True)
    seen = {
        r["rank_signature"]
        for path in ("fields.csv", "fresh.csv")
        for r in read(ROOT / "results" / path)
    }
    if len(seen) != 18285:
        raise ValueError("unexpected earlier data")
    seed = 98901234
    trace = []
    with measurement(targeted=True) as execute:
        for i in range(N_FRESH):
            while True:
                family, v = (make if i < NORMAL else challenge)(seed)
                seed += 1
                rank = np.unique(v, return_inverse=True)[1].astype("<u2")
                signature = sha256(rank.tobytes()).hexdigest()
                if signature not in seen:
                    break
            seen.add(signature)
            # No values, lengths, sort results or baseline executions enter this decision.
            hint = rules.get(family, {}).get("use_hint", False)
            routed = execute(int(hint), v)
            other = execute(int(not hint), v)
            base, always = (other, routed) if hint else (routed, other)
            trace.append(
                dict(
                    id=i,
                    seed=seed - 1,
                    rank_signature=signature,
                    family=family,
                    n=len(v),
                    route="hint" if hint else "ordinary",
                    ordinary=base,
                    hinted=always,
                    routed=routed,
                )
            )
    write_csv(dest / "routing.csv", trace)

    def score(rows, column):
        ratios = [r[column] / r["ordinary"] for r in rows]
        return dict(
            arrays=len(rows),
            ordinary=sum(r["ordinary"] for r in rows),
            total=sum(r[column] for r in rows),
            mean_ratio=mean(ratios),
            worst_ratio=max(ratios),
            improved=sum(t < 1 for t in ratios),
            unchanged=sum(t == 1 for t in ratios),
            regressed=sum(t > 1 for t in ratios),
        )

    d = dict(
        selected=[k for k, r in rules.items() if r["use_hint"]],
        opted_in=sum(r["route"] == "hint" for r in trace),
        unseen=sum(r["family"] not in rules for r in trace),
        policy_sha=sha256(policy.encode()).hexdigest(),
        always=score(trace, "hinted"),
        routed=score(trace, "routed"),
        families={
            k: score([r for r in trace if r["family"] == k], "routed")
            for k in sorted({r["family"] for r in trace})
        },
    )
    (dest / "routing.json").write_text(json.dumps(d, indent=2) + "\n")
    print(json.dumps({k: v for k, v in d.items() if k != "families"}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "results")
    audit(parser.parse_args().out)
