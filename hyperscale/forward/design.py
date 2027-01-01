"""Release, held-out edit combinations and controls for the forward experiment."""

from hashlib import sha256
from itertools import combinations
from pathlib import Path

from ..unseen.build import config_bytes
from ..unseen.design import EXTRA_JOBS, REPORTS, RECIPES, fingerprint, require
from ..unseen.model import TRAIN
from ..transport.design import NEW


HERE = Path(__file__).resolve().parent
DATA = HERE / "evidence"
RELEASE = "6.12.124"
SOURCES = {RELEASE: "9340ed5ac6412fe91d735c62b09b202cd74bc6e430b5eabbfd3fd931fc707174"}
CONFIG = "a564c1a9abb93354eed49412a0b3dc470f78ba90cf5e513366f3e6e82c267050"
MEMORY = ("smaps", "batch", "filemap", "vmlookup")
SEED = "kernel-lens/forward/6.12.124/v1"


def config(release):
    raw = config_bytes(release)
    require(release == RELEASE and sha256(raw).hexdigest() == CONFIG, "wrong forward config")
    return raw


def grid():
    """Six reporting choices times the power set of the four memory changes."""
    return {r+"-"+("".join(x[0] for x in m) or "none"): z+m
            for r, z in REPORTS.items() for n in range(5) for m in combinations(MEMORY, n)}


def remaining():
    known = {frozenset(r) for source in (TRAIN, RECIPES, NEW) for r in source.values()}
    space = grid()
    require(len(known) == 58 and len(space) == 96 and
            known < {frozenset(r) for r in space.values()}, "inconsistent previous design")
    return {k: v for k, v in space.items() if frozenset(v) not in known}


CANDIDATES = remaining()
ALL = {"reference": (), **CANDIDATES}
PARAMETERS = dict(config_for=config, recipes=ALL, sources=SOURCES)
SMALL = tuple(k for k, r in CANDIDATES.items() if len(set(r).intersection(MEMORY)) < 2)
LARGE = tuple(k for k in CANDIDATES if k not in SMALL)
EXTRA = ("stock-sbf", "digits-f", "pair-v", "mib-sbv", "mib-digits-none", "mib-pair-bfv")


def stratum(panel, name):
    return ("small" if name in SMALL else "large") if panel == "standard" else "extra"


def schedule(panel):
    require(panel in ("standard", *EXTRA_JOBS), "unknown suite")
    strata = ((SMALL, 4), (LARGE, 3)) if panel == "standard" else ((EXTRA, 3),)
    rows, block = [], 0
    for cycle in range(1, 5 if panel == "standard" else 4):
        def order(label, keys):
            return sorted(keys, key=lambda k: fingerprint([SEED, panel, cycle, label, k]))
        groups = []
        for i, (names, size) in enumerate(strata):
            require(len(names) % size == 0, "incomplete block")
            perm = order(["cohort", i], names)
            groups.extend(perm[j:j+size] for j in range(0, len(names), size))
        for group in order("blocks", groups):
            block += 1
            slots = order(["slots", block], ["reference", *group])
            rows.extend(dict(panel=panel, release=RELEASE, cycle=cycle, block=block, slot=s, build=k)
                        for s, k in enumerate(slots, 1))
    return rows
