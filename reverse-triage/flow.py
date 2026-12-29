"""Timed intake and a capacity-limited handoff. All observations synthetic."""
from pathlib import Path
import argparse
import csv
import json

import numpy as np
from threadpoolctl import threadpool_limits

from fixture import ROUNDS, SLOTS, N, fit_models, make_queue, predict

INCOMING = 300
LIMIT = 250
FIRST_SEED = 94000


def schedule(seed, n=N, incoming=INCOMING):
    """Uniformly spread some of the original workload over the window."""
    if not 0 <= incoming * ROUNDS <= n:
        raise ValueError("Invalid intake")
    arrival = np.repeat(np.arange(1, ROUNDS+1), incoming)
    remaining = np.zeros(n - len(arrival), dtype=int)
    return np.random.default_rng(seed).permutation(np.r_[remaining, arrival])


def flow(q, estimate, arrival, results, capacity=LIMIT, reuse=True):
    """Select on the visible queue, then limit the number accepted downstream.

    The full graph is used for simulation bookkeeping. The scheduler receives
    zero weight for future cases. Every column remains independently available
    regardless of future demand. A record can be reused only on its listed
    cases and, in this scenario, stays current throughout the experiment.
    """
    if (capacity < 0 or int(capacity) != capacity or arrival.shape != (q.graph.n,)
            or not np.all(np.isin(arrival, np.arange(ROUNDS+1)))):
        raise ValueError("Invalid capacity or arrival times")
    seen = arrival == 0
    waiting = seen.copy()
    valid = np.zeros(q.graph.n, dtype=bool)
    available = np.arange(q.graph.m) < q.elective
    pending_review = accepted = routed = instant = 0
    log = []
    for minute in range(1, ROUNDS+1):
        incoming = arrival == minute
        seen |= incoming
        matched = incoming & valid
        waiting |= incoming & ~valid
        due = q.due[minute-1].tolist()
        jobs, _ = q.graph.batch(waiting, estimate, available, SLOTS, pending=due)
        available[jobs] = False
        evidence = q.graph.observed([j for j in due+jobs if results[j]])
        completed = evidence & waiting
        waiting &= ~completed
        if reuse:
            valid |= evidence
        now = int(completed.sum() + matched.sum())
        instant += int(matched.sum())
        routed += now
        # Accept handoffs at minute end. No credit for downstream repairs.
        pending_review += now
        accepted_now = min(capacity, pending_review)
        pending_review -= accepted_now
        accepted += accepted_now
        assert not np.any(waiting & ~seen)
        assert pending_review + accepted == routed
        assert seen.sum() == waiting.sum() + routed
        log.append(dict(minute=minute, intake=int(incoming.sum()), jobs=len(jobs),
                        cumulative_cache_hits=instant, cumulative_routed=routed,
                        cumulative_accepted=accepted, awaiting_evidence=int(waiting.sum()),
                        awaiting_acceptance=pending_review, open_to_acceptance=int(seen.sum()-accepted)))
    return log


def experiment(directory, count=64):
    if count <= 0:
        raise ValueError("Need at least one replay")
    directory.mkdir(parents=True, exist_ok=False)
    rows = []
    models = fit_models()
    for seed in range(FIRST_SEED, FIRST_SEED+count):
        q = make_queue(seed)
        arrival = schedule(seed+1_000_000)
        estimates = predict(models, q.x)
        for name, model, reuse in [('flat', 'flat', True), ('trees', 'trees', True),
                                   ('trees_no_cache', 'trees', False)]:
            log = flow(q, estimates[model], arrival, q.results(), reuse=reuse)
            rows.extend(dict(seed=seed, policy=name, **event) for event in log)
    with (directory/'flow.csv').open('w', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    stats = dict(queues=count, opening=N-ROUNDS*INCOMING,
                 intake_per_minute=INCOMING, acceptance_per_minute=LIMIT)
    for name in ('flat', 'trees', 'trees_no_cache'):
        group = [row for row in rows if row['policy'] == name and row['minute'] == ROUNDS]
        stats[name] = {k: float(np.mean([row[k] for row in group]))
                       for k in tuple(group[0])[5:]}
    (directory/'flow.json').write_text(json.dumps(stats, indent=2)+'\n')
    print(json.dumps(stats, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--runs", type=int, default=64)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        experiment(args.directory, args.runs)
