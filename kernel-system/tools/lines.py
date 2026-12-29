#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Import real Linux debugfs gcov data and prepare GCC 14 arc feedback."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import csv
import gzip
import hashlib
import json
import os
import re
import struct
import subprocess
import tarfile

from provenance import ROOT, digest, write_gz, load_gz
from run import cases
from surface import read, save, tag


def unpack(raw, obj, dest):
    if "coverage.tar.gz" not in raw.name:
        raise ValueError("use a coverage export")
    reports = {}
    with tarfile.open(raw, "r:gz") as stream:
        for m in stream:
            if (not m.isfile() or m.size > 16 * 1024**2 or ".." in Path(m.name).parts
                    or not m.name.endswith(".gcda") or Path(m.name).is_absolute()):
                raise ValueError("invalid coverage member")
            path = Path(m.name)
            # Match the longest suffix that names a real translation unit.
            matches = [Path(*path.parts[i:]) for i in range(len(path.parts))
                       if (obj / Path(*path.parts[i:])).with_suffix(".gcno").is_file()]
            if not matches:
                raise ValueError("no corresponding compiler notes for " + str(path))
            key = matches[0]
            if key in reports:
                raise ValueError("duplicate unit")
            data = stream.extractfile(m).read()
            notes = (obj / key).with_suffix(".gcno")
            with notes.open("rb") as f:
                header = f.read(12)
            if data[:4] != b"adcg" or header[:4] != b"oncg" or data[4:12] != header[4:12]:
                raise ValueError("profile and notes are from different compilations: " + str(key))
            out = dest / key
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            localnotes = out.with_suffix(".gcno")
            if not localnotes.exists():
                localnotes.symlink_to(notes.resolve())
            if localnotes.resolve() != notes.resolve():
                raise ValueError("wrong compiler notes link")
            reports[key] = dict(raw=hashlib.sha256(data).hexdigest(), notes=digest(notes))
    return reports


def arcs(data):
    # Linux 6.12 GCC >= 12 emits lengths in bytes, with zero file checksum.
    if data[:8] != b"adcg*24B" or data[12:16] != bytes(4):
        raise ValueError("expected Linux gcov export, GCC 14.2, little-endian")
    off = 16
    while off < len(data):
        code, size = struct.unpack_from("<II", data, off)
        off += 8
        if off + size > len(data):
            raise ValueError("partial counter record")
        if code == 0x01A10000:
            if size % 8:
                raise ValueError("bad gcov arc length")
            yield from struct.unpack_from("<" + str(size//8) + "Q", data, off)
        elif code != 0x01000000:
            raise ValueError("unexpected non-arc record " + hex(code))
        off += size


def prepare(trial, raw, notes, work, target, report):
    expected = [v["id"] for v in cases() if v["split"] == "train"]
    if list(trial["cases"]) != expected:
        raise ValueError("compiler training requires exactly the registered training subset")
    files = unpack(raw, notes, work)
    peak = 0
    meta = {}
    for rel, record in files.items():
        counts = list(arcs((work / rel).read_bytes()))
        hi = max(counts, default=0)
        peak = max(peak, hi)
        if hi:
            meta[str(rel)] = dict(record, peak=hi, nonzero=sum(c > 0 for c in counts),
                                  total=len(counts))
    if not 0 < peak < (1 << 32):
        raise ValueError("invalid peak for object summary")
    # GCC's profile reader ignores counters without a run summary. Kernel
    # exports omit it. One single boot, one reset, max observed arc count.
    # No edge counters are changed, inferred, or extrapolated.
    summary = struct.pack("<4I", 0xA1000000, 8, 1, peak)
    for rel, info in meta.items():
        data = (work / rel).read_bytes()
        new = data[:16] + summary + data[16:] + bytes(4)
        assert new[:16] + new[32:-4] == data
        out = target / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(new)
        info["feedback"] = digest(out)
    record = dict(schema=1, image=trial["image"], trial=tag(trial), cases=expected,
                  peak_arc=peak, exported=len(files), active=len(meta), files=meta)
    save(report, record)
    print("Prepared", len(meta), "active translation units from", len(files),
          "files. Largest measured arc", peak, flush=True)


def gcov_job(args):
    rel, work, src, obj = args
    cmd = subprocess.run(["gcov", "-b", "-c", "-j", "-t", str(rel)],
                         cwd=work, capture_output=True, text=True, errors="replace",
                         env=dict(os.environ, LC_ALL="C"))
    if cmd.returncode or cmd.stderr:
        raise ValueError(f"gcov: {rel}: {cmd.stderr[:500]}")
    doc = json.loads(cmd.stdout)
    result = {}
    for entry in doc["files"]:
        p = Path(entry["file"])
        if not p.is_absolute():
            p = Path(doc["current_working_directory"]) / p
        p = Path(os.path.normpath(p))
        if not p.is_relative_to(src):
            continue
        file = p.relative_to(src).as_posix()
        data = result.setdefault(file, {})
        for row in entry["lines"]:
            line = int(row["line_number"])
            if line < 1:
                continue
            acc = data.setdefault(line, [0, 0, 0])
            acc[0] += int(row["count"])
            acc[1] += len(row["branches"])
            acc[2] += sum(o["count"] > 0 for o in row["branches"])
    return result


def coverage(raw, obj, src, work, dest, jobs, recorded_src=None):
    reports = unpack(raw, obj, work)
    rows = defaultdict(dict)
    with ThreadPoolExecutor(jobs) as pool:
        for i, part in enumerate(pool.map(gcov_job, ((r, work, recorded_src or src, obj) for r in reports)), 1):
            for file, lines in part.items():
                for line, values in lines.items():
                    acc = rows[file].setdefault(line, [0, 0, 0])
                    for j in range(3):
                        acc[j] += values[j]
            if i % 500 == 0:
                print("Indexed", i, "translation units", flush=True)
    files = {}
    release = load_gz(ROOT / "config/release.json.gz")["files"]
    for path, lines in sorted(rows.items()):
        if path not in release or (src is not None and digest(src / path) != release[path][1]):
            raise ValueError("instrumented source does not match release")
        files[path] = [len(lines), sum(v[0] > 0 for v in lines.values()),
                       sum(v[1] for v in lines.values()), sum(v[2] for v in lines.values())]
    totals = [sum(v[i] for v in files.values()) for i in range(4)]
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / "line-coverage.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["path", "measurable_lines", "hit_lines", "branch_edges", "hit_edges"])
        for path, info in files.items():
            writer.writerow([path, *info])
    packed = {p: [[l, *v] for l, v in sorted(lines.items())] for p, lines in rows.items()}
    write_gz(dest / "line-counts.json.gz", packed)
    summary = dict(image=read(raw.parent / "trial.json")["image"], input=digest(raw),
                   translation_units=len(reports), files=len(files),
                   files_hit=sum(v[1] > 0 for v in files.values()),
                   lines=totals[0], hit_lines=totals[1], edges=totals[2], hit_edges=totals[3])
    save(dest / "coverage-summary.json", summary)
    print(summary)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["prepare", "report"])
    ap.add_argument("src", type=Path)
    ap.add_argument("notes", type=Path)
    ap.add_argument("run", type=Path)
    ap.add_argument("work", type=Path)
    ap.add_argument("dest", type=Path)
    ap.add_argument("--report", type=Path, default=ROOT / "config/feedback.json")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--recorded-src", type=Path, help="original prefix embedded in the GCC notes")
    opts = ap.parse_args()
    trial = read(opts.run / "trial.json")
    raw = opts.run / "coverage.tar.gz"
    if trial["mode"] != "coverage" or digest(raw) != trial["artifacts"][raw.name]:
        raise ValueError("unverified export")
    if opts.mode == "prepare":
        prepare(trial, raw, opts.notes.resolve(), opts.work.resolve(), opts.dest.resolve(), opts.report)
    elif list(trial["cases"]) == [v["id"] for v in cases()]:
        coverage(raw, opts.notes.resolve(), opts.src.resolve(), opts.work.resolve(),
                 opts.dest.resolve(), opts.jobs, opts.recorded_src)
    else:
        raise ValueError("incomplete reporting run")
