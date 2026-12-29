#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Preserve GCC notes, regenerate coverage products and compare with the archive."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import tarfile
from provenance import ROOT, digest, load_gz
from surface import read, trial
from learn import ledger
from lines import prepare, coverage

NOTES = ROOT / "notes/coverage-gcc14.tar.zst"
PREFIX = ROOT / "notes/source-root.txt"


def capture(src, obj, notes=NOTES, prefix=PREFIX):
    if notes.exists() or prefix.exists():
        raise FileExistsError("recording already exists")
    notes.parent.mkdir(parents=True, exist_ok=True)
    obj = obj.resolve()
    names = sorted(p.relative_to(obj).as_posix() for p in obj.rglob("*.gcno"))
    if not names:
        raise ValueError("no .gcno files")
    subprocess.run(["tar", "--zstd", "-cf", str(notes), "--null", "-T", "-"],
                   cwd=obj, input=("\0".join(names)+"\0").encode(), check=True)
    prefix.write_text(str(src.resolve()) + "\n")


def restore(dest, notes=NOTES):
    with subprocess.Popen(["zstd", "-qdc", str(notes)], stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as stream:
            for obj in stream:
                name = Path(obj.name)
                if (not obj.isfile() or name.suffix != ".gcno" or name.is_absolute()
                        or ".." in name.parts or obj.size > 32*1024**2):
                    raise ValueError("unexpected note archive member")
                out = dest / name
                out.parent.mkdir(exist_ok=True, parents=True)
                with out.open("xb") as f:
                    f.write(stream.extractfile(obj).read())
        if proc.stdout.read().strip(b"\x00") or proc.wait() != 0:
            raise ValueError("invalid notes data")


def replay(jobs=2, src=None):
    row = next(e for e in ledger(ROOT) if e["build"] == "coverage")
    if row["files"].get("notes/" + NOTES.name) != digest(NOTES):
        raise ValueError("unregistered notes")
    with tempfile.TemporaryDirectory(prefix="lens-replay-") as name:
        work = Path(name)
        obj = work / "notes"
        restore(obj)
        train, panel = [trial(ROOT,"coverage","coverage/"+n,"coverage",require_full=n=="panel")
                        for n in ("train","panel")]
        logs = ROOT / "logs/coverage"
        prepare(train,logs/"train/coverage.tar.gz",obj,work/"train",work/"guided",work/"feedback.json")
        if read(work/"feedback.json") != read(ROOT/"config/feedback.json"):
            raise ValueError("compiler input changed")
        prefix = Path(PREFIX.read_text().strip())
        if not prefix.is_absolute():
            raise ValueError("expected the original absolute source root in the compiler notes")
        coverage(logs/"panel/coverage.tar.gz", obj, src, work/"panel",work/"product",jobs,prefix)
        results = ROOT / "results/coverage"
        for entry in ("coverage-summary.json","line-coverage.csv","line-counts.json.gz"):
            old,new = results/entry,work/"product"/entry
            if digest(old) != digest(new) and (new.suffix != ".gz" or load_gz(old) != load_gz(new)):
                raise ValueError("coverage replay changed " + entry)
    print("Reproduced all training profiles, source line counts and branch aggregates.",flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture",type=Path,metavar="OBJECTS")
    parser.add_argument("--source",type=Path)
    parser.add_argument("-j","--jobs",type=int,default=2)
    opts = parser.parse_args()
    if opts.capture:
        if not opts.source:
            parser.error("--capture also needs --source")
        capture(opts.source,opts.capture)
    else:
        replay(opts.jobs,opts.source)
