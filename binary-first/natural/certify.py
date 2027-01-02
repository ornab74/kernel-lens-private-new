"""Compare learned affine byte expressions over every supported typed action signature."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
import json

from direct import model
from elf import services
from predict import FAMILIES, INDEX
from program import Action, Plan, SIG
from shared import ROOT, check, encode, filehash, record, sha
from writer import instruction_stream, predict_text

# Formal coordinates. A "slot" already includes the reserved 16 locations.
# The two displacements are relative to the end of their respective words.
BITS = {"v":9, "d":9, "n":64, "a":4, "s":13, "guard":32, "target":32}


def terms(bias, weights, field="", width=0, start=0):
    """Represent each output byte by a constant and a sorted list of coefficient names."""
    result = []
    for col, base in enumerate(bias):
        response = []
        for i, row in enumerate(weights):
            if not row[col]:
                continue
            bit = i+start
            check(0 <= bit, "unexpected low bit")
            if bit < width:
                response.append((field,bit,row[col]))
        low = base+sum(min(0, t[2]) for t in response)
        high = base+sum(max(0, t[2]) for t in response)
        check(0 <= low <= high <= 255, "possible byte overflow")
        result.append((base,tuple(response)))
    return result


def reference_action(action, weights):
    plan = Plan((action,), (b"",))
    words = instruction_stream(plan)
    next(words)
    symbolic, locations = [], {}
    inputs = [k for k,_ in action.args if k not in ("d","l")]
    for op, value in next(words):
        group, variant = INDEX[op]
        names, start, _ = FAMILIES[group]
        w = weights[group]
        bias = w[variant]
        n = bias[0]
        check(not any(bias[n+1:]) and all(not r[0] and not any(r[n+1:]) for r in w[len(names):]),
              "nonconstant width")
        basis = [row[1:n+1] for row in w[len(names):]]
        field, kind = "", ""
        if type(value) is tuple:
            field = kind = "guard" if value == ("routine","limit") else "target"
            locations[field] = len(symbolic)+n
        elif op == "save":
            field = kind = "d"
        elif op.startswith(("read","const","id")):
            field, kind = "in"+op[-1], inputs[int(op[-1])]
        else:
            check(not basis and value == 0, "unknown operand")
        shift = start-(3 if kind in ("v","d") else 0)
        symbolic.extend(terms(bias[1:n+1], basis, field, BITS.get(kind,0), shift))
    return symbolic, locations


def proposed_action(action, weights):
    symbolic, locations = [], {}
    def append(w, field, kind):
        base = w[0]
        check(len(base) == base[0]+1 and all(not row[0] and len(row) == len(base) for row in w[1:]),
              "nonconstant interval width")
        symbolic.extend(terms(base[1:], [r[1:] for r in w[1:]], field, BITS[kind]))
        if kind in ("target","guard") and any(any(row) for row in w[1:]):
            locations[field] = len(symbolic)
    append(weights["left"][action.op], "guard", "guard")
    operands = [k for k,_ in action.args if k not in ("d","l")]
    for i, k in enumerate(operands):
        append(weights["arguments"][i]["s" if k == "a" else k], "in"+str(i), k)
    append(weights["right"][action.op], "target", "target")
    if "d" in SIG[action.op]:
        append(weights["destination"], "d", "d")
    return symbolic, locations


def compare(teacher, fitted):
    structures = {}
    total, coefficients = 0, 0
    counts = Counter()
    for op in sorted(SIG):
        for tags in product(*("vsn" if k == "v" else k for k in SIG[op])):
            a = Action(op, tuple((t,0) for t in tags))
            expected = reference_action(a, teacher)
            actual = proposed_action(a, fitted)
            name = op+"."+"".join(tags)
            check(actual == expected, "byte expression or relative reference differs for "+name)
            check(len(model().isolated(a,0,0)) == len(actual[0]), "runtime length")
            counts[op] += 1
            structures[name] = sha(encode(actual))
            total += len(actual[0])
            coefficients += sum(len(m) for _,m in actual[0])
    return dict(actions=len(counts), signatures=len(structures), byte_positions=total,
                nonzero_operand_terms=coefficients, coverage=dict(counts),
                forms_sha256=sha(encode(structures)))


def main(create=False):
    teacher = json.loads((ROOT/"weights.json").read_bytes())
    fitted = json.loads((ROOT/"intervals.json").read_bytes())
    result = compare(teacher, fitted)
    _, abi = services()
    plan = Plan((Action("stop",()),), (b"",))
    check(model().text(plan, abi["addresses"]) == predict_text(plan, abi["addresses"]), "startup bytes differ")
    result.update(startup_sha256=sha(model().entry),
                  inputs={p:filehash(ROOT/p) for p in ("certify.py","weights.json","intervals.json","direct.py",
                                                       "predict.py","program.py","writer.py","lib/abi.json")})
    record("certificate.json", encode(result), create)
    print(result["signatures"], "signatures", result["byte_positions"], "byte positions",
          result["nonzero_operand_terms"], "operand terms")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
