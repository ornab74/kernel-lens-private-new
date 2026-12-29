# SPDX-License-Identifier: GPL-2.0-only
import json
import sys
import csv
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tools"))
from pool import make  # noqa: E402
from refine import challenge  # noqa: E402

with subprocess.Popen(
    ["node", root / "tests/check_model.js"], stdin=subprocess.PIPE, text=True
) as proc:
    with (root / "results/fresh.csv").open() as src:
        for r in csv.DictReader(src):
            _, v = (challenge if r["cohort"] == "challenge" else make)(int(r["seed"]))
            print(
                json.dumps([v.tolist(), int(r["original"]), float(r["refined"])]),
                file=proc.stdin,
            )
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ML or baseline mismatch")
