"""Synthetic invoice evidence. The outcomes below are explicitly constructed."""

from dataclasses import replace
from check import REPLY, Mandate, Packet, Record, Ruling
from ledger import ALL, FOCAL, SAME, SOURCE, cell


def stamp(name, root=None, **kwargs):
    return Record(name, frozenset({root or name}), **kwargs)


def witness(key, cap=1, root=None):
    # Two independent-of-reply expected outcomes within one review.
    # Their common source is deliberate. They represent a single review.
    family = root or "review-" + key
    return tuple(Ruling(stamp(f"{key}-{d}", family), key, d, d <= cap) for d in (1, 2))


def contract(area=ALL, limit=1):
    return Mandate(stamp("current-requirement"), area, limit)


def reviewed(area=ALL, targets=ALL):
    records = witness(SOURCE) + tuple(f for k in sorted(targets) for f in witness(k))
    return Packet(area, contract(area), records)


def change_rule(packet, key, cap):
    records = tuple(r for r in packet.rulings if r.subject != key) + witness(key, cap)
    return replace(packet, rulings=records)


def examples():
    baseline = reviewed()
    here = witness(SOURCE)
    agreement = here + witness(FOCAL)
    near = cell(1, "A")
    narrow = reviewed(SAME, SAME)
    copied = tuple(
        Ruling(
            Record(f"copy-{i}", frozenset({REPLY, "auto-summary", f"ticket-{i}"})),
            SOURCE,
            i % 2 + 1,
            i % 2 == 0,
        )
        for i in range(100)
    )
    bad_order = replace(baseline.mandate, record=stamp("expired", until=40))
    fallback = replace(
        baseline,
        rulings=tuple(f for f in baseline.rulings if f.subject != cell(0, "A") or f.move != 2),
    )
    return {
        "reply_only": Packet(ALL, None, ()),
        "hundred_copies": Packet(ALL, None, copied),
        "positive_only": Packet(ALL, contract(), here[:1]),
        "wrong_at_origin": change_rule(baseline, SOURCE, 3),
        "zero_only_at_origin": change_rule(baseline, SOURCE, 0),
        "ambiguous_scope": replace(baseline, stated=None),
        "first_only": replace(baseline, stated=frozenset()),
        "same_setup_exception": Packet(ALL, contract(), here + witness(FOCAL, 3)),
        "other_setup_exception": Packet(ALL, contract(), agreement + witness(near, 3)),
        "no_policy": replace(baseline, mandate=None),
        "expired_policy": replace(baseline, mandate=bad_order),
        "copied_policy": replace(
            baseline, mandate=replace(baseline.mandate, record=stamp("quotation", REPLY))
        ),
        "policy_disagrees": replace(baseline, mandate=contract(ALL, 3)),
        "copied_target": Packet(
            ALL, contract(), here + witness(FOCAL, root="review-" + SOURCE)
        ),
        "single_amount": reviewed(frozenset({FOCAL}), {FOCAL}),
        "profile_only": narrow,
        "narrow_policy": replace(baseline, mandate=contract(SAME)),
        "profile_with_other_exception": replace(
            narrow, rulings=narrow.rulings + witness(near, 3)
        ),
        "other_setup_missing": reviewed(ALL, {FOCAL}),
        "independent_catalogue": baseline,
        "withdraw_one_ruling": fallback,
        "contradiction_arrives": change_rule(baseline, cell(0, "A"), 3),
    }
