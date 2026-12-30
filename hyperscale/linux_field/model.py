"""Learn a response to measured baseline changes using matched profile exposures."""

from dataclasses import dataclass
from fractions import Fraction as Q
from itertools import combinations
from statistics import mean, median

from ..field_calculus import ExecutionField, Layer
from ..field_replay import combined
from .extract import JOBS, require


SCALE = 1_000_000


def profile_graph(rows, channels):
    """One unit of each workload fans out to the observed call counts."""
    field = ExecutionField()
    field.add_node("hits", Layer.OBSERVABLE, "profiled function entries")
    for channel in sorted(channels):
        field.add_node(channel, Layer.DATA, channel)
        field.connect(channel, "hits", "sum calls")
    for job, row in rows.items():
        field.add_node(job, Layer.CONTROL, job)
        for channel, count in row.items():
            if count:
                field.connect(job, channel, "calls per workload", count)
    return field.linear()


def profile_changes(fields):
    """Compute both forward changes and reverse workload sensitivities."""
    channels = {c for f in fields.values() for row in f["hits"].values() for c in row}
    runs = {job: 1 for job in JOBS}
    reference = profile_graph(fields["base"]["hits"], channels)
    result = {}
    for build, record in fields.items():
        model = profile_graph(record["hits"], channels)
        adjoint = model.adjoint({"hits": 1})
        change = reference.compare(model, runs, runs, {"hits": 1})
        require(change.output_delta == record["calls"] - fields["base"]["calls"]
                and sum(change.by_link.values()) == change.output_delta
                and all(adjoint[j] == sum(record["hits"][j].values()) for j in JOBS),
                "inconsistent profile response")
        result[build] = {
            "nodes": len(model.nodes),
            "links": len(channels) + sum(n > 0 for r in record["hits"].values() for n in r.values()),
            "change_in_entries": int(change.output_delta),
            "by_channel": {c: int(change.delta[c]) for c in sorted(channels)},
            "entries_per_workload": {j: int(adjoint[j]) for j in JOBS},
        }
    return result


def overlap(fields):
    """Shared profile mass in millionths. Ambiguous calls stay in the denominator."""
    shares = {}
    for j in JOBS:
        a, b = (fields[k]["hits"][j] for k in ("base", "tuned"))
        left, right = sum(a.values()), sum(b.values())
        require(min(left, right) > 0, "empty profile")
        channels = sorted((a.keys() & b.keys()) - {"unknown"})
        shares[j] = {k: min(SCALE * a[k] // left, SCALE * b[k] // right) for k in channels}
    return shares


@dataclass
class Fit:
    base: dict
    candidate: dict
    historical: Q
    slopes: dict
    shares: dict
    radii: dict

    def transfers(self, job):
        return {k: Q(p, SCALE) * self.slopes[k] for k, p in self.shares[job].items() if p}

    def predict(self, current):
        """Only the current baseline and frozen fit are available at this point."""
        require(current.keys() == self.base.keys() and min(current.values()) > 0,
                "incomplete baseline")
        field = ExecutionField()
        field.add_node("suite", Layer.OBSERVABLE, "candidate kernel instructions")
        seeds, factors = {}, {}
        for job in self.base:
            source = "base/" + job
            field.add_node(source, Layer.CONTROL, "reference count deviation")
            field.add_node(job, Layer.OBSERVABLE, "candidate instructions for " + job)
            field.connect(job, "suite", "sum instructions")
            seeds[source] = current[job] - self.base[job]
            seeds[job] = self.candidate[job]
            factors[job] = {job: self.radii[job]}
            for channel, coefficient in self.transfers(job).items():
                # Parallel links represent separate contributions in the same units.
                field.connect(source, job, channel, abs(coefficient),
                              sign=-1 if coefficient < 0 else 1)
        model = field.linear()
        x = model.solve(seeds)
        output = model.observe(seeds, {"suite": 1}, factors=factors)
        require(output.value == x["suite"] and min(x[j] for j in self.base) > 0,
                "invalid count prediction")
        ranking = output.rank()
        chosen = ranking[0][0] if ranking else None
        return dict(estimated={j: x[j] for j in self.base}, selected=chosen,
                    total=output.value, reference=sum(current.values()),
                    historical=self.historical, count_mean=sum(self.candidate.values()),
                    radius=output.radius, reduction=abs(output.effects.get(chosen, 0)))


def fit(groups, shares):
    """Fit weighted ridge slopes across matched groups, centered within job."""
    jobs = tuple(sorted(shares))
    n = len(groups)
    require(n >= 2 and len(jobs) > 0 and all(
        set(g[k]) == set(jobs) for g in groups for k in ("base", "change")),
        "unaligned training groups")
    base = {j: Q(sum(g["base"][j] for g in groups), n) for j in jobs}
    target = {j: Q(sum(g["change"][j] for g in groups), n) for j in jobs}
    channels = sorted({k for row in shares.values() for k, p in row.items() if p})
    require(channels, "no shared profile mass")
    # Center in integer units of 1/n instructions to retain exact products.
    cross, power = {}, {}
    for j in jobs:
        dx = [n * g["base"][j] - int(n * base[j]) for g in groups]
        dy = [n * g["change"][j] - int(n * target[j]) for g in groups]
        cross[j] = sum(x*y for x, y in zip(dx, dy))
        power[j] = sum(x*x for x in dx)
    penalty = Q(SCALE * sum(power.values()), len(channels))
    slopes = {}
    for k in channels:
        numerator = sum(shares[j].get(k, 0) * cross[j] for j in jobs)
        denominator = sum(shares[j].get(k, 0) * power[j] for j in jobs) + penalty
        slopes[k] = numerator / denominator if denominator else Q(0)
    fitted = Fit(base, target, median(combined(g) for g in groups), slopes, shares, {})
    for j in jobs:
        gain = sum(fitted.transfers(j).values())
        fitted.radii[j] = max(abs(g["change"][j] - target[j] - gain * (g["base"][j] - base[j]))
                              for g in groups)
    return fitted


def score(p, observed, previous):
    """Reveal only the selected job for updates, then score against the suite."""
    require(observed.keys() == p["estimated"].keys(), "incomplete candidate outcomes")
    base = p["reference"]
    chosen = p["selected"]
    residuals = {j: observed[j] - p["estimated"][j] for j in observed}
    revealed = residuals.get(chosen, 0)
    mean_update = observed[chosen] - previous.candidate[chosen] if chosen else 0

    def pct(count):
        return 100 * (Q(count) / base - 1)

    truth = pct(sum(observed.values()))
    predictions = {
        "zero": Q(0), "historical_median": p["historical"],
        "count_mean": pct(p["count_mean"]), "field": pct(p["total"]),
        "field_one": pct(p["total"] + revealed),
        "count_mean_one": pct(p["count_mean"] + mean_update),
    }
    errors = {name: abs(value - truth) for name, value in predictions.items()}
    errors["uniform_one"] = mean(abs(pct(p["total"] + d) - truth) for d in residuals.values())
    return dict(observed_pct=truth, selected=chosen, predictions_pct=predictions, errors_pp=errors,
                outside_training_range=sum(abs(d) > previous.radii[j] for j, d in residuals.items()),
                suite_in_range=abs(truth - predictions["field"]) <= 100*p["radius"]/base)


def summarize(rows):
    scores = [row["errors_pp"] for row in rows]
    return dict(pairs=len(rows),
                mae_pp={k: mean(s[k] for s in scores) for k in scores[0]},
                wins_vs_median={k: sum(s[k] < s["historical_median"] for s in scores)
                                for k in ("field", "field_one")},
                outside_training_range=sum(row["outside_training_range"] for row in rows))


def archive_replay(groups, shares):
    """Preserve the earlier four/three split and stress-test all 35 choices."""
    require(len(groups) == 7, "expected seven historical groups")
    results = []
    for subset in combinations(range(7), 4):
        model = fit([groups[i] for i in subset], shares)
        rows = [score(model.predict(g["base"]), g["change"], model)
                for i, g in enumerate(groups) if i not in subset]
        results.append(dict(training=[i+1 for i in subset], **summarize(rows)))
    errors = [r["mae_pp"] for r in results]
    return dict(splits=results, first_split=results[0]["mae_pp"],
                mean_mae_pp={k: mean(s[k] for s in errors) for k in errors[0]},
                splits_beating_median={k: sum(s[k] < s["historical_median"] for s in errors)
                                       for k in ("field", "field_one")})
