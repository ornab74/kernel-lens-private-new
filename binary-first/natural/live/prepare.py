"""Build the interactive primitive library once. Ordinary generation never imports this file."""
from argparse import ArgumentParser
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import build_lib
from shared import DATA, ENTRY, LIB, ROOT, STEPS, check, encode, filehash, record, sha

HERE = ROOT/"live"


def source():
    original = (ROOT/"lib/runtime.c").read_text()
    # Reuse every other operation, limit and the complete syscall filter without changes.
    a = original.index("    for (;;) {\n        I got = kernel(0, 0,")
    b = original.index("    return slots;",a)
    c = original.index("I op_line(void)")
    d = original.index("I op_token(void)",c)
    return (original[:a]+original[b:c]+(HERE/"line.c").read_text()+original[d:]).encode()


def entry(address):
    from predict import predictor
    net = predictor()
    buf = bytearray()
    for op,target in (("pool",DATA),("call",LIB+address)):
        buf.extend(net.word(op,target-(ENTRY+len(buf)+net.widths[op])))
    return bytes(buf)+net.word("base",0)+net.word("budget",STEPS)


def build(create):
    record(HERE/"weights.json",(ROOT/"weights.json").read_bytes(),create)
    record(HERE/"lib/runtime.c",source(),create)
    record(HERE/"lib/library.ld",(ROOT/"lib/library.ld").read_bytes(),create)
    with TemporaryDirectory() as tmp:
        previous = build_lib.ROOT
        try:
            build_lib.ROOT = HERE
            service,abi,ns = build_lib.build(tmp)
        finally:
            build_lib.ROOT = previous
    record(HERE/"lib/service.bin",service,create)
    record(HERE/"lib/abi.json",encode(abi),create)
    original = json.loads((ROOT/"lib/abi.json").read_bytes())
    base = json.loads((ROOT/"intervals.json").read_bytes())
    check(base["abi"]==filehash(ROOT/"lib/abi.json") and
          bytes(base["entry"])==entry(original["addresses"]["start"]),"unexpected standard ABI")
    check(set(original["addresses"])==set(abi["addresses"]),"lost operation")
    adjusted = deepcopy(base)
    adjusted.update(abi=filehash(HERE/"lib/abi.json"),entry=list(entry(abi["addresses"]["start"])))
    record(HERE/"intervals.json",encode(adjusted),create)
    moved = [k for k,v in abi["addresses"].items() if v!=original["addresses"][k]]
    record(HERE/"transfer.json",encode(dict(
        batch=filehash(ROOT/"intervals.json"),live=filehash(HERE/"intervals.json"),
        abi=filehash(HERE/"lib/abi.json"),library=sha(service),original_source=original["source"],
        source=abi["source"],changed_addresses=moved,entry_changed=adjusted["entry"]!=base["entry"],
        changed_factors=sorted(k for k in base if base[k]!=adjusted[k] and k not in ("entry","abi")))),create)
    print(len(service),"bytes,",len(moved),"new primitive addresses, startup unchanged",base["entry"]==adjusted["entry"],
          "build",ns,"ns")


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--create",action="store_true")
    build(parser.parse_args().create)
