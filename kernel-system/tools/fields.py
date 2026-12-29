#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Resolve kernel profile names conservatively and aggregate workload fields."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
import tarfile
from provenance import ROOT, digest, load_gz, write_gz
from run import cases


def resolve(raw, functions, symbols):
    # Linux 6.12 kernel/trace/ftrace.c emits %-30.30s. At a collision, do
    # not choose a source file or make a function-specific performance claim.
    headers = defaultdict(list)
    for name in functions:
        headers[name[:30]].append(name)
    linked = defaultdict(list)
    for name, file, line, size, binding, mod in symbols:
        if not mod:
            linked[name].append((file, line))
    counts, missing, locations = {}, {}, {}
    for job, text in raw.items():
        totals, others = Counter(), Counter()
        for row in text.splitlines():
            m = re.fullmatch(r"\s*(\S+)\s+([0-9]+)\s*", row)
            if not m:
                if row.strip() and not row.lstrip().startswith(("Function", "----")):
                    raise ValueError(row)
                continue
            short, value = m.groups()
            names = headers[short]
            if len(names) != 1:
                others[short] += int(value)
                continue
            name = names[0]
            totals[name] += int(value)
            matches = linked.get(name, [])
            if len(matches) == 1 and matches[0][0]:
                locations[name] = matches[0]
        if sum(totals.values()) < 100:
            raise ValueError("too few hits for " + job)
        counts[job], missing[job] = dict(totals), dict(others)
    return counts, missing, locations


def fields(build, profile, dest):
    table = load_gz(build / "index.json.gz")
    meta = json.loads((build / "build.json").read_text())
    trial = json.loads((profile / "trial.json").read_text())
    data = profile / "profiles.tar.gz"
    if trial["image"] != meta["image"] or digest(data) != trial["artifacts"][data.name]:
        raise ValueError("profile binary mismatch")
    with tarfile.open(data, "r:gz") as tar:
        functions = [r.split()[0] for r in tar.extractfile("functions").read().decode().splitlines()
                     if r.split()]
        raw = {c: tar.extractfile(c + ".trace").read().decode() for c in trial["cases"]}
    counts, unknown, loc = resolve(raw, functions, table["symbols"])
    coverage = Counter()
    totals = Counter()
    per_job = {}
    for c, hits in counts.items():
        coverage.update(hits.keys())
        totals.update(hits)
        per_job[c] = {"names": len(hits), "calls": sum(hits.values()),
                      "unresolved_calls": sum(unknown[c].values()),
                      "mapped": len(set(hits) & set(loc))}
    by_sub = defaultdict(lambda: {"names": 0, "calls": 0, "files": set(), "jobs": set()})
    for name, (path, line) in loc.items():
        key = path.split("/")[0]
        row = by_sub[key]
        row["names"] += 1
        row["calls"] += totals[name]
        row["files"].add(path)
        row["jobs"].update(c for c in counts if name in counts[c])
    for row in by_sub.values():
        for key in ("files", "jobs"):
            row[key] = len(row[key])
    summary = dict(image=meta["image"], available_entries=len(functions),
                   unique_available=len(set(functions)), seen_names=len(coverage),
                   mapped_names=len(loc), mapped_files=len(set(p for p, line in loc.values())),
                   calls=sum(totals.values()), unresolved_calls=sum(sum(m.values()) for m in unknown.values()),
                   by_subsystem=by_sub, cases=per_job)
    dest.mkdir(parents=True, exist_ok=True)
    write_gz(dest / "fields.json.gz", dict(counts=counts, unresolved=unknown, loc=loc,
                                            available=sorted(set(functions))))
    (dest / "coverage.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    with (dest / "hot.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(["name", "calls", "workloads", "file", "line"])
        for name, n in totals.most_common():
            w.writerow([name, n, coverage[name], *loc.get(name, ("", ""))])
    print(meta["image"][:12], "observed", summary["seen_names"], "unique names in",
          summary["mapped_files"], "mapped files,", summary["unresolved_calls"], "ambiguous hits")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for key in ("build", "profile", "dest"):
        ap.add_argument(key, type=Path)
    fields(**vars(ap.parse_args()))
