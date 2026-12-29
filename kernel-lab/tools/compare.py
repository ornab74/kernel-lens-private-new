# SPDX-License-Identifier: GPL-2.0-only
"""Compare a fresh lab with this reference. Byte identities are separate from timing."""

import argparse
import hashlib
import json
from pathlib import Path
from fields import ROOT, read_log


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def compare(other):
    def builds(p):
        return json.loads((p / "catalog/builds.json").read_text())

    a = builds(ROOT)
    b = builds(other)
    if a.keys() != b.keys():
        raise ValueError("different set of kernel builds")
    proof = {}
    for name, r in a.items():
        trial = b[name]
        if r["textSHA256"] != trial["textSHA256"]:
            raise ValueError(f"{name} executable code mismatch")
        left = ROOT / "logs" / (name + ".txt")
        right = other / "logs" / (name + ".txt")
        if read_log(left) != read_log(right):
            raise ValueError(f"{name} guest measurements changed")
        if name == "targeted" and (
            [line for line in left.read_text().splitlines() if line.startswith("SORTHINT ")]
            != [line for line in right.read_text().splitlines() if line.startswith("SORTHINT ")]
        ):
            raise ValueError("hint suite measurements changed")
        proof[name] = dict(
            same_text=True,
            same_guest_matrix=True,
            text_sha256=r["textSHA256"],
            reference_id=r["buildID"],
            replay_id=trial["buildID"],
            identical_bzImage=r["binary"]["bzImage"] == trial["binary"]["bzImage"],
        )
    paths = [f for f in sorted((ROOT / "models").iterdir()) if f.is_file()]
    for file in (
        "comparisons.csv",
        "predictions.csv",
        "queries.csv",
        "fields.csv",
        "frozen.csv",
        "audit.csv",
        "fresh.csv",
        "fresh_frozen.csv",
        "guests.csv",
        "routing.csv",
        "policy.json",
        "archive.csv",
        "boundary.txt",
        "target/boundary.txt",
        "correctness.txt",
        "target/correctness.txt",
    ):
        paths.append(ROOT / "results" / file)
    exact = {}
    for p in paths:
        relative = p.relative_to(ROOT)
        if sha(p) != sha(other / relative):
            raise ValueError(f"{relative} did not reproduce")
        exact[str(relative)] = sha(p)
    return dict(
        builds=proof,
        matching_files=exact,
        timings="Excluded from equality checks. Compare repeated CPU measurements separately.",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("rebuild", type=Path)
    args = p.parse_args()
    print(json.dumps(compare(args.rebuild), indent=2))
