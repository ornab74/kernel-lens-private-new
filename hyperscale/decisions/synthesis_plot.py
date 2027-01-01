"""A shared linear scale and a portable table for the primary contrasts."""

import csv
from html import escape
from io import StringIO
from math import ceil, floor, log10


NAMES = {
    "unseen": ("6.12.123 and .122", "Field", "standard"),
    "transport": ("6.12.100", "Updated field", "new recipes"),
    "forward": ("6.12.124", "Ensemble", "four suites"),
    "crossseries": ("6.14.11", "Cold model", "four suites"),
    "workloads": ("6.13.12", "Transfer model", "eight jobs"),
}
BASELINES = {"sum": "Standalone sum", "field": "Frozen field", "reprofiled": "Reprofiled field",
             "updated": "Updated field", "refit": "Refitted ensemble", "zero": "Zero change"}


def entries(values, design):
    for study, model, contrasts, *_ in design:
        release, label, target = NAMES[study]
        info = values[study]
        for base in contrasts:
            name = "Reprofiled field" if study == "workloads" and base == "field" else BASELINES[base]
            yield (release, label, target, name, info, model, base, info["contrasts"][base])


def table(rows):
    output = StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["linux", "model", "endpoint", "comparator", "pairs", "blocks", "model_mae_pp",
                     "comparator_mae_pp", "zero_mae_pp", "historical_mae_pp", "gain_pp",
                     "relative_gain_pct", "low_95_pp", "high_95_pp", "low_99_375_pp",
                     "high_99_375_pp", "omit_one_min_pp", "omit_one_max_pp",
                     "single_block_sensitive", "failed_study_checks"])
    for r, name, endpoint, baseline, info, m, b, diff in rows:
        scores = info["mae_pp"]
        writer.writerow([r, name, endpoint, baseline, info["pairs"], info["blocks"], scores[m],
                         scores[b], scores["zero"], scores["historical"], diff["gain_pp"],
                         diff["relative_gain_pct"], *diff["interval_95_pp"],
                         *diff["interval_99_375_pp"], *diff["omit_one_block_pp"],
                         diff["single_block_sensitive"], " | ".join(info["misses"])])
    return output.getvalue().encode()


def figure(rows):
    # Include the point even when a skewed percentile interval excludes it.
    limits = [0., *(v for *_, d in rows for v in [d["gain_pp"], *d["interval_99_375_pp"]])]
    unit = max(.0001, (max(limits)-min(limits))/5)
    order = 10**floor(log10(unit))
    step = next(m*order for m in (1, 2, 2.5, 5, 10) if m*order >= unit)
    lower = min(-1, floor(min(limits)/step))
    upper = max(1, ceil(max(limits)/step))
    def coord(value):
        return round(448+392*(value/step-lower)/(upper-lower), 2)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 736" '
           'width="1160" height="736" role="img" aria-labelledby="title desc">',
           '<title id="title">Change in forecast error across five Linux studies</title>',
           '<desc id="desc">Each dot compares a model with a prespecified control. '
           'Positive gains favor the model. The adjacent columns give numeric values. '
           'The CSV gives every point and both intervals.</desc>',
           '<rect width="1160" height="736" rx="14" fill="#f8fafc"/>',
           '<g font-family="DejaVu Sans, sans-serif" fill="#15283d">']

    def text(x, y, value, size=14, weight=400, anchor="start", color="#15283d"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
                   f'text-anchor="{anchor}" fill="{color}">{escape(value)}</text>')

    def line(x, y, right, end, color, width=1):
        svg.append(f'<line x1="{x}" y1="{y}" x2="{right}" y2="{end}" stroke="{color}" '
                   f'stroke-width="{width}" stroke-linecap="round"/>')

    text(30, 40, "How much forecast error did each model remove?", 25, 700)
    text(30, 70, "Comparator MAE minus model MAE in percentage points. Positive gains favor the model.",
         16, color="#38536c")
    for x, name in ((30, "LINUX  /  ENDPOINT"), (220, "MODEL  /  COMPARATOR"),
                    (882, "GAIN"), (976, "99.375% INTERVAL")):
        text(x, 116, name, 13, 700, color="#38536c")
    for tick in range(lower, upper+1):
        x = coord(tick*step)
        line(x, 134, x, 637, "#7893a4" if tick == 0 else "#d7e3eb", 2 if tick == 0 else 1)
        text(x, 116, f"{tick*step:.5g}", 13, 600, "middle", "#38536c")
    for j, (release, model, target, baseline, _, _, _, d) in enumerate(rows):
        y = 164+63*j
        line(30, y-32, 1130, y-32, "#d7e3eb")
        text(30, y-3, release, 15, 700)
        text(30, y+18, target, 14, color="#506b82")
        text(220, y-3, model, 15, 700)
        text(220, y+18, "vs "+baseline, 14, color="#506b82")
        low, high = d["interval_99_375_pp"]
        x1, x2 = d["interval_95_pp"]
        value = d["gain_pp"]
        color = "#08766f" if low > 0 else "#b54022" if high < 0 else "#475a78"
        line(coord(low), y, coord(high), y, color, 2)
        for v in (low, high):
            line(coord(v), y-5, coord(v), y+5, color, 2)
        line(coord(x1), y, coord(x2), y, color, 6)
        svg.append(f'<circle cx="{coord(value)}" cy="{y}" r="6" fill="{color}" '
                   'stroke="white" stroke-width="1.5"/>')
        number = f"{value:+.6f}" if 0 < abs(value) < .0001 else f"{value:+.4f}"
        text(909, y+5, number, 14 if len(number)>7 else 15, 700, "middle", color)
        text(1048, y+5, f"[{low:+.4f}, {high:+.4f}]", 14, 400, "middle")
    line(30, 637, 1130, 637, "#ccdbe5")
    text(30, 670, "Thick lines show 95% intervals. Thin lines adjust for eight comparisons. "
         "Each resample keeps shared controls together.", 15, 500)
    text(30, 701, "These intervals describe the tested workloads in one virtual lab. "
         "The studies use different loss definitions and training data.", 15, color="#38536c")
    return ("\n".join(svg)+"\n</g></svg>\n").encode()


def render(values, design):
    rows = list(entries(values, design))
    return {"contrasts.csv": table(rows), "contrasts.svg": figure(rows)}
