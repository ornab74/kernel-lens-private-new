"""Fit the revised workers using the original splits and fixed native predictor code."""
from argparse import ArgumentParser

from wide import search, integer, access, picture, chain
import chain_fit
import chain_writer
import writer
from chain import BODY, COLUMN, RENDER
from certify import new_or_same
from fit import fit, matrix
from language import LANGUAGE, ROOT, choices, name, require
from packed_writer import compact
from support import h, hashes, store

HOME = ROOT/"wide"
APPS = HOME/"proof-apps"
PIPE = HOME/"proof-pipe"
LABEL = dict(find=search.build, sort=integer.build, http=access.build,
             png=picture.build, gate=compact)
SOURCES = ("wide_train.py", "training.json", "chain_training.json", "compact/training.json",
           "wide/search.py", "wide/integer.py", "wide/scanner.py", "wide/chain.py",
           "wide/access.py", "wide/picture.py", "chain_fit.py", "chain_writer.py",
           "fit.py", "writer.py", "wire.py", "policy.py", "runtime.py", "language.py")


def sequence():
    # Reobserve the invariant part on the revised one-step images.
    # Check that every local response is unchanged before reusing the
    # already fitted coefficient matrices and the token vocabulary.
    table, prior = chain_fit.train()
    body = None
    hashes = []
    for (c, steps, out), old in zip(chain_fit.samples(), prior["labels"], strict=True):
        fresh = chain.label(c, steps, out)
        hashes.append(h(fresh))
        neutral = bytearray(fresh)
        for start, length in ((COLUMN, 7), (RENDER, 7), (BODY, 13)):
            neutral[start:start+length] = bytes(length)
        if body is None:
            body = bytes(neutral)
        require(neutral == body, "not a shared runtime")
        require(h(table[:COLUMN]+fresh[COLUMN:]) == old["elf"], "local byte label differs")
    raw, _ = chain_writer.build(body+table[len(body):])
    return raw, hashes


def main(create=False):
    weights, labels = {}, {}
    for k in LANGUAGE:
        train = {b: LABEL[k](b) for b in choices(0)}
        weights[k] = matrix(fit(train))
        labels[k] = {name(k, b): h(r) for b, r in train.items()}
    app, _ = writer.build(weights)
    pipe, ids = sequence()
    new_or_same(APPS, app, create, executable=True)
    new_or_same(PIPE, pipe, create, executable=True)
    store(HOME/"training.json", dict(labels=labels, pipe=ids, writers={APPS.name: h(app), PIPE.name: h(pipe)},
                                     weights={k: h(v) for k, v in weights.items()}, sources=hashes(*SOURCES)), create)
    print(h(app), h(pipe))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
