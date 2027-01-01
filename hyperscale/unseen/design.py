"""A factorial experiment on compositions absent from the training data."""

from hashlib import sha256
from itertools import product
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1] / "kernel-system"
DATA = HERE / "evidence"
RELEASES = {
    "6.12.123": "392e4f76ff9c70efabf4dc6d35ed340934b8b8c58e1c02fe8e19c53d842d37d5",
    "6.12.122": "9996dbb27157f37ead16b49d64fef540a5a49e87165aeb129dd088d1dfc18f3a",
}
FILES = {
    "digits": "fs/seq_file.c",
    "pairwrite": "fs/seq_file.c",
    "mib": "net/ipv4/proc.c",
    "smaps": "fs/proc/task_mmu.c",
    "filemap": "mm/filemap.c",
    "vmlookup": "mm/memory.c",
    "batch": "mm/swap_state.c",
}
REPORTS = {
    "stock": (), "digits": ("digits",), "pair": ("pairwrite",),
    "mib": ("mib",), "mib-digits": ("mib", "digits"), "mib-pair": ("mib", "pairwrite"),
}
MEMORY = {"sf": ("smaps", "filemap"), "sv": ("smaps", "vmlookup"),
          "bf": ("batch", "filemap"), "bv": ("batch", "vmlookup")}
RECIPES = {f"{r}-{m}": REPORTS[r] + MEMORY[m] for r, m in product(REPORTS, MEMORY)}
ALL = {"reference": (), **RECIPES}
EXTERNAL = ("stock-sf", "digits-bv", "pair-sv", "mib-bf", "mib-digits-sf", "mib-pair-bv")
EXTRA_JOBS = {"applications": ("kbuild", "repack", "aio", "ring", "keepalive",
                                "connect", "threads"),
              "exporter": ("netprobe", "hostprobe", "fullprobe"),
              "postgres": ("pgread", "pgwrite", "pggroup", "pgbackup")}
SEED = "kernel-lens/cold-build/v1/2027-01-01"
CALIBRATORS = (*FILES, "stack", "reportpair")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def canonical(value):
    return (json.dumps(value, separators=(",", ":"), sort_keys=True, ensure_ascii=True,
                       allow_nan=False) + "\n").encode()


def fingerprint(value):
    return sha256(canonical(value)).hexdigest()


def ordered(key, items):
    """Version-independent deterministic permutation, unrelated to the labels."""
    return sorted(items, key=lambda x: fingerprint([SEED, key, x]))


def blocks(release, panel):
    require(release in RELEASES and panel in ("standard", *EXTRA_JOBS), "unknown cohort")
    names, size, repeats = (tuple(RECIPES), 4, 5) if panel == "standard" else (EXTERNAL, 3, 3)
    result = []
    for repeat in range(repeats):
        key = [release, panel, repeat]
        order = ordered(key, names)
        for i in range(0, len(order), size):
            members = ["reference", *order[i:i+size]]
            result.append({"cycle": repeat + 1, "block": len(result) + 1,
                           "order": ordered([*key, i, "order"], members)})
    return result


def schedule(release, panel):
    return [{"release": release, "panel": panel, "cycle": block["cycle"],
             "block": block["block"], "slot": i, "build": name}
            for block in blocks(release, panel) for i, name in enumerate(block["order"], 1)]


def calibration():
    """Six fresh cycles on the nine historical edits, with one control per three."""
    rows = []
    for cycle in range(1, 7):
        order = ordered(["calibration", cycle], CALIBRATORS)
        for i in range(0, len(order), 3):
            four = ordered(["calibration", cycle, i], ["base", *order[i:i+3]])
            rows.extend({"release": "6.12.123", "panel": "standard", "cycle": cycle,
                         "block": 3*(cycle-1) + i//3 + 1, "slot": slot, "build": build}
                        for slot, build in enumerate(four, 1))
    return rows
