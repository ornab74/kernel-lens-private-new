"""Deterministic, read-only eligibility for the placement clause in a draft.

All stamps and permissions are simulated metadata. ML predictions never enter
this module. An occurrence at the original repair is distinct from a reviewed
rule about future invoices, even when their rendering setup is identical.
"""

from collections import defaultdict
from dataclasses import dataclass
from ledger import ALL, SOURCE, VERSION, FOCAL

LIMITS = frozenset(range(5))
REPLY = "engineer-reply"


@dataclass(frozen=True)
class Record:
    name: str
    # This is the transitive set of underlying source families, *including*
    # any earlier answer on which the present document or review depends.
    roots: frozenset[str]
    version: str = VERSION
    available: int = 10
    until: int = 90
    approved: bool = True
    valid: bool = True

    def active(self, day):
        return (
            self.approved is True
            and self.valid is True
            and self.version == VERSION
            and type(day) is int
            and type(self.available) is int
            and type(self.until) is int
            and self.available <= day < self.until
            and type(self.roots) is frozenset
            and bool(self.roots)
            and all(type(i) is str and i.strip() for i in self.roots)
        )


@dataclass(frozen=True)
class Ruling:
    record: Record
    subject: str
    move: int
    allowed: bool


@dataclass(frozen=True)
class Mandate:
    record: Record
    covers: frozenset[str]
    limit: int


@dataclass(frozen=True)
class Packet:
    stated: frozenset[str] | None
    mandate: Mandate | None
    rulings: tuple[Ruling, ...]
    limit: int = 1
    version: str = VERSION
    day: int = 40
    roots: frozenset[str] = frozenset({REPLY})


@dataclass(frozen=True)
class Result:
    status: str
    local: frozenset[int]
    covered: frozenset[str] = frozenset()
    challenged: tuple[str, ...] = ()
    skipped: int = 0
    dependencies: tuple[tuple[str, tuple[str, ...]], ...] = ()

    def explain(self, case):
        if case.local:
            return "LOCAL_ONLY"
        if not case.eligible:
            return "OTHER_CONTEXT"
        if case.profile is None:
            return "MISSING_SETUP"
        if not self.covered:
            return self.status
        if case.needs and case.needs <= self.covered:
            return "DRAFT_LIMIT"
        if case.needs & self.covered:
            return "PARTIAL"
        return "NO_COVERAGE"

    def ids(self, rows):
        return frozenset(c.number for c in rows if self.explain(c) == "DRAFT_LIMIT")


def interval(items):
    available = LIMITS
    for fact in items:
        available = frozenset(x for x in available if (x >= fact.move) == fact.allowed)
    return available


def combined(items):
    return frozenset().union(*(x.record.roots for x in items))


def good_limit(x):
    return type(x) is int and x in LIMITS


def assess(packet):
    """Never writes to the original queue or to the model. Blank coverage means hold."""
    proposal = packet.stated
    cap = packet.limit
    day = packet.day
    if not (
        packet.version == VERSION
        and good_limit(cap)
        and type(packet.roots) is frozenset
        and REPLY in packet.roots
        and all(type(r) is str and r.strip() for r in packet.roots)
    ):
        return Result("INVALID_CLAIM", LIMITS)
    if proposal is not None and (
        type(proposal) is not frozenset
        or not proposal <= ALL
        or (proposal and FOCAL not in proposal)
    ):
        return Result("INVALID_SCOPE", LIMITS)
    active = defaultdict(list)
    skipped = 0
    unique = {}
    for fact in packet.rulings:
        stamp = fact.record
        if not stamp.active(day) or not stamp.roots.isdisjoint(packet.roots):
            skipped += 1
            continue
        if (
            type(fact.subject) is not str
            or (fact.subject != SOURCE and fact.subject not in ALL)
            or not good_limit(fact.move)
            or type(fact.allowed) is not bool
            or type(stamp.name) is not str
            or not stamp.name.strip()
        ):
            return Result("MALFORMED_RULING", LIMITS)
        if stamp.name in unique:
            if unique[stamp.name] != fact:
                return Result("RECORD_CONFLICT", LIMITS)
            skipped += 1
            continue
        unique[stamp.name] = fact
        active[fact.subject].append(fact)
    source = active[SOURCE]
    local = interval(source)

    def hold(status, why=()):
        return Result(status, local, challenged=tuple(sorted(why)), skipped=skipped)

    if not local:
        return hold("LOCAL_CONFLICT")
    if cap not in local:
        return hold("LOCAL_CONTRADICTION")
    if local != {cap}:
        return hold("LOCAL_UNRESOLVED")
    if proposal is None:
        return hold("UNSPECIFIED_SCOPE")
    if not proposal:
        return hold("FIRST_ONLY")
    # A trusted contradiction can stop a wide proposal. A narrower rule must
    # be explicitly submitted after review. No silent search for a subset.
    objections = {k for k in proposal if cap not in interval(active[k])}
    if objections:
        return hold("SCOPE_CHALLENGE", objections)
    grant = packet.mandate
    original = combined(source)
    if grant is None or not grant.record.active(day):
        return hold("NO_CURRENT_POLICY")
    if not grant.record.roots.isdisjoint(packet.roots | original):
        return hold("DEPENDENT_POLICY")
    if (
        type(grant.covers) is not frozenset
        or not grant.covers <= ALL
        or not good_limit(grant.limit)
        or type(grant.record.name) is not str
        or not grant.record.name.strip()
        or grant.record.name in unique
    ):
        return hold("INVALID_POLICY")
    if grant.limit != cap:
        return hold("POLICY_DISAGREES")
    region = proposal & grant.covers
    if FOCAL not in region:
        return hold("SCOPE_MISMATCH")
    # Correlated approvals cannot establish an independent boundary check.
    used = original | grant.record.roots | packet.roots
    proved = {}
    for k in sorted(region):
        fresh = [f for f in active[k] if f.record.roots.isdisjoint(used)]
        if interval(fresh) == {cap}:
            proved[k] = tuple(sorted(used | combined(fresh)))
    if not proved:
        return hold("NO_INDEPENDENT_TARGET")
    return Result(
        "DRAFT_LIMIT",
        local,
        frozenset(proved),
        skipped=skipped,
        dependencies=tuple(proved.items()),
    )
