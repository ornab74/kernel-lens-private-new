"""Render two small, network-free GitHub figures from the verified comparisons."""

import argparse
from collections import defaultdict
from html import escape
from math import ceil, floor, log10
from statistics import mean, median

from ..forward import design as forward
from ..transport import design as transport
from ..unseen.design import DATA, RELEASES, require
from ..unseen.records import PANELS, digest, put, read
from .study import HERE


INK = "#142f3c"
MUTED = "#445f6d"
TEAL = "#006e65"
BLUE = "#577588"
RUST = "#9d4727"
LINE = "#d4dfdf"
NAMES = {"standard": "Standard", "applications": "Applications",
         "exporter": "Node Exporter", "postgres": "PostgreSQL 17"}
RELEASES_IN_ORDER = (*RELEASES, transport.RELEASE, forward.RELEASE)


class Chart:
    def __init__(self, height, title, subtitle):
        self.lines = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 {height}" '
                      f'width="1080" height="{height}" role="img" aria-labelledby="title desc">',
                      f'<title id="title">{escape(title)}</title><desc id="desc">{escape(subtitle)}</desc>',
                      '<rect width="100%" height="100%" fill="#fafbf9"/>',
                      '<g font-family="Arial,Helvetica,sans-serif" fill="#142f3c">']
        self.rect(0, 0, 1080, 7, INK)
        self.text(36, 54, title, 30, weight=700)
        self.text(36, 86, subtitle, 18, color=MUTED)

    def text(self, x, y, label, size=16, color=INK, weight=400, align="start"):
        self.lines.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" text-anchor="{align}" '
                          f'fill="{color}" font-weight="{weight}">{escape(str(label))}</text>')

    def rect(self, x, y, w, h, fill):
        self.lines.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
                          f'fill="{fill}"/>')

    def line(self, x, y, x2, y2, color=LINE, width=1):
        self.lines.append(f'<path d="M{x:.2f} {y:.2f} L{x2:.2f} {y2:.2f}" fill="none" '
                          f'stroke="{color}" stroke-width="{width}"/>')

    def dot(self, x, y, radius, color, label):
        self.lines.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{color}" '
                          f'stroke="white" stroke-width="1"><title>{escape(label)}</title></circle>')

    def output(self):
        return ("\n".join([*self.lines, "</g></svg>"])+"\n").encode()


def primary(first, second, last):
    standard = first["by_panel"]["standard"]
    transport_new = second["cohorts"]["new"]
    terms = ((standard, "field", "sum", "Composition", "6.12.123 and 6.12.122 · standard suite",
              first["standard_block_bootstrap"]["percentile_95_pp"]),
             (transport_new, "updated", "field", "Earlier release", "6.12.100 · new combinations",
              second["standard_block_gain_95_pp"]["field"]),
             ({"methods": {m: {"mae_pp": v} for m, v in last["macro_mae_pp"].items()},
               "pairs": sum(doc["pairs"] for doc in last["by_panel"].values())},
              "ensemble", "updated", "Newer release", "6.12.124 · four equally weighted suites",
              last["block_gain_95_pp"]["macro"]["updated"]))
    labels = {"sum": "Standalone sum", "field": "Field", "updated": "Updated field",
              "ensemble": "Ensemble", "zero": "Zero change", "historical": "Historical median"}
    chart = Chart(810, "How accurate were the forecasts?",
                  "Mean absolute error in percentage points. Shorter bars indicate more accurate predictions.")
    maximum = max(row["methods"][m]["mae_pp"] for row, model, ref, *_ in terms
                  for m in (model, ref, "zero", "historical"))
    maximum = max(maximum, 1e-8)
    for i, (doc, model, ref, title, subtitle, interval) in enumerate(terms):
        top = 116+198*i
        data = doc["methods"]
        chart.line(36, top, 1044, top)
        chart.text(36, top+32, f"{i+1}   {title}", 22, weight=700)
        chart.text(294, top+32, subtitle, 17, color=MUTED)
        chart.text(1042, top+32, f'{doc["pairs"]} pairs', 17, color=MUTED, align="end")
        for j, m in enumerate((model, ref, "historical", "zero")):
            y = top+67+29*j
            value = data[m]["mae_pp"]
            ink = TEAL if m == model else BLUE
            chart.text(36, y, labels[m], 17, color=ink, weight=700 if j == 0 else 400)
            chart.text(272, y, f"{value:.4f}", 17, align="end", weight=700)
            chart.rect(294, y-13, 742, 13, "#e8eeee")
            chart.rect(294, y-13, 742*value/maximum, 13, ink)
        gain = data[ref]["mae_pp"] - data[model]["mae_pp"]
        chart.text(36, top+182, f'Error reduction against {labels[ref].lower()}',
                   16, color=MUTED)
        label = f"{gain:+.6f}" if 0 < abs(gain) < .0001 else f"{gain:+.4f}"
        chart.text(493, top+182, f"{label} pp", 17, color=TEAL if gain > 0 else RUST,
                   weight=700, align="end")
        chart.text(1042, top+182, f"95% block interval   [{interval[0]:+.4f}, {interval[1]:+.4f}] pp",
                   17, align="end")
    chart.line(36, 713, 1044, 713)
    chart.text(36, 745, "Each row uses its own registered test population. Positive reductions favor the study model.", 17)
    chart.text(36, 774, "The final study also requires improvement over the reprofiled field. See the report for all comparisons.", 16, MUTED)
    return chart.output()


def scale(numbers):
    """Give each suite enough horizontal space to show variation around zero."""
    lo, hi = min([0., *numbers]), max([0., *numbers])
    pad = .09*max(hi-lo, .01)
    lo, hi = lo-pad, hi+pad
    place = 10**floor(log10((hi-lo)/4))
    step = min(k*place for k in (1, 2, 2.5, 5, 10) if k*place >= (hi-lo)/4)
    return lo, hi, [i*step for i in range(ceil(lo/step), floor(hi/step)+1)]


def effects(series):
    chart = Chart(1100, "What changed in the guests?",
                  "Each dot is one build’s mean paired change in kernel instructions. Negative values indicate less work.")
    for i, p in enumerate(PANELS):
        top = 114+223*i
        data = series[p]
        lo, hi, ticks = scale([v for row in data.values() for v in row.values()])

        def x(v):
            return 210+(v-lo)*681/(hi-lo)

        chart.line(36, top, 1044, top)
        chart.text(36, top+30, NAMES[p], 21, weight=700)
        chart.text(1042, top+30, "Median", 15, color=MUTED, align="end")
        for tick in ticks:
            chart.line(x(tick), top+48, x(tick), top+184, INK if tick == 0 else LINE, 1.5)
            chart.text(x(tick), top+206, f"{tick:g}%", 15, color=MUTED, align="middle")
        for k, v in enumerate(RELEASES_IN_ORDER):
            y = top+66+k*34
            obs = sorted(data[v].items(), key=lambda pair: pair[1])
            middle = median(value for _, value in obs)
            chart.text(36, y+5, v, 17, weight=700)
            chart.text(165, y+5, f"n={len(obs)}", 15, color=MUTED, align="end")
            chart.line(x(obs[0][1]), y, x(obs[-1][1]), y, BLUE)
            for j, (name, value) in enumerate(obs):
                chart.dot(x(value), y+(j%3-1)*4.3, 4.5, TEAL if value <= 0 else RUST,
                          f"{v} · {name} · {value:+.4f}%")
            chart.text(1042, y+5, f"{middle:+.3f}%", 17, weight=700, align="end")
    chart.line(36, 1008, 1044, 1008)
    chart.text(36, 1040, "Axes vary by suite. Lines span the observed builds. The six repeated 6.12.100 anchors are excluded.", 16)
    chart.text(36, 1069, "The jobs ran in x86-64 QEMU TCG guests. Native latency and throughput require separate measurements.", 16, MUTED)
    return chart.output()


def figures():
    folders = (DATA, transport.DATA, forward.DATA)
    reports = [read(f/"results.json") for f in folders]
    measurements = {p: defaultdict(lambda: defaultdict(list)) for p in PANELS}
    for f, doc, release in zip(folders, reports, (None, transport.RELEASE, forward.RELEASE), strict=True):
        require(all(digest(f/k) == h for k, h in doc["hashes"].items()), "altered figure inputs")
        for row in read(f/"pairs.json"):
            if row.get("anchor", False):
                continue
            value = row["measured_pct"]
            measurements[row["panel"]][release or row["release"]][row["build"]].append(value)
    series = {p: {v: {k: mean(x) for k, x in d.items()} for v, d in sub.items()}
              for p, sub in measurements.items()}
    require([len(series["standard"][v]) for v in RELEASES_IN_ORDER] == [24, 24, 24, 38]
            and all(len(series[p][v]) == 6 for p in PANELS if p != "standard"
                    for v in RELEASES_IN_ORDER), "incomplete plotted builds")
    return {"forecast-error.svg": primary(*reports), "guest-work.svg": effects(series)}


def run(verify):
    for name, content in figures().items():
        path = HERE/"results"/name
        if verify or path.exists():
            require(path.read_bytes() == content, "different figure "+name)
        else:
            put(path, content)
        print("Verified", name, len(content), "bytes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    run(**vars(cli.parse_args()))
