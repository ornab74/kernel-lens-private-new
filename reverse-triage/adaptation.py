"""Independent follow-up simulation for a two-expert scheduler.

Only outcomes of completed requests enter the online update. A zero is
observable here: the record was not conclusive by the end of its time slot.
"""
from __future__ import annotations

from argparse import ArgumentParser
from pathlib import Path
import numpy as np
from scipy.special import expit, logit
from threadpoolctl import threadpool_limits

from fixture import N, ROUNDS, SLOTS, fit_models, make_queue, predict
from study import endpoints, save_json, save_rows

FIRST_SEED = 74000
SWITCH = 0.02
REGIMES = ("standard", "uninformative", "reversal", "mid_change", "shared")


def mixture_batch(graph, need, tree, flat, weight, available, slots, pending=()):
    """Average the two experts' marginal *values*, not their input rates."""
    if not 0 <= weight <= 1:
        raise ValueError("Probability weight must be in [0, 1]")
    if weight in (0, 1):
        return graph.batch(need, tree if weight else flat, available, slots, pending)[0]
    r_tree = graph.residual(need, tree, pending)
    r_flat = graph.residual(need, flat, pending)
    free = available.copy()
    free[list(pending)] = False
    chosen = []
    for _ in range(slots):
        values = (weight * tree * (graph.back @ r_tree)
                  + (1-weight) * flat * (graph.back @ r_flat))
        values[~free] = 0
        j = int(np.argmax(values))
        if values[j] <= 0:
            break
        chosen.append(j)
        free[j] = False
        r_tree[graph.cases(j)] *= 1 - tree[j]
        r_flat[graph.cases(j)] *= 1 - flat[j]
    return chosen


def update_weight(weight, y, tree, flat, switch=SWITCH):
    """Switching likelihood weights with one label per completed evidence job."""
    if not (0 < weight < 1 and 0 <= switch <= .5):
        raise ValueError("Invalid mixture settings")
    def log_likelihood(p):
        p = np.clip(p, 1e-7, 1-1e-7)
        return np.log(np.where(y, p, 1-p)).sum()
    log_odds = logit(weight) + log_likelihood(tree) - log_likelihood(flat)
    return float(switch + (1-2*switch)*expit(log_odds))


def replay_adaptive(q, p, scenario, policy, switch=SWITCH):
    waiting = np.ones(q.graph.n, dtype=bool)
    available = np.arange(q.graph.m) < q.elective
    w = {"flat":0., "trees":1., "adaptive":.5}[policy]
    by_minute, weights = [], []
    for t in range(ROUNDS):
        weights.append(w)
        pending = q.due[t].tolist()
        chosen = mixture_batch(q.graph, waiting, p["trees"], p["flat"], w,
                               available, SLOTS, pending)
        assert len(set(chosen)) == SLOTS and available[chosen].all()
        available[chosen] = False
        # Reveal exactly the requested results, including no-answer events.
        selected = np.array(pending+chosen, dtype=int)
        regime = scenario if scenario != "mid_change" else ("standard" if t < 7 else "reversal")
        labels = q.results(regime)[selected]
        waiting[q.graph.observed(selected[labels])] = False
        by_minute.append(int(N-waiting.sum()))
        if policy == "adaptive":
            w = update_weight(w, labels, p["trees"][selected], p["flat"][selected], switch)
    return by_minute, weights


def main(output, runs=64):
    output.mkdir(parents=True, exist_ok=False)
    models = fit_models()
    rows = []
    for seed in range(FIRST_SEED, FIRST_SEED+runs):
        q = make_queue(seed)
        p = predict(models, q.x)
        for s in REGIMES:
            for policy in ("flat", "trees", "adaptive"):
                vals, w = replay_adaptive(q, p, s, policy)
                rows.append({"seed": seed, "regime": s, "policy":policy,
                             **{f"count{i+1}": a for i,a in enumerate(vals)},
                             **{f"weight{i+1}": a for i,a in enumerate(w)}})
    save_rows(output/"adaptation.csv", rows)
    resample = np.random.default_rng(433).integers(runs, size=(4_000,runs))
    summary = {}
    for s in REGIMES:
        group = [r for r in rows if r["regime"] == s]
        def tabulate(key, field):
            return np.array([[r[f"{field}{i+1}"] for i in range(ROUNDS)]
                              for r in group if r["policy"] == key])
        counts = {a:tabulate(a, "count") for a in ("flat", "trees", "adaptive")}
        summary[s] = {a:endpoints(v[:, -1], resample) for a,v in counts.items()}
        for a in ("flat", "trees"):
            summary[s]["vs_"+a] = endpoints(counts["adaptive"][:, -1] - counts[a][:,-1], resample)
        summary[s]["mean_tree_weight"] = tabulate("adaptive", "weight").mean(axis=0).tolist()
        summary[s]["mean_by_minute"] = {k:v.mean(axis=0).tolist() for k,v in counts.items()}
        print(s, {k:round(v[:, -1].mean(),2) for k,v in counts.items()})
    save_json(output/"adaptation.json",summary)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Fresh output directory")
    parser.add_argument("--runs", type=int, default=64)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("Use a positive repeat count")
    with threadpool_limits(limits=1):
        main(args.output, args.runs)
