"""Compile a pair of small invoice renderers and compare their four outputs.

Run with Python 3.9+ on Linux. Uses the Cairo runtime and two installed fonts.
This is an offline layout experiment with synthetic work items.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
from itertools import permutations
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FONTS = {"std": "Open Sans", "alt": "DejaVu Sans Mono"}
WIDTHS = {"original": 144, "candidate": 112}
PLANE = (200, 40)
BRANCHES = {"North": "std", "South": "std", "West": "alt", "East": None}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked(command: list[str]) -> bytes:
    return subprocess.run(command, check=True, stdout=subprocess.PIPE).stdout


def identify_font(family: str) -> dict:
    resolved = checked(["fc-match", "-f", "%{family}\n%{file}", family]).decode()
    names, filename = resolved.splitlines()
    if family not in names.split(","):
        raise SystemExit(f"Font missing: {family}. Found {names} instead.")
    path = Path(filename)
    return {"family": family, "file": path.name, "sha256": digest(path)}


def compare(old: bytes, new: bytes) -> dict:
    """Compare like for like, with the original as a visually checked fixture."""
    if any(len(p) != PLANE[0] * PLANE[1] or not any(p) for p in (old, new)):
        raise ValueError("Empty or malformed alpha plane")
    changed = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
    cols = [i % PLANE[0] for i in changed]
    return {
        "match": not changed,
        "changed_pixels": len(changed),
        "lost_pixels": sum(old[i] > 0 and new[i] == 0 for i in changed),
        "changed_columns_inclusive": [min(cols), max(cols)] if cols else None,
        "original_ink_extent_px": 1 + max(i % PLANE[0] for i, v in enumerate(old) if v),
        "candidate_ink_extent_px": 1 + max(i % PLANE[0] for i, v in enumerate(new) if v),
    }


def replay(build_dir: Path, dest: Path, report: dict, branches: dict, save_images: bool) -> dict:
    """Replay one queue three ways. Every policy starts with an empty cache.

    All variables except font are fixed for the whole experiment. An unknown
    font never produces an answer. The intentionally incomplete key is only
    included as a negative control. Results never authorize a deployment.
    """
    policies = {
        "per_branch": lambda branch, font: branch,
        "same_builds_and_font": lambda branch, font: font,
        "ignore_font": lambda branch, font: "same pair",
    }
    trials = {}
    for policy, key_for in policies.items():
        cache, decisions = {}, {}
        for branch, font in branches.items():
            if font is None:
                decisions[branch] = "Confirm the installed font"
                continue
            key = key_for(branch, font)
            if key not in cache:
                planes = {}
                for label in WIDTHS:
                    args = [str(build_dir / label), font]
                    if save_images and policy == "same_builds_and_font":
                        args.append(str(dest / f"{label}-{font}.png"))
                    planes[label] = checked(args)
                diff = compare(planes["original"], planes["candidate"])
                if save_images and policy == "same_builds_and_font":
                    report["checks"][font] = diff
                cache[key] = diff["match"]
            decisions[branch] = "Continue review" if cache[key] else "Hold for layout review"
        reference = trials["per_branch"]["next"] if policy != "per_branch" else decisions
        trials[policy] = {
            "paired_checks": len(cache),
            "renders": 2 * len(cache),
            "next": decisions,
            "disagreements": [b for b in decisions if decisions[b] != reference[b]],
        }
    return trials


def order_test(build_dir: Path, dest: Path, report: dict) -> dict:
    """Try every ordering of this single synthetic queue. No timing model."""
    counts = {key: {"orders": 0, "with_disagreement": 0, "wrong_continue": 0,
                    "wrong_hold": 0, "unknown_kept_open": 0} for key in report["replay"]}
    for items in permutations(BRANCHES.items()):
        trials = replay(build_dir, dest, report, dict(items), False)
        for name, t in trials.items():
            c = counts[name]
            c["orders"] += 1
            c["with_disagreement"] += bool(t["disagreements"])
            wrong = {t["next"][b] for b in t["disagreements"]}
            c["wrong_continue"] += "Continue review" in wrong
            c["wrong_hold"] += "Hold for layout review" in wrong
            c["unknown_kept_open"] += t["next"]["East"] == "Confirm the installed font"
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for the observations")
    args = parser.parse_args()
    dest = args.output.resolve()
    fonts = {tag: identify_font(name) for tag, name in FONTS.items()}
    cairo = ctypes.CDLL("libcairo.so.2")
    cairo.cairo_version_string.restype = ctypes.c_char_p
    compiler = os.getenv("CC", "cc")
    report = {
        "amount": "$1,024.87",
        "font_size_px": 24,
        "fonts": fonts,
        "cairo": cairo.cairo_version_string().decode(),
        "compiler": checked([compiler, "--version"]).decode().splitlines()[0],
        "layout_source_sha256": digest(HERE / "invoice.c"),
        "comparator_sha256": digest(HERE / "run.py"),
        "builds": {},
        "checks": {},
        "fictional_branches": BRANCHES,
    }
    dest.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        for label, width in WIDTHS.items():
            exe = Path(tmp) / label
            checked([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", f"-DBOX={width}",
                     str(HERE / "invoice.c"), "-o", str(exe), "-l:libcairo.so.2"])
            report["builds"][label] = {"box_px": width, "sha256": digest(exe)}
        report["replay"] = replay(Path(tmp), dest, report, BRANCHES, True)
        report["order_test"] = order_test(Path(tmp), dest, report)
    for tag, name in FONTS.items():
        print(f"{name}: {report['checks'][tag]['changed_pixels']} changed pixels")
    print(json.dumps(report["replay"], indent=2))
    print(json.dumps(report["order_test"], indent=2))
    (dest / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
