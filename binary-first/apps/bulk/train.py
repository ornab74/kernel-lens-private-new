"""Refit the six-mode table dictionary and build a restricted numerical batch writer."""
from argparse import ArgumentParser
from certify import new_or_same
from chain import BODY, MAX_STEPS, COLUMN, RENDER, MAX_COLUMN
from chain_writer import DICT, ROW
from language import FILE, ROOT, POLICY, require
from many_writer import LIMIT, MAX_ROWS
from policy import restrict
from support import h, hashes, store
from table.train import MODEL, train
from wire import PAGE, File, terminate

HOME = ROOT/"bulk"
WRITER = HOME/"proof-batch"
SOURCES = ("bulk/PLAN.md", "bulk/train.py", "many_writer.py", "chain_writer.py", "table/train.py",
           "table/training.json", "table/proof-table", "wire.py", "language.py", "policy.py")


# The dense inference path is adapted from the original many_writer.py.
# Keep that published experiment immutable. The new writer uses a 23-row
# dictionary and a separate restricted startup with an explicit failure code.
def build(data):
    stride = ROW
    size = PAGE+len(data)
    src = (size+PAGE-1) & -PAGE
    dest = src+LIMIT+PAGE
    f = File(size, dest-src+MAX_ROWS*FILE)
    # Keep the predicted worker policy in the read-only page. Install
    # it before reading any input. The kernel copies it at setup.
    f.add("b89d000000 bf26000000 be01000000 31d2 4531d2 4531c0 0f05 85c0",
          ("0f85", "unavailable"),
          "498d87", PAGE+POLICY, "50 68", len(restrict())//8,
          "b83d010000 bf01000000 31f6 4889e2 0f05 4883c410 85c0",
          ("0f85", "unavailable"),
          "b827000000 0f05 4883f8ff", ("0f85", "unavailable"))
    f.add("4d8da7", src, "4d89e5 4d8db7", dest, "498dac24", LIMIT+1)
    f.block("read", "4889ea 4c29ea", ("0f84", "invalid"), "31c0 31ff 4c89ee 0f05",
            "4883f8fc", ("0f84", "read"), "4885c0", ("0f88", "io_error"), ("0f84", "ready"),
            "4901c5", ("e9", "read"))
    f.block("ready", "4531db")
    # r11 counts prompts. Inference performs no syscall until the entire
    # batch succeeds. r12 scans its input, r14 addresses the current ELF.
    f.block("next", "41ffc3 4181fb", MAX_ROWS, ("0f87", "invalid"),
            "498db7", PAGE, "4c89f7 b9", FILE//8, "f348a5", "4d8d86", COLUMN,
            "4531c9 498d9f", DICT, ("e8", "match"), ("0f85", "invalid"), ("e9", "consume"))
    f.block("match", "0fb60b 488d7301 4c89e7 f3a6 c3")
    f.block("separator", "6641813c24207c", ("0f85", "invalid"), "41807c240220",
            ("0f85", "invalid"), "4983c403 498d9f", DICT)
    f.block("more", "4881c3", stride, "803b00", ("0f84", "invalid"),
            ("e8", "match"), ("0f85", "more"))
    f.block("consume", "4989fc 440fb653", "1f",
            "4183fa02", ("0f84", "render"), "31c0 41803c2430", ("0f85", "digit"),
            "49ffc4 4585d2", ("0f85", "invalid"), ("e9", "predict"))
    f.block("digit", "410fb60c24 83e930 83f909", ("0f87", "invalid"), "486bc00a 4801c8",
            "89c1 4839c8", ("0f85", "invalid"), "49ffc4 41803c2420",
            ("0f85", "digit"), "4183fa03", ("0f85", "predict"), "3d", MAX_COLUMN,
            ("0f87", "invalid"), ("e9", "predict"))
    f.block("render", "41803c240a", ("0f85", "invalid"), "49ffc4 4585c9", ("0f84", "invalid"),
            "66418b87", PAGE+FILE, "66418900 4d8d86", RENDER, "31c0")
    f.block("predict")
    f.add("488d7320 660f6f06 660f6f4e10 b904000000")
    f.block("feature", "0fb6d0 c1e808 660f6ed2 f20f70d200 660f6cd2 4883c620",
            "660f6f1e 660fd5da 660ffdc3 660fd55610 660ffdca ffc9", ("0f85", "feature"))
    f.add("660f67c1 f3410f7f00 410fb6480f 41c6400f00")
    f.block("after", "85c9", ("0f84", "invalid"), "83f90f", ("0f87", "invalid"),
            "4183fa02", ("0f84", "complete"), "4183fa03", ("0f84", "first"),
            "4901c8 41ffc1 4181f9", MAX_STEPS, ("0f87", "invalid"), ("e9", "separator"))
    f.block("first", "4d8d86", BODY, ("e9", "separator"))
    f.block("complete", "4981c6", FILE, "4d39ec", ("0f82", "next"), ("0f85", "invalid"),
            "498db7", dest, "4c89f2 4829f2")
    f.block("write", "b801000000 bf01000000 0f05 4883f8fc", ("0f84", "write"),
            "4885c0", ("0f8e", "io_error"), "4801c6 4829c2", ("0f85", "write"), ("e9", "ok"))
    terminate(f)
    return f.finish(data)


def main(create=False):
    single, details = train()
    require(single == MODEL.read_bytes(), "different fitted model")
    table = single[PAGE:]
    require(table[POLICY:POLICY+120] == restrict() and len(details["matrix"]) == 23, "worker policy")
    raw = build(table)
    require(raw[PAGE:] == table and len(raw) == len(single), "different coefficients")
    new_or_same(WRITER, raw, create, executable=True)
    store(HOME/"model.json", dict(sources=hashes(*SOURCES), file=h(raw), size=len(raw),
                                  policy=h(restrict()), weights=h(table)), create)
    print(len(raw), "bytes,", h(raw))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
