"""Freeze the execution order independently of model and measurement."""

from hashlib import sha256
from pathlib import Path

from ..unseen.design import MEMORY, REPORTS, fingerprint, require


HERE = Path(__file__).resolve().parent
DATA = HERE/"evidence"
RELEASE = "6.13.12"
SOURCES = {RELEASE: "611fbb669cf5539da48137a9c052becd499f3f862afaf21ab84cea3966221242"}
SEED = "kernel-lens/workloads/6.13.12/v1"
SUBSETS = {m: MEMORY[m] for m in ("sf", "bv")}
TARGETS = {r+"-"+m: a+b for r, a in REPORTS.items() for m, b in SUBSETS.items()}
ALL = {"reference": (), **TARGETS}
FAMILIES = ("bundle", "snapshot", "ledger", "stream")
JOBS = tuple(name+s for i, name in enumerate(FAMILIES)
             for s in (("", "stats") if i % 2 == 0 else ("stats", "")))
PANEL = "workloads"


def config(release):
    value = (HERE/"linux-6.13.12.config").read_bytes()
    require(release == RELEASE and sha256(value).hexdigest() ==
            (HERE/"config.sha256").read_text().strip(), "wrong workload config")
    return value


PARAMETERS = dict(config_for=config, recipes=ALL, sources=SOURCES)


def ordered(key, items):
    return sorted(items, key=lambda s: fingerprint([SEED, key, s]))


def schedule():
    rows = []
    for cycle in range(1, 6):
        order = ordered(["build", cycle], TARGETS)
        for start in range(0, len(order), 3):
            block = 1+len(rows)//4
            members = ordered(["slot", cycle, block], ["reference", *order[start:start+3]])
            rows.extend(dict(panel=PANEL, release=RELEASE, cycle=cycle, block=block,
                             slot=slot, build=key) for slot, key in enumerate(members, 1))
    return rows
