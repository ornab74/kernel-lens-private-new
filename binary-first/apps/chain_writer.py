"""Build or verify the freestanding, fixed-point sequence predictor."""
from argparse import ArgumentParser

from chain import BODY, COLUMN, MAX_COLUMN, MAX_STEPS, RENDER
from chain_fit import ROW, train
from language import FILE, ROOT, require
from support import h, hashes, store
from wire import File, PAGE, terminate

MODEL = ROOT/"proof-pipe"
DICT = PAGE+FILE+16
LIMIT = 4096
SOURCES = ("wire.py", "runtime.py", "policy.py", "language.py", "chain.py",
           "chain_fit.py", "chain_writer.py")


def build(data):
    size = PAGE+len(data)
    src = (size+PAGE-1) & -PAGE
    dest = src+2*PAGE
    f = File(size, 4*PAGE)
    # r12..r13 = unconsumed prompt, r14 = output file, r15 = model.
    f.add("4d8da7", src, "4d89e5 4d8db7", dest, "498dac24", LIMIT)
    f.block("read", "4889ea 4c29ea", ("0f84", "invalid"),
            "31c0 31ff 4c89ee 0f05 4883f8fc", ("0f84", "read"),
            "4885c0", ("0f88", "io_error"), ("0f84", "trim"), "4901c5", ("e9", "read"))
    f.block("trim", "4d39ec", ("0f84", "invalid"), "41807dff0a", ("0f85", "start"),
            "49ffcd 4d39ec", ("0f84", "invalid"), "41807dff0d", ("0f85", "start"), "49ffcd")
    # Copy the observed invariant bytes. Both the argument stubs and the
    # variable-length instruction stream are still zero at this point.
    f.block("start", "498db7", PAGE, "4c89f7 b9", FILE//8, "f348a5",
            "4d8d86", COLUMN, "4531c9 498d9f", DICT,
            ("e8", "match"), ("0f85", "invalid"), ("e9", "consume"))
    f.block("match", "0fb60b 488d7301 4c89e7 f3a6 c3")
    f.block("separator", "6641813c24207c", ("0f85", "invalid"),
            "41807c240220", ("0f85", "invalid"), "4983c403 498d9f", DICT)
    f.block("more", "4881c3", ROW, "803b00", ("0f84", "invalid"),
            ("e8", "match"), ("0f85", "more"))
    f.block("consume", "4989fc 440fb6531f 4183fa02", ("0f84", "render"),
            "31c0 41803c2430", ("0f85", "digit"),
            "49ffc4 4585d2", ("0f85", "invalid"), ("e9", "predict"))
    # Canonical decimal with a widened overflow check. The gap before
    # dest is zeroed BSS, so truncated input cannot match a complete word.
    f.block("digit", "410fb60c24 83e930 83f909", ("0f87", "invalid"), "486bc00a 4801c8",
            "89c1 4839c8", ("0f85", "invalid"), "49ffc4 41803c2420",
            ("0f85", "digit"), "4183fa03", ("0f85", "predict"),
            "3d", MAX_COLUMN, ("0f87", "invalid"), ("e9", "predict"))
    f.block("render", "4d39ec", ("0f85", "invalid"), "4585c9", ("0f84", "invalid"),
            "66418b87", PAGE+FILE, "66418900 4d8d86", RENDER, "31c0")
    # Signed 16-bit linear projection y = W0 + sum(x_i W_i) for four
    # unsigned byte features. No operator-specific instruction templates
    # or operand patch locations occur in this routine.
    f.block("predict", "488d7320 660f6f06 660f6f4e10 b904000000")
    f.block("feature", "0fb6d0 c1e808 660f6ed2 f20f70d200 660f6cd2 4883c620",
            "660f6f1e 660fd5da 660ffdc3 660fd55610 660ffdca ffc9", ("0f85", "feature"))
    f.add("660f67c1 f3410f7f00 410fb6480f 41c6400f00 85c9", ("0f84", "invalid"),
          "83f90f", ("0f87", "invalid"), "4183fa02", ("0f84", "emit"),
          "4183fa03", ("0f84", "first"), "4901c8 41ffc1 4181f9", MAX_STEPS,
          ("0f87", "invalid"), ("e9", "separator"))
    f.block("first", "4d8d86", BODY, ("e9", "separator"))
    f.block("emit", "ba", FILE, "4c89f6")
    f.block("write", "b801000000 bf01000000 0f05 4883f8fc", ("0f84", "write"),
            "4885c0", ("0f8e", "io_error"), "4801c6 4829c2", ("0f85", "write"), ("e9", "ok"))
    terminate(f)
    return f.finish(data), len(f.raw)-320


def train_writer():
    data, fit = train()
    raw, n = build(data)
    fit.update(writer=h(raw), size=len(raw), instructions=n, sources=hashes(*SOURCES))
    return raw, fit


def main(create=False):
    raw, fit = train_writer()
    if create and not MODEL.exists():
        with MODEL.open("xb") as f:
            f.write(raw)
        MODEL.chmod(0o755)
    require(MODEL.read_bytes() == raw, "different fitted model")
    store(ROOT/"chain_training.json", fit, create)
    print(fit["examples"], "training files,", len(raw), "bytes,", fit["instructions"],
          "native predictor bytes,", fit["writer"])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
