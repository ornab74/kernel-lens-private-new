"""Locked factorial and calibration allocation on a different Linux series."""

from hashlib import sha256
from pathlib import Path

from ..unseen.design import EXTRA_JOBS, REPORTS, MEMORY, RECIPES, fingerprint, require
from ..transport.design import MEMORY as LARGER


HERE = Path(__file__).resolve().parent
DATA = HERE/"evidence"
RELEASE = "6.14.11"
SOURCES = {RELEASE: "3f1ccd0a6dc9c9777cb6fcef357c77e4a2386c84c52b6d5bbcda79c16af33b1b"}
SEED = "kernel-lens/crossseries/6.14.11/v1"
ANCHOR = "mib-pair-bv"
SUBSETS = {"sf": MEMORY["sf"], "sfv": LARGER["sfv"]}
TARGETS = {r+"-"+m: a+b for r, a in REPORTS.items() for m, b in SUBSETS.items()}
CANDIDATES = {ANCHOR: RECIPES[ANCHOR], **TARGETS}
ALL = {"reference": (), **CANDIDATES}


def config(release):
    value = (HERE/"linux-6.14.11.config").read_bytes()
    require(release == RELEASE and sha256(value).hexdigest() ==
            (HERE/"config.sha256").read_text().strip(), "wrong series config")
    return value


PARAMETERS = dict(config_for=config, recipes=ALL, sources=SOURCES)


def ordered(key, items):
    return sorted(items, key=lambda s: fingerprint([SEED, key, s]))


def schedule(panel, calibration=False):
    require(panel in ("standard", *EXTRA_JOBS), "unknown suite")
    rows = []
    for cycle in ([0] if calibration else range(1, 4)):
        order = [ANCHOR] if calibration else ordered([panel, cycle], TARGETS)
        for start in range(0, len(order), 3):
            block = 0 if calibration else 1+len(rows)//4
            members = ordered([panel, cycle, block], ["reference", *order[start:start+3]])
            rows.extend(dict(panel=panel, release=RELEASE, cycle=cycle, block=block,
                             slot=slot, build=key) for slot, key in enumerate(members, 1))
    return rows
