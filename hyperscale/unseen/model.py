"""Learn instruction changes per reference entry, then compose unseen edits."""

from decimal import Decimal as D, localcontext
from fractions import Fraction as Q
from statistics import mean, median

from ..field_response import LinearField
from .design import CALIBRATORS, FILES, RECIPES, require
from .records import PANELS


TRAIN = {"base": (), **{name: (name,) for name in FILES},
         "stack": ("mib", "digits", "smaps"),
         "reportpair": ("mib", "pairwrite", "smaps")}
# The interaction is a product of two presence indicators. The same entry
# can cost a different number of instructions after both edits are enabled.
TERMS = {
    "digits": ("wrapper", "width"),
    "pairwrite": ("wrapper", "width"),
    "mib": ("network", "protocol"),
    "smaps": ("smaps",),
    "batch": ("batch",),
    "filemap": ("filemap",),
    "vmlookup": ("vmlookup",),
    "mib*digits": ("network", "protocol"),
    "mib*pairwrite": ("network", "protocol"),
}
SCALE = 1_000_000
METHODS = ("zero", "historical", "nearest", "sum", "joint", "exposure", "field")


def terms(joint=True):
    return {group + "/" + channel: (group.split("*"), channel)
            for group, channels in TERMS.items() if joint or "*" not in group
            for channel in channels}


def solve(matrix, target):
    """Small, deterministic pivoted solve. Reject a degenerate design."""
    n = len(target)
    rows = [[D(v) for v in row] + [D(y)] for row, y in zip(matrix, target, strict=True)]
    require(n > 0 and all(len(r) == n+1 for r in rows), "expected square system")
    for i in range(n):
        k = max(range(i, n), key=lambda r: abs(rows[r][i]))
        require(rows[k][i] != 0, "unidentified exposure")
        rows[i], rows[k] = rows[k], rows[i]
        pivot = rows[i][i]
        rows[i] = [v/pivot for v in rows[i]]
        for r in range(n):
            if i != r and rows[r][i]:
                a = rows[r][i]
                rows[r] = [v-a*u for v, u in zip(rows[r], rows[i])]
    return [r[-1] for r in rows]


def fit_rates(samples, features, joint=True, exclude=()):
    """Within-job weighted ridge with independent intercepts for each job."""
    channels = terms(joint)
    n = len(channels)
    builds = [k for k, v in TRAIN.items() if joint or len(v) < 2]
    size = {k: len(samples[k]) for k in builds}
    require(min(size.values()) >= 2, "insufficient repetitions")
    count = sum(size.values())
    gram = [[D(0)] * n for _ in range(n)]
    rhs = [D(0)] * n
    for j in sorted(set(features) - set(exclude)):
        means = {k: D(sum(v[j] for v in samples[k])) / size[k] for k in builds}
        variance = sum((v[j] - means[k])**2 for k in builds for v in samples[k]) / (
            count - len(builds))
        # A floor on relative noise stops one low-variation job dominating.
        inverse = D(1) / max(variance, (means["base"]/2000)**2, D(1000)**2)
        x = {k: [D(features[j][c] if set(needed) <= set(TRAIN[k]) else 0)
                 for needed, c in channels.values()] for k in builds}
        xbar = [sum(size[k]*x[k][a] for k in builds)/count for a in range(n)]
        ybar = sum(size[k]*means[k] for k in builds)/count
        for k in builds:
            centered = [v-m for v, m in zip(x[k], xbar)]
            for a, v in enumerate(centered):
                if v:
                    w = v * size[k] * inverse
                    rhs[a] += w * (means[k]-ybar)
                    for b, u in enumerate(centered):
                        gram[a][b] += w * u
    # Standardized ridge. Penalize the less frequently identified interactions more.
    for i, label in enumerate(channels):
        gram[i][i] *= D("1.02") if "*" in label else D("1.002")
    return {k: int(round(v*SCALE)) for k, v in zip(channels, solve(gram, rhs))}


def fit(data):
    samples = data["samples"]
    standard = samples["standard"]
    features = data["features"]
    require(set(standard) == set(TRAIN), "unexpected training recipes")
    require(all(set(v) == {"base"} for k, v in samples.items() if k != "standard"),
            "modified external workload in training")
    with localcontext(prec=44):
        rates = {key: fit_rates(standard, features["standard"], joint)
                 for key, joint in (("field", True), ("exposure", False))}
    return {
        "schema": 1, "scale": SCALE, "rates": rates, "features": features,
        "counts": {suite: {key: {"n": len(rows), "sums": {
                        j: sum(x[j] for x in rows) for j in PANELS[suite]}}
                         for key, rows in builds.items()} for suite, builds in samples.items()},
    }


def means(model, panel, key="base"):
    data = model["counts"][panel][key]
    return {j: Q(total, data["n"]) for j, total in data["sums"].items()}


def graph(model, panel, joint=True):
    """Inputs are main effects and pair indicators. All links have physical units."""
    groups = [g for g in TERMS if joint or "*" not in g]
    weights = model["rates"]["field" if joint else "exposure"]
    inputs = ["component/" + g for g in groups]
    channels = list(terms(joint))
    jobs = PANELS[panel]
    links = []
    for channel in channels:
        group, key = channel.split("/")
        links.append(("component/" + group, channel, Q(weights[channel], SCALE)))
        links.extend((channel, j, model["features"][panel][j][key]) for j in jobs)
    links.extend((j, "suite", 1) for j in jobs)
    return LinearField([*inputs, *channels, *jobs, "suite"], links)


def propagate(field, panel, recipe):
    seeds = {"component/"+g: 1 for g in TERMS if set(g.split("*")) <= set(recipe)
             and "component/"+g in field.nodes}
    out = field.solve(seeds)
    adjoint = field.observe(seeds, {"suite": 1})
    jobs = {j: out[j] for j in PANELS[panel]}
    require(sum(jobs.values()) == out["suite"] == adjoint.value, "field check failed")
    return jobs, {k.split("/")[1]: v for k, v in adjoint.contributions.items()}


def controls(model, recipe, panel):
    """No history of the test cell. Use standard training responses for controls."""
    base = means(model, "standard")
    rates = {}
    for key in CALIBRATORS:
        avg = means(model, "standard", key)
        rates[key] = {j: avg[j] - base[j] for j in base}
    gaps = {key: len(set(recipe) ^ set(TRAIN[key])) for key in CALIBRATORS}
    closest = [k for k, gap in gaps.items() if gap == min(gaps.values())]
    historical = median(sum(r.values()) for r in rates.values())
    stock = means(model, panel)
    chart = {k: {} for k in ("nearest", "sum", "joint")}
    for j in base:
        chart["nearest"][j] = mean(rates[k][j] for k in closest)
        chart["sum"][j] = sum(rates[k][j] for k in recipe)
        chart["joint"][j] = chart["sum"][j]
        for group in ("stack", "reportpair"):
            if set(TRAIN[group][:2]) <= set(recipe):
                chart["joint"][j] += rates[group][j] - sum(rates[c][j] for c in TRAIN[group])
    if panel != "standard":
        # No external modified-build labels. Transport the training suite percentage.
        chart = {method: {j: b*sum(d.values())/sum(base.values()) for j, b in stock.items()}
                 for method, d in chart.items()}
    chart["zero"] = {j: Q(0) for j in stock}
    chart["historical"] = {j: b*historical/sum(base.values()) for j, b in stock.items()}
    return chart


def predictions(model, *, recipes=RECIPES):
    """Calculate every forecast in exact rationals after micro-instruction rounding."""
    forecasts = {}
    for panel in PANELS:
        base = means(model, panel)
        graphs = {"field": graph(model, panel), "exposure": graph(model, panel, False)}
        forecasts[panel] = {}
        for name, recipe in recipes.items():
            changed = controls(model, recipe, panel)
            contribution = {}
            for key, solver in graphs.items():
                changed[key], effects = propagate(solver, panel, recipe)
                if key == "field":
                    contribution = effects
            require(all(base[j] + v > 0 for values in changed.values()
                        for j, v in values.items()), "nonpositive instruction forecast")
            forecasts[panel][name] = {
                "suite_pct": {m: round(float(100 * sum(changed[m].values()) / sum(base.values())),
                                       12) for m in METHODS},
                "delta_instructions": {j: round(float(x), 6) for j, x in changed["field"].items()},
                "by_term": {k: round(float(x), 6) for k, x in contribution.items()},
                "job_pct": {m: {j: round(float(100 * v / base[j]), 12) for j, v in row.items()}
                            for m, row in changed.items()},
            }
    return forecasts
