"""Build the offline workload explorer from verified paired measurements."""

import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import mean

from ..crossseries import design as cross
from ..forward import design as forward
from ..measurement import replay as instrument
from ..transport.design import ANCHORS, DATA as SECOND, RELEASE
from ..unseen.design import DATA, LAB, RELEASES, require
from ..unseen.records import PANELS, digest, put, read
from ..unseen.scoring import rounded
from ..workloads import design as workloads


HERE = Path(__file__).resolve().parent
EXTRA = {"kbuild": "Compile two external kernel modules", "repack": "Git repack and verify",
         "aio": "Direct I/O with libaio", "ring": "Direct I/O with io_uring",
         "keepalive": "Nginx HTTP keep-alive", "connect": "Nginx new connections",
         "threads": "Hackbench thread scheduling", "netprobe": "Node Exporter network metrics",
         "hostprobe": "Node Exporter host metrics", "fullprobe": "Node Exporter full scrape",
         "pgread": "PostgreSQL 17 lookups", "pgwrite": "PostgreSQL 17 commits",
         "pggroup": "PostgreSQL 17 aggregates", "pgbackup": "PostgreSQL 17 backup and restore"}


def series(records, points, jobs):
    """One point per build, preserving all per-run errors in the summary."""
    cells = defaultdict(list)
    for r in records:
        cells[r["build"]].append(r)
    count = len(records)
    require(count and len(set(map(len, cells.values()))) == 1, "missing repetitions")
    means = {m: mean(r["error_pp"][m] for r in records)
             for m in records[0]["predictions_pct"]}
    job_means = {m: mean(abs(points[r["build"]]["job_pct"][m][j] -
                         (r["job_pct"] if "job_pct" in r else r["observed_jobs_pct"])[j])
                         for r in records for j in jobs) for m in means}
    dots = []
    for name, obs in sorted(cells.items()):
        pred = points[name]
        require(all(r["predictions_pct"] == pred["suite_pct"] for r in obs), "different forecast")
        ordered = sorted(obs, key=lambda v: v["cycle"])
        cycles = [r["cycle"] for r in ordered]
        require(len(cycles) == len(set(cycles)), "repeated cycle for one build")
        runs = [r["measured_pct"] for r in ordered]
        job_runs = [[(r["job_pct"] if "job_pct" in r else r["observed_jobs_pct"])[j]
                     for j in jobs] for r in ordered]
        by_job = [mean((r["job_pct"] if "job_pct" in r else
                        r["observed_jobs_pct"])[j] for r in obs) for j in jobs]
        dots.append({"id": name, "mean": mean(runs), "runs": runs, "actual": by_job,
                     "cycles": cycles, "blocks": [r.get("block") for r in ordered],
                     "jobRuns": job_runs,
                     "prediction": pred["suite_pct"], "byJob": {
                         m: [table[j] for j in jobs] for m, table in pred["job_pct"].items()}})
    return {"n": count, "mae": means, "jobMAE": job_means, "dots": dots, "jobs": jobs}


def additional(folder):
    report, lock = read(folder/"results.json"), read(folder/"lock.json")
    require(all(digest(folder/k) == v for k, v in report["inputs"].items()) and
            lock["files"]["forecasts.json"] == digest(folder/"forecasts.json"),
            "changed job transfer records")
    predictions = read(folder/"forecasts.json")["forecasts"]
    panel = series(read(folder/"pairs.json"), predictions, workloads.JOBS)
    for view, field in (("mae", "suite"), ("jobMAE", "primary")):
        require(all(abs(error-report[field][k]["mae_pp"]) < 1e-8
                    for k, error in panel[view].items()), "different application summary")
    panel["reference"] = {"n": 20, "spread": report["reference_dispersion"]["mae_pp"]}
    for dot in panel["dots"]:
        dot["channels"] = predictions[dot["id"]]["channel_pp"]
    return {"method": "transfer", "panels": {workloads.PANEL: panel},
            "failed": [k for k, ok in report["checks"].items() if not ok],
            "lock": digest(folder/"lock.json")}


def dataset(root=DATA, second=SECOND, third=forward.DATA, fourth=cross.DATA, fifth=workloads.DATA):
    with (LAB/"guest/cases.tsv").open() as stream:
        titles = {r["id"]: r["title"] for r in csv.DictReader(stream, delimiter="\t")
                  if r["id"] != "noop"}
    titles.update(EXTRA)
    require(set(titles) == {j for v in PANELS.values() for j in v}, "missing job titles")
    data = {}
    measured = read(instrument.REPORT)["releases"]
    for release in (*RELEASES, RELEASE, forward.RELEASE, cross.RELEASE):
        is_transport = release == RELEASE
        path = {RELEASE: second, forward.RELEASE: third, cross.RELEASE: fourth}.get(release, root)
        report = read(path / "results.json")
        if release == cross.RELEASE:
            require(all(digest(path/k) == v for k, v in report["inputs"].items()), "altered result")
            lock_hash = digest(path/"cold-lock.json")
            lock = read(path/"update-lock.json")
            require(lock["cold_lock"] == lock_hash and lock["forecasts"] == digest(path/"updated.json"),
                    "different sequential locks")
            forecast = read(path/"updated.json")
        else:
            require(all(digest(path/k) == v for k, v in report["hashes"].items()), "altered result")
            lock_hash = digest(path/"lock.json")
            lock = read(path/"lock.json")
            require(digest(path/"forecasts.json") == (lock["files"]["forecasts.json"]
                    if release not in RELEASES else lock["forecasts_sha256"]), "different forecast lock")
            forecast = read(path/"forecasts.json")
        rows = [r for r in read(path/"pairs.json") if r.get("release", release) == release]
        panels = {}
        method = {RELEASE: "updated", forward.RELEASE: "ensemble", cross.RELEASE: "cold"}.get(
            release, "field")
        for name in [*PANELS, *(["anchors"] if is_transport else [])]:
            panel = "standard" if name == "anchors" else name
            selected = [r for r in rows if r["panel"] == panel and
                        (not is_transport or (r["build"] in ANCHORS) == (name == "anchors"))]
            panels[name] = series(selected, forecast[panel], PANELS[panel])
            measurement = measured[release][panel]
            panels[name]["reference"] = {"n": measurement["references"],
                                         "spread": measurement["reference_pairs"]["mean_pp"]}
            if release in RELEASES and panel == "standard":
                panels[name]["band"] = read(path/"bands.json")["half_widths_pp"]["90"]
            elif release == forward.RELEASE:
                panels[name]["band"] = selected[0]["half_width_pp"]
        require(sum(d["n"] for d in panels.values()) == len(rows), "wrong number of comparisons")
        data[release] = {"method": method, "panels": panels,
                         "failed": [k for k, ok in report["checks"].items() if not ok],
                         "lock": lock_hash}
        if release == cross.RELEASE:
            data[release]["update"] = digest(path/"update-lock.json")
    data[workloads.RELEASE] = additional(fifth)
    extra = {"bundle": "Git bundle and clone", "snapshot": "SQLite backup and restore",
             "ledger": "Redis transactions", "stream": "Compressed CSV round trip"}
    titles.update(extra)
    titles.update({j+"stats": v+" with metrics" for j, v in extra.items()})
    require(set(workloads.JOBS) <= set(titles) and len(titles) == 57, "missing workflow label")
    require(sum(p["n"] for r in data.values() for p in r["panels"].values()) == 902,
            "incomplete study")
    require(sum(len(j) for r in data.values() for p in r["panels"].values()
                for d in p["dots"] for j in d["jobRuns"]) == 20122,
            "incomplete per-cycle measurements")
    return rounded({"titles": titles, "data": data})


def render(payload):
    template = (HERE/"explorer.html.in").read_text()
    raw = json.dumps(payload, allow_nan=False, separators=(",", ":"), ensure_ascii=True)
    require(template.count("@@DATA@@") == 1, "bad template")
    return template.replace("@@DATA@@", raw.replace("<", "\\u003c")).encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=HERE/"Workload-Evidence.html")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    content = render(dataset())
    if args.verify or args.out.exists():
        require(args.out.read_bytes() == content, "explorer differs from records")
    else:
        put(args.out, content)
    print("Verified", args.out.name, len(content), "bytes")
