"""Fit a version of the telemetry program with two word comparisons."""
from argparse import ArgumentParser
from struct import pack

import certify
from fit import fit, matrix, train
from language import ROOT, choices, name, require
from support import h, hashes, store
from writer import build

HOME = ROOT/"compact"
WRITER = HOME/"proof-apps"
TRAINED = HOME/"training.json"


def compact(bits):
    v, wide, high, many, more = bits
    prefix = 0x544b0000 | ((1+v) << 8)
    length = 256 if wide else 32
    devices, events = (64 if many else 16), (32 if more else 8)
    outside = ((devices-1) << 16 | (events-1) << 8) ^ 0xffffffff
    code = [
        (0x80, 0, 0, 0),                          # load frame length
        (0x15, 0, 7, length),
        (0x20, 0, 0, 0),                          # first network-order word
        (0x35, 0, 5, prefix+(5 if high else 2)),
        (0x25, 4, 0, prefix+7),
        (0x20, 0, 0, 4),                          # second network-order word
        (0x14, 0, 0, 0x00010100),                 # subtract two lower bounds
        (0x45, 1, 0, outside),                    # reject any outside bit
        (0x06, 0, 0, 0xffffffff),
        (0x06, 0, 0, 0),
    ]
    return b"".join(pack("<HBBI", *insn) for insn in code)


def train_compact(create=False):
    models, _ = train()
    labels = {bits: compact(bits) for bits in choices(0)}
    models["gate"] = matrix(fit(labels))
    raw, n = build(models)
    certify.new_or_same(WRITER, raw, create, executable=True)
    record = dict(training={name("gate", b): h(v) for b, v in labels.items()},
                  matrix=h(models["gate"]), source=hashes("packed_writer.py", "training.json", "writer.py",
                                                         "language.py", "fit.py"),
                  writer=h(raw), size=len(raw), instructions=n)
    store(TRAINED, record, create)
    print(record["writer"], len(raw), "bytes")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    train_compact(**vars(cli.parse_args()))
