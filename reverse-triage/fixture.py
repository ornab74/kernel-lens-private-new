"""Synthetic evidence experiment. The selector sees no future outcomes."""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np
from scipy.special import expit, logit
from scipy.sparse import csc_matrix
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from scheduler import Coverage

N = 10_000                 # distinct waiting decisions after deduplication
CONTEXTS = 500             # exact groups of cases in the main experiment
ROUNDS = 15                # minute-long decision windows
SLOTS = 16                 # elective requests per window
EMISSIONS = 2              # records promised by the ongoing repair per window
UNKNOWN = 0.05             # evidence linkage missing, sent to manual review
TRAIN = 50_000
CAL = 12_000


def metadata(rng, count):
    """Features exist before issuing a request. They describe records only.

    Five covariates + an indicator for each of three generic record systems.
    """
    source = rng.integers(0, 3, count)
    return np.column_stack((
        rng.random(count),                  # normalized record freshness
        rng.beta(2.2, 1.6, count),         # mandatory fields historically present
        rng.beta(2.8, 1.9, count),         # historical on-time response
        rng.random(count),                  # normalized queue pressure
        rng.random(count) < .19,            # recent schema change
        np.eye(3)[source],
    ))


def generator(x):
    """Invented nonlinear link, used only for generating labels and diagnostics."""
    fresh, fields, on_time, load, migrated, a, b, _ = x.T
    score = (0.1 + 2.0 * (fresh - .5) + 1.8 * (on_time - .55)
             + 1.5 * (fields - .5) - 1.1 * (load - .5)
             + .20 * a - .25 * b
             + 1.25 * ((fresh > .52) & (fields > .52))
             - 1.65 * ((fresh < .28) & (fields < .6))
             - 2.10 * ((migrated == 1) & (load > .46))
             - 1.20 * ((b == 1) & (on_time < .33)))
    return expit(score)


def data(seed, size):
    rng = np.random.default_rng(seed)
    x = metadata(rng, size)
    return x, (rng.random(size) < generator(x)).astype(int)


def fit_models():
    """Independent fit and recalibration sets. The evaluation queues come later."""
    x, y = data(2081, TRAIN)
    xc, yc = data(2082, CAL)
    models = {
        "linear": make_pipeline(StandardScaler(), LogisticRegression(max_iter=500)),
        "trees": HistGradientBoostingClassifier(
            learning_rate=.09, max_iter=100, max_leaf_nodes=15,
            l2_regularization=1.0, early_stopping=False, random_state=29),
    }
    out = {"flat": float(np.mean(y))}
    for key, model in models.items():
        model.fit(x, y)
        raw = logit(np.clip(model.predict_proba(xc)[:, 1], 1e-7, 1 - 1e-7))
        recal = LogisticRegression(C=1e4, max_iter=500).fit(raw[:, None], yc)
        out[key] = (model, recal)
    return out


def predict(models, x):
    p = {"flat": np.full(len(x), models["flat"])}
    for key in ("linear", "trees"):
        model, recal = models[key]
        raw = logit(np.clip(model.predict_proba(x)[:, 1], 1e-7, 1 - 1e-7))
        p[key] = recal.predict_proba(raw[:, None])[:, 1]
    return p


@dataclass
class Queue:
    graph: Coverage
    elective: int
    due: np.ndarray
    age_order: np.ndarray
    record_rank: np.ndarray
    case_context: np.ndarray
    record_context: np.ndarray
    route: np.ndarray
    x: np.ndarray
    true_p: np.ndarray
    uniforms: np.ndarray
    shared_uniforms: np.ndarray

    def results(self, regime="standard"):
        # Potential outcomes are frozen across policies. Only the simulation
        # environment inspects these values, and only after selection.
        if regime == "standard":
            return self.uniforms < self.true_p
        if regime == "shared":
            return self.shared_uniforms < self.true_p
        if regime == "reversal":
            return self.uniforms < (1.0 - self.true_p)
        if regime == "uninformative":
            return self.uniforms < 0.55
        raise ValueError("Unknown experiment")


def make_queue(seed, n=N, contexts=CONTEXTS, private=False):
    """Exact scope is determined before scheduling. Missing scope has no edges.

    Three optional alternatives per context. Each is sufficient for the
    cases on its own eligibility list. Cases may share the same record,
    but no record can cross a context. All callbacks in one context agree
    about the illustrated fact when conclusive.
    """
    rng = np.random.default_rng(seed)
    if private:
        contexts = n
    if not ROUNDS * EMISSIONS <= contexts <= n:
        raise ValueError("Choose at least one distinct group per passive record")
    weights = rng.lognormal(0, .72, contexts)
    group = np.concatenate((np.arange(contexts),
                            rng.choice(contexts, size=n-contexts, p=weights/weights.sum())))
    rng.shuffle(group)
    match = np.ones(n, dtype=bool)
    match[rng.choice(n, size=int(n*UNKNOWN), replace=False)] = False
    choices = np.column_stack((match, match & (rng.random(n) < .82),
                               match & (rng.random(n) < .58)))
    items, kinds = np.nonzero(choices)
    columns = 3 * group[items] + kinds
    elective = 3 * contexts
    # A parallel repair happens to emit 30 records for related scopes.
    # Their expected arrival is known. Their actual usability is not.
    side = rng.choice(contexts, size=ROUNDS * EMISSIONS, replace=False)
    due = np.arange(elective, elective + len(side)).reshape(ROUNDS, EMISSIONS)
    side_index = np.full(contexts, -1)
    side_index[side] = np.arange(len(side))
    extra = np.flatnonzero(match & (side_index[group] >= 0))
    items = np.concatenate((items, extra))
    columns = np.concatenate((columns, elective + side_index[group[extra]]))
    m = elective + len(side)
    graph = Coverage(csc_matrix((np.ones(len(items)), (items, columns)), shape=(n, m)))
    record_group = np.concatenate((np.repeat(np.arange(contexts), 3), side))
    route = (rng.random(contexts) < .67)[group]
    # A verified fact routes each waiting item to a repair owner (True)
    # or to a person reconciling the build identity (False). Neither closes it.
    x = metadata(rng, m)
    q = Queue(graph, elective, due, rng.permutation(n), rng.permutation(m),
              group, record_group, route, x, generator(x), rng.random(m),
              rng.random(contexts)[record_group])
    assert np.array_equal(q.graph.by_case.getnnz(axis=1) == 0, ~match)
    return q


def replay(q, method, estimates, results, stream=True, slots=SLOTS, trace=False):
    """Equal capacity, actual evidence only, no release actions."""
    available = np.arange(q.graph.m) < q.elective
    waiting = np.ones(q.graph.n, dtype=bool)
    history, log = [], []
    total_jobs = 0
    # True probabilities appear only in the diagnostic known-rate comparator.
    if method == "true_rate":
        p = q.true_p
    elif method == "fifo":
        p = None
    else:
        p = estimates["trees" if method in ("independent", "unplanned") else method]
    for tick in range(ROUNDS):
        promised = q.due[tick].tolist() if stream else []
        if method == "fifo":
            selected = q.graph.oldest(waiting, available, slots, q.age_order, q.record_rank)
            scores = [None] * len(selected)
        else:
            selected, scores = q.graph.batch(
                waiting, p, available, slots,
                pending=[] if method == "unplanned" else promised,
                overlap=(method != "independent"))
        assert len(set(selected)) == len(selected) <= slots
        assert all(available[j] for j in selected)
        available[selected] = False
        total_jobs += len(selected)
        # Non-clairvoyant boundary. Only completed observations below are used.
        observed = [j for j in promised + selected if results[j]]
        fresh = q.graph.observed(observed) & waiting
        if trace:
            log.append({"round": tick+1, "pending": promised, "selected": selected,
                        "values_at_pick": scores, "conclusive": observed,
                        "newly_routed": int(fresh.sum())})
        waiting[fresh] = False
        history.append(q.graph.n - int(waiting.sum()))
    assert history[-1] <= np.count_nonzero(q.graph.by_case.getnnz(axis=1))
    record = {
        "routed": history[-1], "waiting": int(waiting.sum()),
        "repair_owner": int(np.sum(~waiting & q.route)),
        "reconcile_record": int(np.sum(~waiting & ~q.route)),
        "elective_jobs": total_jobs,
        # Area before each completion, including the first full time step.
        "waiting_case_minutes": q.graph.n * ROUNDS - sum(history[:-1]),
        "by_minute": history
    }
    assert record["repair_owner"] + record["reconcile_record"] == record["routed"]
    return (record, log) if trace else record
