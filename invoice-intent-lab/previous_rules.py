"""Synthesize a scoped, three-valued oracle by intersecting labeled examples.

The language is specific to the invoice exercise. A rule chooses the kind of
comparison, whether a 112 px preview is ever acceptable, and the maximum
permitted rightward translation. No policy answer is derived from a build.
"""

from dataclasses import asdict, dataclass
from itertools import product

import numpy as np

from shared import summarize


@dataclass(frozen=True)
class Rule:
    comparison: str
    preview_permitted: bool
    max_right_px: int

    def as_dict(self):
        return asdict(self)


def language():
    return [Rule(*p) for p in product(("full image", "17 summaries"), (False, True), range(5))]


def move(field, px):
    if not 0 <= px <= 4 or field.shape != (40, 200) or field.dtype != np.uint8:
        raise ValueError("Unsupported invoice layout")
    if not px:
        return field
    if field[:, -px:].any():
        raise ValueError("Shift would lose content")
    result = np.zeros_like(field)
    result[:, px:] = field[:, :-px]
    return result


def variants(field):
    if not field.any() or field[:, -4:].any():
        raise ValueError("Incomplete field")
    claims = []
    for shift in range(5):
        full = move(field, shift)
        clipped = full.copy()
        clipped[:, 112:] = 0
        claims.extend([full, clipped])
    return np.stack(claims)


def answers(field, observed):
    """Return the set of candidate rules that accept this measured plane."""
    if observed.shape != (40, 200) or observed.dtype != np.uint8:
        raise ValueError("Invalid observed plane")
    if not observed.any():
        return set()
    refs = variants(field)
    exact = (refs == observed).all(axis=(1, 2)).reshape(5, 2)
    features = summarize(np.concatenate([refs, observed[None, :, :]]))
    coarse = (
        np.isclose(features[:-1], features[-1], rtol=0, atol=1e-9).all(axis=1).reshape(5, 2)
    )
    ok = set()
    for rule in language():
        equal = exact if rule.comparison == "full image" else coarse
        if equal[: rule.max_right_px + 1, : 1 + int(rule.preview_permitted)].any():
            ok.add(rule)
    return ok


def verdict(rules, accepting):
    alive = set(rules)
    if not alive or accepting is None:
        return "REVIEW"
    yes = alive & accepting
    if not yes:
        return "FAIL"
    return "PASS" if yes == alive else "REVIEW"
