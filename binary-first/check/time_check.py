"""Time the same fresh archives through a matched numerical contract or a live check."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np

import validate_check as trial
from validate_check import HERE, ITEM, CHECK, RAMP, accepts, child, digest, require
import bench
from time_batch import idle


RAW, REPORT = HERE/"observations.json", HERE/"speed.json"
METHODS = ("python","native","live")
WIDTHS = (1,256)
GROUPS, ROUNDS = 32,5


def sources():
    old = json.loads(trial.RESULT.read_bytes())
    require(old["sources"] == trial.sources() and not old["errors"], "correctness record changed")
    return {key:digest((HERE/key).read_bytes()) for key in
            ("time_check.py","evidence.json","../lab/bench.py","../batch/time_batch.py")}


def schedule():
    for turn in range(ROUNDS):
        for i in bench.order("check-groups",turn,-1,range(GROUPS)):
            for n in bench.order("check-widths",turn,i,WIDTHS):
                for method in bench.order(f"check-methods-{n}",turn,i,METHODS):
                    yield turn,i,n,method


def tasks():
    all_rows = list(trial.chunks(trial.unique()))
    require(len(all_rows) == GROUPS and all(len(v) == 256 for v in all_rows), "short study")
    return {(i,n):trial.inputs(rows[:n]) for i,rows in enumerate(all_rows) for n in WIDTHS}


def dispatch(payload, n, curves, root):
    """Record a real file and process check of each member after acceptance."""
    outputs = 0
    for j in range(n):
        offset = j*ITEM+512
        size = int.from_bytes(payload[offset+96:offset+104],"little")
        binary = payload[offset:offset+size]
        path = root/f"filter-{j+1:03}"
        with path.open("xb") as out:
            out.write(binary)
            os.fchmod(out.fileno(),0o700)
        require(path.read_bytes() == binary, "file differs")
        y = curves[256*j:256*j+256]
        status,actual = child(path,RAMP)
        require(status == 0 and actual == RAMP.translate(y), "different live response")
        outputs += len(actual)
    return outputs


def measure(kind, n, group, root):
    prompt,curves = group
    start = perf_counter_ns()
    data = trial.archive(prompt)
    generated = perf_counter_ns()
    message = curves+data
    if kind == "python":
        require(accepts(message), "reference rejected")
    else:
        require(child(CHECK,message) == (0,b""), "checker rejected")
    checked = perf_counter_ns()
    outputs = 0
    if kind == "live":
        outputs = dispatch(data,n,curves,root)
    end = perf_counter_ns() if outputs else checked
    require(len(data) == n*ITEM+1024 and len(curves) == n*256, "different workload")
    return {"created":generated-start, "checked":checked-start, "total":end-start,
            "outputs":outputs, "archive":digest(data)}


def collect(smoke=False):
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0,{cpu})
    if not smoke:
        idle()
    for width in WIDTHS:
        group = ((trial.EXAMPLE+b"\n")*width,trial.ORACLE*width)
        for method in METHODS:
            with TemporaryDirectory() as root:
                require(subprocess.check_output(["stat","-f","-c","%T",root]).strip() == b"tmpfs",
                        "memory-backed storage required")
                measure(method,width,group,Path(root))
    if smoke:
        print("Two sizes and three endpoints passed on the familiar example.")
        return
    code,cohort = sources(),tasks()
    rows = []
    for t,i,n,kind in schedule():
        if len(rows)%48 == 0:
            idle()
        with TemporaryDirectory() as root:
            row = measure(kind,n,cohort[i,n],Path(root))
        rows.append(dict(turn=t,index=i,width=n,method=kind,**row))
        if len(rows)%96 == 0:
            print(len(rows),"trials complete",flush=True)
    idle()
    return {"sources":code,"cpu":cpu,"python":platform.python_version(),"numpy":np.__version__,
            "machine":platform.machine(), "model":next(row.split(":",1)[1].strip() for row in
             Path("/proc/cpuinfo").read_text().splitlines() if row.startswith("model name")),
            "records":rows}


def match(data):
    require(data["sources"] == sources(), "study code changed")
    rows,groups = data["records"],tasks()
    require([(r["turn"],r["index"],r["width"],r["method"]) for r in rows] == list(schedule()),
            "different schedule")
    # Tie the timed archive digests, order, text and response curves back to
    # the separate correctness report. No generated files enter timed inputs.
    known = {}
    for r in rows:
        token = r["index"],r["width"]
        live = r["method"] == "live"
        require(0 < r["created"] < r["checked"] <= r["total"]
                and live == (r["total"] > r["checked"])
                and r["outputs"] == (r["width"]*len(RAMP) if live else 0)
                and known.setdefault(token,r["archive"]) == r["archive"], "bad record")
    group = sha256()
    for i in range(GROUPS):
        full = trial.archive(groups[i,256][0])
        require(known[i,256] == digest(full) and known[i,1] == digest(full[:ITEM]+bytes(1024)),
                "different archive or first program")
        for raw in (*groups[i,256],full):
            group.update(sha256(raw).digest())
    require(group.hexdigest() == json.loads(trial.RESULT.read_bytes())["additional"]["ordered_sha256"],
            "incorrect timing cohort")
    return {(r["turn"],r["index"],r["width"],r["method"]):r for r in rows}


def summarize(data):
    by = match(data)
    result = {"rounds":ROUNDS,"groups":GROUPS,"distinct":GROUPS*256,
              "filters_checked":sum(r["width"] for r in by.values()),
              "executions":sum(r["width"] for r in by.values() if r["method"] == "live"),
              "execution_bytes":sum(r["outputs"] for r in by.values()),"widths":{}}
    for width in WIDTHS:
        medians = np.array([median(by[t,i,width,"python"]["total"]/by[t,i,width,"native"]["total"]
                                  for t in range(ROUNDS)) for i in range(GROUPS)])
        study = {"median_paired_ratio":round(float(np.median(medians)),6),
                 "faster_groups":int(sum(medians>1)),"methods":{}}
        if width == 256:
            rng = np.random.Generator(np.random.PCG64(645532))
            draws = rng.integers(0,GROUPS,(40000,GROUPS))
            limits = np.quantile(np.median(medians[draws],axis=1), [.025,.975])
            study.update(interval=limits.round(6).tolist(), threshold=1.1,
                         passed=bool(limits[0] > 1.10))
        for method in METHODS:
            rows = [r for r in by.values() if r["method"] == method and r["width"] == width]
            total = [r["total"] for r in rows]
            study["methods"][method] = {
                "median_creation_ms":round(median(r["created"] for r in rows)/1e6,6),
                "median_check_only_ms":round(median(r["checked"]-r["created"] for r in rows)/1e6,6),
                "median_total_ms":round(median(total)/1e6,6),
                "p95_total_ms":round(float(np.quantile(total,0.95))/1e6,6),
                "programs_per_second_at_median":round(width*1e9/median(total),3)}
        result["widths"][str(width)] = study
    return result


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("smoke","record","verify"))
    args = cli.parse_args()
    if args.action == "smoke":
        collect(True)
        raise SystemExit
    if args.action == "record":
        require(not RAW.exists() and not REPORT.exists(), "published timings exist")
        rows = collect()
        with RAW.open("x") as out:
            json.dump(rows,out,separators=(",",":"))
            out.write("\n")
    report = summarize(json.loads(RAW.read_bytes()))
    content = (json.dumps(report,indent=2)+"\n").encode()
    if args.action == "record":
        with REPORT.open("xb") as out:
            out.write(content)
    require(REPORT.read_bytes() == content, "different timing summary")
    print(report)
