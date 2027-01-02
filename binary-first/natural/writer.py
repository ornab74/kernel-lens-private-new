"""Numerically generate the application text, then serialize a static position-independent ELF."""
from elf import services, wrap

from predict import predictor
from program import BINARY, BRANCH, validate
from shared import DATA, ENTRY, LIB, STEPS, check


def instruction_stream(plan):
    """Expand the ABI. First use labels, never backpatch the output bytes."""
    yield [("pool", ("pool", 0)), ("call", ("routine", "start")), ("base", 0), ("budget", STEPS)]
    for action in plan.code:
        op, args = action.op, action.args
        words = []
        branch = op == "jump" or op in BRANCH
        if branch:
            words += [("tick", 0), ("exhausted", ("routine", "limit"))]
        reg = 0
        for k, x in args:
            if k in ("d", "l"):
                continue
            if k == "v":
                words.append(("read"+str(reg), 8*(16+x)))
            elif k == "n":
                words.append(("const"+str(reg), x))
            else:
                words.append(("id"+str(reg), x))
            reg += 1
        if branch:
            if op in BRANCH:
                words.append(("compare", 0))
            words.append((op, ("label", args[-1][1])))
        elif op == "set" or op in BINARY:
            words.append(("copy", 0))
            if op in ("min", "max"):
                words.append(("compare", 0))
            if op != "set":
                words.append((op, 0))
        else:
            words.append(("call", ("routine", op)))
        if args and args[0][0] == "d":
            words.append(("save", 8*(16+args[0][1])))
        yield words


def predict_text(plan, routines):
    """The model supplies each length, all opcodes, addressing bytes and displacements."""
    net = predictor()
    blocks = list(instruction_stream(validate(plan)))
    pc = ENTRY
    addresses = []
    for block in blocks:
        addresses.append(pc)
        pc += sum(net.widths[op] for op, _ in block)
    check(pc <= LIB, "program too large")
    targets = addresses[1:]
    image = bytearray()
    for block in blocks:
        for op, x in block:
            if type(x) is tuple:
                space, item = x
                dest = (targets[item] if space == "label" else
                        LIB+routines[item] if space == "routine" else DATA)
                x = dest-(ENTRY+len(image)+net.widths[op])
                check(-(1 << 31) <= x < (1 << 31), "relative reference")
            image.extend(net.word(op, x))
    check(ENTRY+len(image) == pc, "inconsistent lengths")
    return bytes(image)


def image(plan):
    _, abi = services()
    return wrap(plan, predict_text(plan, abi["addresses"]))
