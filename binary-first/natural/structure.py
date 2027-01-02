"""Reconstruct and independently check structured control flow from a decoded program."""
from collections import Counter
from dataclasses import dataclass

from program import BRANCH
from shared import check


@dataclass(frozen=True)
class Node:
    kind: str
    pc: int
    body: tuple = ()
    other: tuple = ()
    tail: int | None = None
    target: int | None = None


def successors(pc, action):
    """For a test keep taken first and fall-through second, even if identical."""
    if action.op in ("invalid", "stop"):
        return ()
    if action.op == "jump":
        return (action.args[0][1],)
    if action.op in BRANCH:
        return (action.args[-1][1], pc+1)
    return (pc+1,)


def regions(plan):
    code = plan.code
    incoming = [set() for _ in code]
    loops = {}
    for i, a in enumerate(code):
        if a.op in BRANCH or a.op == "jump":
            dest = a.args[-1][1]
            incoming[dest].add(i)
            if dest <= i:
                loops.setdefault(dest, []).append(i)

    def closed(start, end):
        # No outside jump can enter the interior of a folded region.
        return all(start <= j < end for pc in range(start+1,end) for j in incoming[pc])

    def sequence(i, end, frame, depth):
        out = []
        while i < end:
            if depth < 64 and i in loops:
                tail = next((j for j in reversed(loops[i]) if j < end and
                             (frame is None or i != frame[0]) and closed(i,j+1)), None)
                if tail is not None:
                    inside = sequence(i, tail, (i,tail+1), depth+1)
                    out.append(Node("loop", i, body=inside, tail=tail))
                    i = tail+1
                    continue
            a = code[i]
            if a.op not in BRANCH and a.op != "jump":
                out.append(Node("effect", i))
                i += 1
                continue
            target = a.args[-1][1]
            if frame and target in frame:
                out.append(Node("continue" if target == frame[0] else "break", i))
            elif depth < 64 and a.op in BRANCH and i+1 < target <= end and closed(i,target):
                last = code[target-1]
                if (last.op == "jump" and target < last.args[0][1] <= end and
                        closed(i,last.args[0][1])):
                    after = last.args[0][1]
                    first = sequence(i+1, target-1, frame, depth+1)
                    other = sequence(target, after, frame, depth+1)
                    out.append(Node("if_else", i, first, other, target-1))
                    i = after
                    continue
                out.append(Node("if", i, body=sequence(i+1,target,frame,depth+1)))
                i = target
                continue
            else:
                out.append(Node("goto", i, target=target))
            i += 1
        return tuple(out)

    return sequence(0, len(code), None, 0)


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.body)
        yield from walk(node.other)


def verify(plan, tree):
    """Rebuild edge targets from the tree's continuations, independently of region selection."""
    edges = {}

    def enter(pc, targets):
        check(pc not in edges, "duplicated instruction")
        edges[pc] = targets

    def seq(nodes, next_pc, frame):
        for node in reversed(nodes):
            pc, kind, tail = node.pc, node.kind, node.tail
            op = plan.code[pc].op
            if kind == "loop":
                tail_op = plan.code[tail].op
                check(tail_op in BRANCH or tail_op == "jump", "invalid back edge")
                enter(tail, (pc,next_pc) if tail_op in BRANCH else (pc,))
                header = seq(node.body, tail, (pc,next_pc))
                check(header == pc, "wrong loop entry")
            elif kind in ("if", "if_else"):
                check(op in BRANCH, "expected conditional branch")
                other = seq(node.other, next_pc, frame)
                if kind == "if_else":
                    check(plan.code[tail].op == "jump", "expected unconditional join")
                    enter(tail, (next_pc,))
                first = seq(node.body, next_pc if tail is None else tail, frame)
                enter(pc, (other, first))
            elif kind == "effect":
                check(op not in BRANCH and op != "jump", "lost branch")
                enter(pc, () if op in ("stop","invalid") else (next_pc,))
            else:
                check(kind in ("break","continue","goto") and (op in BRANCH or op == "jump"), "bad transfer")
                if kind == "goto":
                    dest = node.target
                else:
                    check(frame is not None, "missing loop context")
                    dest = frame[0 if kind == "continue" else 1]
                enter(pc,(dest,next_pc) if op in BRANCH else (dest,))
            next_pc = pc
        return next_pc

    check(seq(tree, len(plan.code), None) == 0, "entry")
    check(edges == {i:successors(i,a) for i,a in enumerate(plan.code)}, "control-flow mismatch")
    counts = Counter(n.kind for n in walk(tree))
    return dict(actions=len(edges), edges=sum(len(v) for v in edges.values()),
                charged=sum(a.op in BRANCH or a.op=="jump" for a in plan.code),
                loops=counts["loop"], decisions=counts["if"]+counts["if_else"], two_arms=counts["if_else"],
                breaks=counts["break"], continues=counts["continue"], gotos=counts["goto"])
