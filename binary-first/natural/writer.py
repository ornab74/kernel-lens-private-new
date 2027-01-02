"""Numerically generate the application text, then serialize a static position-independent ELF."""
from functools import lru_cache
from struct import pack

from predict import predictor
from program import BINARY, BRANCH, validate
from shared import DATA, ENTRY, LIB, PAGE, STEPS, MAX_FILE, align, check, library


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


def literal_data(strings):
    return pack("<I", len(strings)-1)+b"".join(pack("<I", len(s))+s for s in strings[1:])


def header(pool_size, text_size, library_size, state_size):
    text_offset = align(DATA+pool_size)
    service_offset = align(text_offset+text_size)
    state_address = LIB+align(library_size)
    layout = [
        (1, 4, 0, 0, DATA+pool_size, DATA+pool_size),
        (1, 5, text_offset, ENTRY, text_size, text_size),
        (1, 5, service_offset, LIB, library_size, library_size),
        (1, 6, 0, state_address, 0, state_size),
        (0x6474E551, 6, 0, 0, 0, 0),
    ]
    ident = b"\x7fELF\x02\x01\x01"
    result = pack("<16sHHIQQQIHHHHHH", ident, 3, 62, 1, ENTRY, 64, 0, 0, 64, 56, len(layout), 0, 0, 0)
    for tag, perm, offset, vaddr, f, m in layout:
        result += pack("<IIQQQQQQ", tag, perm, offset, vaddr, vaddr, f, m, PAGE if tag == 1 else 16)
    return result.ljust(DATA, b"\0")


@lru_cache(maxsize=1)
def services():
    return library()


def image(plan):
    lib, abi = services()
    text = predict_text(plan, abi["addresses"])
    pool = literal_data(plan.strings)
    prefix = header(len(pool), len(text), len(lib), abi["state_bytes"])+pool
    raw = prefix.ljust(align(len(prefix)), b"\0")+text.ljust(align(len(text)), b"\0")+lib
    check(len(raw) <= MAX_FILE, "file limit")
    return raw
