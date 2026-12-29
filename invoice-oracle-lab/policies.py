"""Synthesize a scoped, three-valued oracle by intersecting labeled examples.

The language is specific to the invoice exercise. A rule chooses the kind of
comparison, whether a 112 px preview is ever acceptable, and the maximum
permitted rightward translation. No policy answer is derived from a build.
"""
from dataclasses import asdict,dataclass
from itertools import product
from math import log2
import numpy as np
from shared import summarize

PROBE_AMOUNT = "$8,362.01"
QUESTIONS=("cut_total","digits_swapped","right_1","right_2","right_3","right_4")


@dataclass(frozen=True)
class Rule:
    comparison: str
    preview_permitted: bool
    max_right_px: int

    def as_dict(self):
        return asdict(self)


def language():
    return [Rule(*p) for p in product(("full image","17 summaries"),(False,True),range(5))]


def move(field,px):
    if not 0<=px<=4 or field.shape!=(40,200) or field.dtype!=np.uint8:
        raise ValueError("Unsupported invoice layout")
    if not px:
        return field
    if field[:,-px:].any():
        raise ValueError("Shift would lose content")
    result=np.zeros_like(field)
    result[:,px:]=field[:,:-px]
    return result


def variants(field):
    if not field.any() or field[:,-4:].any():
        raise ValueError("Incomplete field")
    claims=[]
    for shift in range(5):
        full=move(field,shift)
        clipped=full.copy()
        clipped[:,112:]=0
        claims.extend([full,clipped])
    return np.stack(claims)


def answers(field,observed):
    """Return the set of candidate rules that accept this measured plane."""
    if observed.shape!=(40,200) or observed.dtype!=np.uint8:
        raise ValueError("Invalid observed plane")
    if not observed.any():
        return set()
    refs=variants(field)
    exact=(refs==observed).all(axis=(1,2)).reshape(5,2)
    features=summarize(np.concatenate([refs,observed[None,:,:]]))
    coarse=np.isclose(features[:-1],features[-1],rtol=0,atol=1e-9).all(axis=1).reshape(5,2)
    ok=set()
    for rule in language():
        equal=exact if rule.comparison=='full image' else coarse
        if equal[:rule.max_right_px+1,:1+int(rule.preview_permitted)].any():
            ok.add(rule)
    return ok


def verdict(rules,accepting):
    alive=set(rules)
    if not alive or accepting is None:
        return "REVIEW"
    yes=alive & accepting
    if not yes:
        return "FAIL"
    return "PASS" if yes==alive else "REVIEW"


def refine(rules,accepting,label):
    if type(label) is not bool:
        raise ValueError("A review answer must be a boolean")
    return [rule for rule in rules if (rule in accepting)==label]


def information(yes,n):
    if n<=0 or yes==0 or yes==n:
        return 0.
    p=yes/n
    return -(p*log2(p)+(1-p)*log2(1-p))


def next_question(rules,options):
    if not rules:
        return None
    best,choice=0,None
    for q in QUESTIONS:
        if q not in options: continue
        yes=len(set(rules) & options[q])
        gain=information(yes,len(rules))
        if gain>best+1e-10:
            best,choice=gain,q
    return choice


def learn_policy(field,examples,labels,required=None):
    """Apply known obligations first, even when the model is unanimous.

    Then ask one informative question at a time. The answer source is external.
    Unsolicited facts should be passed via required so they are never skipped.
    """
    rules=language()
    remaining={q:answers(field,examples[q]) for q in QUESTIONS}
    trace=[]
    committed=dict(required or {})
    if not set(committed)<=set(remaining):
        raise ValueError("Unknown invoice review fact")
    while rules:
        mandatory=bool(committed)
        q=next(iter(committed)) if mandatory else next_question(rules,remaining)
        if q is None or (not mandatory and q not in labels):break
        accepting=remaining.pop(q)
        n=len(rules)
        yes=len(set(rules)&accepting)
        label=committed.pop(q) if mandatory else labels[q]
        rules=refine(rules,accepting,label)
        trace.append(dict(question=q,prior=n,yes=yes,no=n-yes,
                          bits=information(yes,n),answer=label,remaining=len(rules)))
    return rules,trace
