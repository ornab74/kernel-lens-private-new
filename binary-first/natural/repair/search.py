"""Small-step search over a model's own proposals using only caller-supplied I/O."""
from collections import Counter
from dataclasses import dataclass
from itertools import islice, zip_longest
from time import process_time_ns, monotonic_ns

from blocks import proposal
from machine import evaluate
from session import screen
from shared import check, sha
from .edits import variants
from .notation import complete, roots

CAPS = (720,1440,720)
WIDTH = 8
STEPS = 12000
MAX_ACTIONS = 768
MAX_BYTES = 1024
MAX_BODY = 12000
# A small, deterministic work budget. These are limits on visible examples, never target data.
MAX_EXAMPLES = 8


@dataclass(frozen=True)
class Candidate:
    source: int
    path: tuple
    body: tuple

    def children(self):
        for reason,body in variants(self.body):
            yield Candidate(self.source,self.path+(reason,),body)


def neighborhood(fringe,limit):
    """Round-robin among parents so a long response cannot use the entire budget."""
    parents = [q.children() for q in fringe]
    items = (q for row in zip_longest(*parents) for q in row if q is not None)
    yield from islice(items,limit)


def score(actual,expected):
    """Integer proxy for similarity. Count exact examples first, then prefixes, suffixes and pairs."""
    code,b = expected
    if actual is None:
        return 0,0
    if actual==expected:
        return 1,10000
    if actual[0]!=code:
        return 0,0
    a = actual[1]
    n = len(a)+len(b)+1
    if n>16384:
        return 0,1
    prefix = next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
    tail = next((i for i,(x,y) in enumerate(zip(reversed(a),reversed(b))) if x!=y),min(len(a),len(b)))
    overlap = sum((Counter(zip(a,a[1:])) & Counter(zip(b,b[1:]))).values())
    return 0,1+(2000*prefix+1200*tail+3000*overlap+500*min(len(a),len(b)))//n


def search(answers,examples):
    """Return the first complete match in deterministic order. Keep the caller's samples private."""
    check(1<=len(answers)<=4 and all(isinstance(a,str) and len(a.encode())<=48000 for a in answers),
          "give one to four final model answers")
    check(1<=len(examples)<=MAX_EXAMPLES and all(type(x) is bytes and type(y) is bytes and code==0
          and max(len(x),len(y))<=MAX_BYTES for x,(code,y) in examples),
          "search accepts one to eight short examples with successful exit")
    check(len({x for x,_ in examples})==len(examples),"duplicate example inputs")
    start, cpu = monotonic_ns(), process_time_ns()
    report = dict(test_cases=[dict(stdin=sha(x),stdout=sha(y)) for x,(_,y) in examples],
                  tried=0, unique=0, interpreted=0, executions=0, exhausted=0, native=0, layers=[])
    seen,plans = set(),set()
    fringe = []
    outcome = "EXHAUSTED"
    winner = None

    def seeds():
        for i in reversed(range(len(answers))):
            for label,body in roots(answers[i]):
                if body:
                    yield Candidate(i+1,(label,),body)

    for depth in range(len(CAPS)+1):
        batch = seeds() if not depth else neighborhood(fringe,CAPS[depth-1])
        ranked = []
        before = report["tried"]
        for q in batch:
            report["tried"]+=1
            a = complete(q.body)
            key = sha(a.encode())
            if key in seen or len(a.encode())>MAX_BODY:
                continue
            seen.add(key)
            report["unique"]+=1
            try:
                plan = proposal(a)
            except ValueError:
                continue
            if len(plan.code)>MAX_ACTIONS:
                continue
            # Hash only small trusted typed values. Independent of names and whitespace.
            digest = sha(repr(plan).encode())
            if digest in plans:
                continue
            plans.add(digest)
            report["interpreted"]+=1
            values = []
            for data,expected in examples:
                report["executions"]+=1
                try:
                    got = evaluate(plan,data,budget=STEPS)
                except ValueError:
                    report["exhausted"]+=1
                    got = None
                values.append(score(got,expected))
            exact = sum(v[0] for v in values)
            quality = sum(v[1] for v in values)
            ranked.append(((exact,quality),q))
            if exact==len(examples):
                check_result,raw = screen(a,examples)
                check_result.pop("check_ns",None)
                report.update(selected=dict(attempt=q.source,original=sha(answers[q.source-1].encode()),
                                            edits=list(q.path),answer=key,check=check_result),
                              native=len(check_result["visible"]))
                if check_result["status"]=="MATCH" and raw is not None:
                    winner,outcome = a,"MATCH"
                else:
                    outcome = "DISAGREEMENT"
                break
        ranked.sort(key=lambda row:row[0],reverse=True)
        report["layers"].append(dict(depth=depth, proposed=report["tried"]-before, valid=len(ranked),
                                     best=list(ranked[0][0]) if ranked else None))
        if not ranked or outcome!="EXHAUSTED":
            break
        fringe = [q for _,q in ranked[:WIDTH]]
    report.update(decision=outcome,cpu_ns=process_time_ns()-cpu,wall_ns=monotonic_ns()-start)
    return winner,report
