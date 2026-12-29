# SPDX-License-Identifier: GPL-2.0-only
"""Assemble a fully offline page from the verified catalog and run results."""

import base64
import csv
import gzip
import hashlib
import json
import re
from fields import ROOT


def read(file):
    return json.loads((ROOT / file).read_text())


def rows(file):
    with (ROOT / file).open() as f:
        return list(csv.DictReader(f))


def payload():
    d = json.loads(gzip.decompress((ROOT / "catalog/index.json.gz").read_bytes()))
    for name, meta in d["builds"].items():
        for artifact in ("sort.o", "bzImage"):
            if (
                hashlib.sha256((ROOT / "bin" / name / artifact).read_bytes()).hexdigest()
                != meta["binary"][artifact]
            ):
                raise ValueError("stale binary mapping")
        v = meta["variant"]
        if (
            hashlib.sha256((ROOT / "src" / (v + ".c")).read_bytes()).hexdigest()
            != d["files"][meta["sortFile"]][1]
        ):
            raise ValueError("changed source")
    d.update(
        patches={
            name: (ROOT / "patches" / (name + ".patch")).read_text()
            for name in d["sources"]
            if name != "original"
        },
        timings=read("results/timings.json"),
        routing=read("results/routing.json"),
        archiveCheck=read("results/archive.json"),
        rules=read("results/policy.json"),
        audit=read("results/audit.json"),
        fresh=read("results/fresh.json"),
        stage=read("results/summary.json"),
        forest=read("models/refined.json"),
        prior=read("models/trees.json")["models"],
        correctness=(ROOT / "results/correctness.txt").read_text().strip(),
        guest=rows("results/guests.csv"),
        queries=rows("results/queries.csv"),
    )
    d["timings"].extend(read("results/target/timings.json"))
    hinted = {}
    for line in (ROOT / "logs/targeted.txt").read_text().splitlines():
        if line.startswith("SORTHINT "):
            h, n, a, b, c, s = map(int, line.split()[1:])
            hinted[h, n] = (a, b, c)
    for row in d["guest"]:
        mode = ("ascending", "descending", "custom").index(row["mode"])
        count = hinted[int(row["shape"]), int(row["n"])][mode]
        if count != int(row["adaptive"]):
            raise ValueError("unexpected hint count")
        row["targeted"] = str(count)
    d["routeCases"] = [
        [
            r["family"],
            int(r["n"]),
            r["route"],
            int(r["ordinary"]),
            int(r["hinted"]),
            int(r["routed"]),
        ]
        for r in rows("results/routing.csv")
    ]
    for dataset in ("audit", "fresh"):
        # Keep answers queryable by sample ID. Preserve the unrounded evidence in CSV.
        table = []
        for r in rows("results/" + dataset + ".csv"):
            table.append(
                [
                    r["family"],
                    int(r["n"]),
                    int(r["original"]),
                    int(r["adaptive"]),
                    round(float(r.get("refined") or r["forecast"]), 8),
                    round(float(r["spread"]), 8),
                    int(r["largest_donor"]),
                    round(float(r["weight"]), 8),
                    int(r["seed"]),
                    r.get("cohort") or r["status"],
                ]
            )
        d[dataset + "Rows"] = table
    d["profiles"] = {}
    for b in ("original", "adaptive"):
        runs = []
        for log in sorted((ROOT / "logs/profile").glob(b + "-*.txt")):
            lines = [r for r in log.read_text().splitlines() if r.startswith("SORTBOOT ")]
            if len(lines) != 1:
                raise ValueError("missing boot counter report")
            runs.append({k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", lines[0])})
        d["profiles"][b] = runs
    d["replicate"] = (
        read("results/replay/timings.json")
        if (ROOT / "results/replay/timings.json").exists()
        else []
    )
    if (ROOT / "results/replay/target/timings.json").exists():
        d["replicate"].extend(read("results/replay/target/timings.json"))
    compact = json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode()
    return gzip.compress(compact, compresslevel=7, mtime=0)


def build():
    web = ROOT / "web"
    packed = payload()
    (ROOT / "catalog/lens.json.gz").write_bytes(packed)
    html = (web / "index.html").read_text()
    for marker, name in (
        ("STYLE", "lab.css"),
        ("MODEL", "model.js"),
        ("ENGINE", "engine.js"),
        ("APP", "app.js"),
    ):
        html = html.replace("@@" + marker + "@@", (web / name).read_text())
    html = html.replace("@@BUNDLE@@", base64.b64encode(packed).decode())
    (ROOT / "Kernel-Lens.html").write_text(html)
    print("Built", len(html.encode()), "bytes of offline HTML")


if __name__ == "__main__":
    build()
