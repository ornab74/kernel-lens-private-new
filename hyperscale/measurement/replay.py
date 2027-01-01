"""Check measurement boundaries and estimate ordinary variation from raw guests."""

import argparse
from base64 import b64decode
from collections import defaultdict
import csv
from hashlib import sha256
from itertools import permutations
from math import ceil
from pathlib import Path
from statistics import mean, median

from ..crossseries import design as cross
from ..forward import design as forward
from ..transport import design as second
from ..unseen import design as first
from ..unseen.design import LAB, fingerprint, require
from ..unseen.records import PANELS, digest, path_for, read, unpack, write_or_verify
from ..unseen.scoring import rounded
from ..workloads import design as workflows


ROOT = Path(__file__).resolve().parent
REPORT = ROOT/"results/intervals.json"
STUDIES = {**dict.fromkeys(first.RELEASES, first), second.RELEASE: second,
           forward.RELEASE: forward, cross.RELEASE: cross}
HISTORICAL = {"marker-intervals-01/p02-base": "applications",
              "formatter-g05-marker-01/group-05-base": "standard"}


def parse(serial, counters, jobs):
    lines = [s.split() for s in serial.decode().splitlines() if s.startswith("RESULT ")]
    values = list(csv.reader(counters.decode().splitlines()))
    require([row[1] for row in lines] == ["noop", *jobs] and len(lines) == len(values),
            "changed interval population")
    out = {}
    for idx, (result, csv_row) in enumerate(zip(lines, values, strict=True), 1):
        require(len(result) == 9 and result[2] == "0" and len(csv_row) == 3, "invalid result")
        n, k, u = map(int, csv_row)
        t, name = int(result[3]), result[1]
        require(n == idx and min(u, k) >= 100 and t > 0, "bad counter row")
        # Exact integer comparison in hundredths of one virtual nanosecond.
        remaining = 101*t+100000000-200*(k+u)
        size_ok = 100000 <= u <= 500000 if name == "noop" else u >= 1000000
        out[name] = {"kernel": k, "user": u, "slack_ns": remaining/100, "size_ok": size_ok}
    return out


def rejected():
    records = {}
    for name, panel in HISTORICAL.items():
        folder = LAB/"rejected"/name
        serial, counters = folder/"serial.txt", folder/"counters.csv"
        trial = parse(serial.read_bytes(), counters.read_bytes(), PANELS[panel])
        require(not trial["noop"]["size_ok"] and trial["noop"]["slack_ns"] < 0,
                "failed to detect historical mismatch")
        records[name] = {"serial_sha256": digest(serial), "counters_sha256": digest(counters),
                         "initial": trial["noop"], "size_flags": sum(not r["size_ok"]
                                                                     for r in trial.values())}
    return records


def current_rejections():
    """Replay the checks on the retained failed streams without admitting a value."""
    records = {}
    for study in (first, second, forward):
        for file in sorted((study.DATA/"diagnostics").glob("*.json")):
            record = read(file)
            row = record["assignment"]
            location = study.DATA/record["rejection"]
            require(location.resolve().is_relative_to((study.DATA/"failures").resolve())
                    and digest(location) == record["rejection_sha256"], "wrong rejected attempt")
            serial = unpack(location.read_bytes(), row, ("serial.txt",))["serial.txt"]
            raw = b64decode(record["counters_csv"], validate=True)
            require(sha256(raw).hexdigest() == record["counter_sha256"] and
                    sha256(serial).hexdigest() == record["serial_sha256"], "wrong failed stream")
            result = {"assignment": row, "sha256": digest(file)}
            try:
                items = parse(serial, raw, PANELS[row["panel"]])
                result.update(initial=items["noop"], size_flags=sum(not r["size_ok"] for r in items.values()),
                              time_flags=sum(r["slack_ns"] < 0 for r in items.values()))
            except (ValueError, UnicodeError, IndexError, csv.Error):
                result["incomplete_or_invalid_stream"] = True
            records[record["serial_sha256"]] = result
    return records


def magnitudes(values):
    samples = sorted(values)
    n = len(samples)
    require(n > 0, "empty dispersion sample")
    return {"ratios": n, "mean_pp": mean(samples), "median_pp": median(samples),
            "p95_pp": samples[ceil(.95*n)-1], "worst_pp": samples[-1]}


def difference(x, y):
    return 100*abs(x-y)/y


def dispersion(groups):
    require(all(len(g) >= 2 for g in groups.values()), "missing repeated guest")
    return magnitudes(difference(a, b) for g in groups.values() for a, b in permutations(g, 2))


def panel(rows, files, *, jobs=None):
    row0 = rows[0]
    panel, version = row0["panel"], row0["release"]
    jobs = PANELS[panel] if jobs is None else jobs
    work, users, ref = {}, defaultdict(dict), {}
    clean, changed, matched = defaultdict(list), defaultdict(list), []
    minimum, low, high = None, None, None
    for row in rows:
        require(row["panel"] == panel and row["release"] == version, "mixed measurement cohort")
        name = path_for(Path(), row).name
        serial, csv_data = files(row)
        values = parse(serial, csv_data, jobs)
        for job, line in values.items():
            require(line["size_ok"] and line["slack_ns"] >= 0, "interval outside original limits")
            slack = (line["slack_ns"], name, job)
            minimum = slack if minimum is None else min(minimum, slack)
            users[job][name] = line["user"]
            if job == "noop":
                low = line["user"] if low is None else min(low, line["user"])
                high = line["user"] if high is None else max(high, line["user"])
        total = sum(values[j]["kernel"] for j in jobs)
        require((row["block"], row["build"]) not in work, "repeated row")
        work[row["block"], row["build"]] = total
        if row["build"] == "reference":
            ref[row["block"]] = total
            clean[row["cycle"]].append(total)
        else:
            changed[row["build"]].append(total)
    for (block, build), total in sorted(work.items()):
        if build != "reference":
            matched.append(difference(total, ref[block]))
    distances = []
    for job, counts in users.items():
        middle = median(counts.values())
        distances.extend((max(v/middle, middle/v), f, job) for f, v in counts.items())
    factor, name, job = max(distances)
    return {"guests": len(rows), "references": len(ref), "comparisons": len(matched),
            "intervals": len(distances), "control_user_range": [low, high],
            "tightest": {"slack_ns": minimum[0], "file": minimum[1], "job": minimum[2]},
            "max_userspace_factor": {"factor": factor, "file": name, "job": job},
            "review": [{"factor": f, "file": filename, "job": k}
                       for f, filename, k in sorted(distances, reverse=True) if f > 4],
            "reference_pairs": dispersion(clean), "repeat_pairs": dispersion(changed),
            "assigned_absolute_effect": magnitudes(matched)}


def analysis():
    consumed, reports = {}, {}
    accepted = {study: read(study.DATA/"trial-hashes.json") for study in set(STUDIES.values())}
    for version, study in STUDIES.items():
        def load(row):
            raw = path_for(study.DATA, row).read_bytes()
            packet = unpack(raw, row)
            token = fingerprint([read(study.DATA/"builds"/version/(row["build"]+".json"))
                                 ["binary"]["image"],
                                 {k: sha256(packet[k]).hexdigest() for k in ("counters.csv", "serial.txt")}])
            key = sha256(raw).hexdigest()
            require(token not in consumed and accepted[study][token] == key,
                    "reused or unregistered guest")
            consumed[token] = key
            return packet["serial.txt"], packet["counters.csv"]

        reports[version] = {p: panel(first.schedule(version, p) if study is first else
                                    study.schedule(p), load) for p in PANELS}
    all_panels = [p for items in reports.values() for p in items.values()]
    sizes = {k: sum(t[k] for t in all_panels) for k in ("guests", "references", "comparisons",
                                                        "intervals")}
    require(sum(map(len, accepted.values())) == len(consumed) == sizes["guests"] == 1096
            and sizes["comparisons"] == 842 and sizes["intervals"] == 25256+1096,
            "missing evaluation evidence")
    return rounded({"schema": 1, "files_sha256": fingerprint(consumed), "counts": sizes,
                    "historical": rejected(), "retained_rejections": current_rejections(),
                    "releases": reports,
                    "review_intervals": sum(len(t["review"]) for t in all_panels)})


def extended():
    """Use the same checks on the additional workflows in a separate population."""
    root = workflows.DATA
    seen = set()
    registered = read(root/"trial-hashes.json")

    def load(row):
        location = path_for(root, row)
        raw = location.read_bytes()
        packet = unpack(raw, row)
        image = read(root/"builds"/row["release"]/(row["build"]+".json"))["binary"]["image"]
        token = fingerprint([image, {k: sha256(packet[k]).hexdigest() for k in
                                    ("counters.csv", "serial.txt")}])
        require(token not in seen and registered[token] == sha256(raw).hexdigest(),
                "duplicate or altered application evidence")
        seen.add(token)
        return packet["serial.txt"], packet["counters.csv"]

    audit = panel(workflows.schedule(), load, jobs=workflows.JOBS)
    require(len(seen) == len(registered) == 80 and audit["intervals"] == 720 and
            audit["comparisons"] == 60, "wrong population of new jobs")
    return rounded(audit)


def run(verify):
    doc = analysis()
    doc["extended_workflows"] = extended()
    write_or_verify(REPORT, doc, verify)
    print("Independent measurement replay", doc["counts"], "review flags", doc["review_intervals"])
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    run(cli.parse_args().verify)
