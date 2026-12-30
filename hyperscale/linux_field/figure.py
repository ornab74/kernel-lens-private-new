"""Render the eight frozen forecasts and measured changes for the README."""

import argparse
from math import ceil, floor
from pathlib import Path
from xml.sax.saxutils import escape

from .extract import read, require
from .study import HERE


def chart(scores):
    rows = scores["rows"]
    history = rows[0]["predictions_pct"]["historical_median"]
    require(len(rows) == 8 and all(row["predictions_pct"]["historical_median"] == history
                                  for row in rows), "expected eight paired forecasts")
    values = [history, *(r["observed_pct"] for r in rows),
              *(r["predictions_pct"]["field"] for r in rows)]
    lo = floor(min(values)*100 - 1) / 100
    hi = ceil(max(values)*100 + 1) / 100
    ink, quiet, blue, rust = "#142938", "#425669", "#02699b", "#ad470f"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 940 516" width="940" height="516"',
        ' role="img" aria-labelledby="title desc">',
        '<title id="title">Eight predictions of the change in guest kernel instructions</title>',
        '<desc id="desc">Circles mark actual changes and squares mark forecasts. '
        'The dashed line is the historical median. The last columns give absolute errors '
        'in percentage points.</desc>',
        '<rect width="940" height="516" fill="#ffffff"/>',
        '<g font-family="DejaVu Sans, sans-serif" style="font-variant-numeric:tabular-nums">',
    ]

    def label(x, y, value, size=14, color=ink, anchor="start", bold=False):
        weight = 700 if bold else 400
        parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
                     f'text-anchor="{anchor}" font-weight="{weight}">{escape(value)}</text>')

    def xpos(value):
        return round(96 + 535 * (value - lo) / (hi - lo), 2)

    def point(x, y, actual):
        if actual:
            parts.append(f'<circle cx="{x}" cy="{y}" r="5.5" fill="{ink}"/>')
        else:
            parts.append(f'<rect x="{x-5}" y="{y-5}" width="10" height="10" fill="{blue}"/>')

    label(26, 33, "Change in kernel instructions per suite", 21, bold=True)
    label(26, 58, "Linux 6.12.123    /    tuned relative to base    /    35 workloads", 14, quiet)
    point(32, 87, True)
    label(48, 92, "Measured")
    point(166, 87, False)
    label(180, 92, "Field forecast", color=blue)
    parts.append(f'<path d="M326 87h27" stroke="{rust}" stroke-width="2" stroke-dasharray="5 3"/>')
    label(362, 92, f"Historical median  {history:.4f}%", color=rust)
    label(47, 130, "Pair", color=quiet, anchor="middle")
    label(792, 107, "Absolute error (pp)", 14, quiet, "middle", True)
    label(739, 130, "Field", 14, blue, "middle")
    label(848, 130, "Median", 14, rust, "middle")
    for i in range(5):
        tick = lo + (hi - lo)*i/4
        x = xpos(tick)
        parts.append(f'<path d="M{x} 140v304" stroke="#dde6ec"/>')
        label(x, 130, f"{tick:.3f}%", 13, quiet, "middle")
    parts.append(f'<path d="M{xpos(history)} 140v304" stroke="{rust}" '
                 'stroke-width="2" stroke-dasharray="5 4"/>')
    for i, row in enumerate(rows):
        y = 159 + 38*i
        label(47, y+5, f"{i+1:02d}", color=quiet, anchor="middle")
        a, b = xpos(row["observed_pct"]), xpos(row["predictions_pct"]["field"])
        parts.append(f'<path d="M{a} {y-5}L{b} {y+5}" stroke="#8298ac" stroke-width="2"/>')
        point(a, y-5, True)
        point(b, y+5, False)
        for x, key, color in [(739, "field", blue), (848, "historical_median", rust)]:
            label(x, y+5, f'{row["errors_pp"][key]:.5f}', 15, color, "middle")
    parts.append('<rect x="18" y="452" width="904" height="48" rx="5" fill="#edf4f7"/>')
    label(30, 482, "Mean absolute error in percentage points", 15, bold=True)
    mae = scores["summary"]["mae_pp"]
    label(739, 482, f'{mae["field"]:.5f}', 15, blue, "middle", True)
    label(848, 482, f'{mae["historical_median"]:.5f}', 15, rust, "middle", True)
    return "\n".join([*parts, "</g>", "</svg>", ""])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dest", type=Path, nargs="?", default=HERE / "results")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    svg = chart(read(args.dest / "scores.json"))
    out = args.dest / "forecasts.svg"
    if args.verify or out.exists():
        require(out.read_text() == svg, "forecast plot differs from scores")
    else:
        with out.open("x") as stream:
            stream.write(svg)
