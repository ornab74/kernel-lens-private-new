"""Recover a full C translation unit by reading only the executable and the ABI library."""
import json
from shared import ROOT, STEPS, check, filehash, sha
from program import BRANCH
from reader import decode, known

OPS = {"add": "+", "sub": "-", "and": "&", "or": "|", "xor": "^", "mul": "*"}
CONDS = {"je": "==", "jne": "!=", "jlt": "<", "jle": "<=", "jgt": ">", "jge": ">="}


def constant(value):
    if value == -(1 << 63):
        return "(-9223372036854775807L - 1L)"
    return f"{value}L"


def recover(raw):
    plan = decode(raw)
    _, abi, _ = known()
    path = ROOT/"lib/runtime.c"
    check(filehash(path) == abi["source"], "support source identity")
    source = path.read_text()
    before, after = source.split("#ifdef PROOF_LIBRARY\n")
    hosted = before+after.split("#else\n")[1].replace("#endif\n", "", 1)
    body = [hosted.rstrip(), "", "/* Application lifted from SHA-256 "+sha(raw)+". */"]
    # Reconstruct literal declarations from the read-only segment.
    # Never copy user strings into C tokens or unescaped comments.
    count = len(plan.strings)-1
    body.append("static const U8 literals[] = {")
    body.append("    "+", ".join(str(c) for c in count.to_bytes(4, "little"))+",")
    for i, s in enumerate(plan.strings[1:], 1):
        name = json.dumps(s.decode("utf-8"), ensure_ascii=True).replace("/", r"\057").replace("?", r"\077")
        body.append("    /* Text "+str(i)+" = "+name+" */")
        data = len(s).to_bytes(4, "little")+s
        for p in range(0, len(data), 24):
            body.append("    "+", ".join(str(b) for b in data[p:p+24])+",")
    body.extend(["};", "", "int main(void)", "{", "    I v[256] = {0};", "    (void)v;",
                 "    op_start(literals);"])
    labels = {n for act in plan.code for k, n in act.args if k == "l"}
    if labels:
        body.insert(-1, f"    U32 remaining = {STEPS}u;")

    def name(k, n):
        if k == "l":
            return f"step_{n}"
        if k == "n":
            return constant(n)
        if k == "s":
            return f"{n}L /* text {n} */"
        if k == "a":
            return f"{n}L /* table {n} */"
        return f"v[{n}]"

    for i, action in enumerate(plan.code):
        if i in labels:
            body.append(f"step_{i}:")
        op, args = action.op, [name(*p) for p in action.args]
        lhs = ""
        if action.args and action.args[0][0] == "d":
            lhs = args.pop(0)+" = "
        if op in BRANCH or op == "jump":
            body.append("    if (remaining-- == 0) op_limit();")
            test = f"if ({args[0]} {CONDS[op]} {args[1]}) " if op in BRANCH else ""
            expr = test+"goto "+args[-1]
        elif op in OPS:
            expr = f"(I)((U64){args[0]} {OPS[op]} (U64){args[1]})"
        elif op in ("min", "max"):
            test = "<" if op == "min" else ">"
            expr = f"{args[0]} {test} {args[1]} ? {args[0]} : {args[1]}"
        elif op == "set":
            expr = args[0]
        else:
            expr = f"op_{op}("+", ".join(args)+")"
        body.append("    "+lhs+expr+";")
    body.extend(["    return 0;", "}", ""])
    return "\n".join(body).encode("ascii")
