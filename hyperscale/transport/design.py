"""Allocation and build definitions for a second release-transfer experiment."""

from hashlib import sha256
from pathlib import Path

from ..unseen.design import EXTRA_JOBS, EXTERNAL, REPORTS, RECIPES, fingerprint, require


HERE = Path(__file__).resolve().parent
DATA = HERE / "evidence"
RELEASE = "6.12.100"
SOURCES = {RELEASE: "67f973533406492e86774bacbcefae50d50d5c34cbf703c47ec526a5efdcee90"}
CONFIG = "719dde68a397f0800edc708c7df7463ba419eb3481dbbcbc6dbdfb0d18dafc5f"
MEMORY = {"sb": ("smaps", "batch"), "fv": ("filemap", "vmlookup"),
          "sfv": ("smaps", "filemap", "vmlookup"),
          "sbfv": ("smaps", "batch", "filemap", "vmlookup")}
NEW = {f"{key}-{unit}": a+b for key, a in REPORTS.items() for unit, b in MEMORY.items()}
ANCHORS = {k: RECIPES[k] for k in EXTERNAL}
CANDIDATES = {**NEW, **ANCHORS}
ALL = {"reference": (), **CANDIDATES}
EXTRA = ("stock-sb", "digits-fv", "pair-sfv", "mib-sbfv", "mib-digits-sb", "mib-pair-fv")
SEED = "kernel-lens/transport/6.12.100/v1"


def config(release):
    text = (HERE / "linux-6.12.100.config").read_bytes()
    require(release == RELEASE and sha256(text).hexdigest() == CONFIG, "different challenge config")
    return text


PARAMETERS = dict(config_for=config, recipes=ALL, sources=SOURCES)


def ordered(key, items):
    return sorted(items, key=lambda s: fingerprint([SEED, key, s]))


def schedule(panel):
    require(panel in ("standard", *EXTRA_JOBS), "unknown challenge suite")
    rows = []
    for cycle in range(1, 4):
        cohorts = (NEW, ANCHORS) if panel == "standard" else (EXTRA,)
        groups = []
        for n, cohort in enumerate(cohorts):
            names = ordered([panel, cycle, n], cohort)
            groups.extend([names[i:i+3] for i in range(0, len(names), 3)])
        for group in ordered([panel, cycle, "groups"], groups):
            block = len(rows)//4 + 1
            members = ordered([panel, cycle, block, "assignment"], ["reference", *group])
            rows.extend({"panel": panel, "release": RELEASE, "cycle": cycle, "block": block,
                         "slot": slot, "build": key} for slot, key in enumerate(members, 1))
    return rows
