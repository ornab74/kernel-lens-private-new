#!/usr/bin/env python3
"""Recover a second, structured C rendition from a verified ELF and shared ABI alone."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path

from program import BRANCH
from reader import decode
from recover import constant, recover
from shared import STEPS, check, read_program, save
from structure import regions, verify, walk

DIRECT = {"je":"==", "jne":"!=", "jlt":"<", "jle":"<=", "jgt":">", "jge":">="}
INVERSE = {"je":"!=", "jne":"==", "jlt":">=", "jle":">", "jgt":"<=", "jge":"<"}
ALGEBRA = {"add":"+", "sub":"-", "mul":"*", "xor":"^", "and":"&", "or":"|"}


def names(plan):
    """Suggest names from local uses. Names are never evidence of the original author's intent."""
    definitions, reads, inc = defaultdict(set), set(), set()
    for instruction in plan.code:
        op, args = instruction.op, instruction.args
        for k,n in args:
            if k == "d":
                definitions[n].add(op)
                if op in ("add","sub") and args[1] == ("v",n) and args[2] == ("n",1):
                    inc.add(n)
            if k == "v":
                reads.add(n)
    result = {}
    for index, producers in sorted(definitions.items()):
        prefix = "slot"
        if producers <= {"line","token"}:
            prefix = "input"
        elif producers <= {"part","slice","cat","lower","trim","str"}:
            prefix = "text"
        elif producers <= {"char","byte"}:
            prefix = "octet"
        elif producers <= {"len","size","fields"}:
            prefix = "length"
        elif producers <= {"int"}:
            prefix = "number"
        elif producers <= {"load"}:
            prefix = "element"
        elif producers <= {"cmp","isint"}:
            prefix = "test"
        elif producers <= {"min","max"}:
            prefix = "extreme"
        elif index in inc:
            prefix = "counter"
        result[index] = f"{prefix}_{index}"
    return result, reads


def lift(raw):
    plan = decode(raw)
    tree = regions(plan)
    info = verify(plan, tree)
    # Reuse only the checked hosted ABI and literal declarations of the plain C reader.
    prefix, _ = recover(raw).decode("ascii").rsplit("\nint main(void)\n{\n",1)
    variables, used = names(plan)
    labels = {n.target for n in walk(tree) if n.kind == "goto"}
    body = [prefix, "", "/* Reconstructed names describe local operations. Original names are unknown. */"]
    if info["charged"]:
        body.extend(["static void charge_branch(U32 *left)", "{",
                     "    if (*left == 0) op_limit();", "    --*left;", "}", ""])
    body.extend(["int main(void)", "{"])
    if info["charged"]:
        body.append(f"    U32 remaining = {STEPS}u;")
    for n, name in variables.items():
        body.append(f"    I {name} = 0;")
        if n not in used:
            body.append(f"    (void){name};")
    body.extend(["", "    op_start(literals);", ""])
    charged, written = set(), []

    def operand(k,n):
        if k in ("d","v"):
            return variables[n]
        if k == "s":
            # Never turn literal contents into C identifiers, tokens or raw comment delimiters.
            quoted = json.dumps(plan.strings[n].decode(), ensure_ascii=True)
            if len(quoted) > 58:
                quoted = "text "+str(n)
            quoted = quoted.replace("/", r"\057").replace("?", r"\077")
            return f"{n}L /* {quoted} */"
        if k == "a":
            return f"{n}L /* table {n} */"
        check(k == "n", "invalid C value")
        return constant(n)

    def emit(depth, text):
        body.append("    "*depth+text)

    def start(pc, depth):
        written.append(pc)
        if pc in labels:
            emit(depth-1, f"step_{pc}:")
        if plan.code[pc].op in BRANCH or plan.code[pc].op == "jump":
            charged.add(pc)
            emit(depth, "charge_branch(&remaining);")

    def test(pc, invert=False):
        op, args = plan.code[pc].op, plan.code[pc].args
        first, second = (operand(*p) for p in args[:2])
        symbol = (INVERSE if invert else DIRECT)[op]
        return f"{first} {symbol} {second}"

    def statement(pc):
        action = plan.code[pc]
        op = action.op
        args = [operand(*p) for p in action.args]
        left = args.pop(0)+" = " if action.args and action.args[0][0] == "d" else ""
        if op in ALGEBRA:
            expr = f"(I)((U64){args[0]} {ALGEBRA[op]} (U64){args[1]})"
        elif op == "set":
            expr = args[0]
        elif op in ("min","max"):
            sign = "<" if op == "min" else ">"
            expr = f"{args[0]} {sign} {args[1]} ? {args[0]} : {args[1]}"
        else:
            expr = f"op_{op}("+", ".join(args)+")"
        return left+expr+";"

    def render(nodes, depth):
        for node in nodes:
            pc, kind = node.pc, node.kind
            if kind == "loop":
                emit(depth, "for (;;) {")
                render(node.body, depth+1)
                start(node.tail, depth+1)
                if plan.code[node.tail].op in BRANCH:
                    emit(depth+1, f"if ({test(node.tail,True)}) break;")
                emit(depth, "}")
                continue
            start(pc, depth)
            if kind in ("if","if_else"):
                emit(depth, f"if ({test(pc,True)}) {{")
                render(node.body, depth+1)
                if kind == "if_else":
                    start(node.tail, depth+1)
                    emit(depth, "} else {")
                    render(node.other, depth+1)
                emit(depth, "}")
            elif kind == "effect":
                emit(depth, statement(pc))
            else:
                transfer = "goto step_"+str(node.target) if kind == "goto" else kind
                cond = "" if plan.code[pc].op == "jump" else f"if ({test(pc)}) "
                emit(depth, cond+transfer+";")

    render(tree,1)
    check(written == list(range(len(plan.code))) and len(charged) == info["charged"], "lost operation")
    body.extend(["    return 0;", "}", ""])
    return "\n".join(body).encode("ascii"), info


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("image", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    src, stats = lift(read_program(args.image))
    save(args.output, src)
    print(json.dumps(stats,indent=2))
