"""Reproduce all deterministic results in an unused folder."""

import shutil
import sys
from pathlib import Path

from advice import prepare
from audit import run
from belief import ROOT


def check(d, expected):
    names = sorted(p.name for p in d.iterdir() if p.is_file())
    if names != sorted(p.name for p in expected.iterdir() if p.is_file()):
        raise RuntimeError("Different file list")
    for k in names:
        if (d / k).read_bytes() != (expected / k).read_bytes():
            raise RuntimeError("Different output in " + k)
    print("Matched", len(names), "files in", d.name)


def reproduce(dest):
    dest.mkdir(parents=True, exist_ok=False)
    shutil.copytree(ROOT / "input", dest / "input")
    summary = prepare(dest / "plan", dest / "input")
    print("Selected", summary["name"], "from the history and queue only")
    check(dest / "plan", ROOT / "plan")
    shutil.copytree(ROOT / "retrospective", dest / "retrospective")
    run(dest / "plan", dest / "checks", dest / "retrospective", dest / "input")
    check(dest / "checks", ROOT / "checks")
    check(dest / "plan", ROOT / "plan")


if __name__ == "__main__":
    reproduce(Path(sys.argv[1]))
