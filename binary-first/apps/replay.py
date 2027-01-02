#!/usr/bin/env python3
"""Reproduce the published Proof application results. No timing or VM jobs are launched."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from language import ROOT, require

START = "773af7ef9fb7009886628060021a687dbdd997d2"
INVENTORY = ROOT/"RELEASE.sha256"


def load(path):
    return json.loads((ROOT/path).read_bytes())


def sha(data):
    return sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


def inventory():
    files = {}
    for line in INVENTORY.read_text().splitlines():
        digest, name = line.split("  ", 1)
        p = ROOT/name
        require(p.resolve() == p and p.is_relative_to(ROOT) and name not in files and
                p.is_file() and not p.is_symlink(), "inventory path "+name)
        require(sha(p.read_bytes()) == digest, "changed file "+name)
        files[name] = digest
    for line in (ROOT/"WRITERS.sha256").read_text().splitlines():
        digest, name = line.split()
        require(files[name] == digest, "writer identity")
    for file, field in (("training", "sources"), ("predictions", "checks"), ("validation", "sources"),
                        ("chain_training", "sources"), ("chains", "sources"), ("chain_recovery", "sources"),
                        ("many/models", "dependencies"), ("many/validation", "sources"),
                        ("limits", "sources"), ("compact/training", "source"),
                        ("compact/validation", "dependencies"), ("wide/training", "sources"),
                        ("wide/validation", "sources"), ("table/training", "sources"),
                        ("table/predictions", "sources"), ("table/verification", "sources"),
                        ("table/schedule", "sources"), ("boot/schedule", "input"),
                        ("bulk/model", "sources"), ("bulk/validation", "sources"),
                        ("bulk/schedule", "input")):
        for name, digest in load(file+".json")[field].items():
            require(files[name] == digest, file+" differs from "+name)
    print("Verified", len(files), "files and registered source hashes")
    return files


def history(files):
    require(git("rev-parse", "--is-shallow-repository").strip() == "false", "use full main history")
    paths = set(git("ls-files", "-z", "--", ".").rstrip("\0").split("\0"))
    require(paths == set(files) | {INVENTORY.name}, "inventory differs from Git")
    log = git("log", "--first-parent", "--reverse", "--format=%H", "--name-status",
              "--no-renames", START+"..HEAD", "--", ".")
    index, positions = {}, {}
    for line in log.splitlines():
        if not line:
            continue
        if "\t" not in line:
            revision = line
            positions[revision] = len(positions)
            continue
        kind, path = line.split("\t", 1)
        require(path.startswith("binary-first/apps/"), "unexpected path")
        index.setdefault(path.removeprefix("binary-first/apps/"), []).append((kind, revision))
    chains = [
        ["PLAN.md", "training.json", "predictions.json", "readback.py", "validation.json"],
        ["SEQUENCE.md", "chain_training.json", "chain_cases.py", "chains.json", "pipe_source.py"],
        ["chains.json", "chain_recovery.json", "timing/schedule.json", "timing/host.json.gz"],
        ["kernel/schedule.json", "kernel/results.json", "compact/PLAN.md", "compact/training.json",
         "compact/validation.json", "compact/schedule.json", "compact/results.json"],
        ["many/PLAN.md", "many/models.json", "many/validation.json", "many/schedule.json",
         "many/times.json.gz"],
        ["timing/results.json", "wide/PLAN.md", "wide/training.json", "wide/DATA.md",
         "wide/inputs/sources.json", "wide/validation.json", "wide/schedule.json", "wide/results.json"],
        ["wide/results.json", "table/PLAN.md", "table/training.json", "table/predictions.json",
         "table/reader.py", "table/verification.json", "table/results.json"],
        ["table/training.json", "table/data.json", "table/schedule.json", "table/host.json.gz"],
        ["table/stats/app", "table/stats/recovered.c"],
        ["table/histogram/app", "table/histogram/recovered.c"],
        ["boot/PLAN.md", "boot/schedule.json", "boot/results.json",
         "bulk/PLAN.md", "bulk/model.json", "bulk/validation.json", "bulk/schedule.json",
         "bulk/results.json"],
    ]
    for directory in ("kernel", "compact", "wide", "boot", "bulk"):
        names = [p for p in files if p.startswith(directory+"/observations/")]
        require(names, "missing raw evidence")
        chains.extend([[directory+"/schedule.json", p] for p in names])
    for family in ("find", "http", "sort", "png", "pipe", "gate"):
        prefix = "examples/"+family+"/"
        chains.append([prefix+("admit.cbpf" if family == "gate" else "app"), prefix+"recovered.c"])
    for seq in chains:
        prev = -1
        for path in seq:
            require(len(index[path]) == 1 and index[path][0][0] == "A", "historical rewrite "+path)
            order = positions[index[path][0][1]]
            require(prev < order, "sequence "+str(seq))
            prev = order
    print("Verified", len(chains), "first-parent publication sequences")


def evidence():
    from chain_cases import panel
    from chain_eval import summarize
    from chain import prompt
    from evidence import load as unpack, encoded
    from wide_data import fixture, NAMES
    from datasets import corpus
    import benchmark_results
    import kernel_results
    import many_bench
    import packed_results
    import studio
    import wide_results
    from table import data as table_data, results as table_results
    from table.panel import queries
    from boot import run as guest_check
    from bulk import results as batch_results
    from support import store
    corpus()
    for key in NAMES:
        fixture(key)
    rows = unpack(ROOT/"chains.json.gz")
    stats = load("chains.json")
    require(summarize(rows) == stats["stats"] and sha(encoded(rows)) == stats["records"], "TSV results")
    recovered = unpack(ROOT/"chain_recovery.json.gz")
    wide = unpack(ROOT/"wide/queries.json.gz")
    require(sha(encoded(recovered)) == load("chain_recovery.json")["recovery"] and
            sha(encoded(wide)) == load("wide/validation.json")["sequences"], "C records")
    for item, row, c, pair in zip(panel(), rows, recovered, wide, strict=True):
        n, mode, spec, data = item
        require(n == row["id"] and mode == row["group"] and row["prompt"] == sha(prompt(*spec)) and
                row["input"] == sha(data) and all(len(x) == 64 for x in [c, *pair]), "query record")
    store(benchmark_results.RESULTS, benchmark_results.compute(benchmark_results.TARGET), False)
    store(kernel_results.KERNEL/"results.json", kernel_results.evaluate(kernel_results.RESULTS), False)
    store(packed_results.HOME/"results.json", packed_results.compute(packed_results.FOLDER), False)
    many_bench.analyze()
    wide_results.main()
    table_data.data()
    predictions = unpack(ROOT/"table/queries.json.gz")
    sources = unpack(ROOT/"table/recovery.json.gz")
    require(sha(encoded(predictions)) == load("table/predictions.json")["records"] and
            sha(encoded(sources)) == load("table/verification.json")["records"] and
            len({r[3] for r in predictions}) == len(set(sources)) == len(predictions) == 4608,
            "third table records")
    for (i, spec, raw, parent), row, code in zip(queries(), predictions, sources, strict=True):
        require(row[:3] == [i, sha(prompt(*spec)), sha(raw)] and len(code) == 64 and
                (parent is None or row[4] == parent), "table inputs")
    table_results.main()
    guest_check.replay()
    batch_results.main()
    require(studio.OUTPUT.read_bytes() == studio.report().encode(), "browser presentation")
    print("Verified all saved execution counts, host comparisons and the offline studio")


def run(*command, cwd=ROOT):
    print("Running", *command, flush=True)
    subprocess.run([sys.executable, "-B", *command], cwd=cwd, check=True)


def fixed_panel(files):
    """Recreate the template directory seen by the frozen first validator."""
    templates = {p for p in files if p.startswith("source/") and p.endswith(".inc")}
    first = {p for p in load("validation.json")["sources"] if p.startswith("source/")}
    require(templates == first | {"source/pipe.inc"} and len(first) == 7,
            "unexpected first-release template set")
    # validate.py hashes every template it sees. The TSV template arrived
    # later and is independently checked by chain_validate.py. Keep the
    # original script, raw observations and the user's checkout untouched.
    with TemporaryDirectory() as d:
        folder = Path(d)
        for name, digest in files.items():
            if name == "source/pipe.inc":
                continue
            path = folder/name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/name, path)
            require(sha(path.read_bytes()) == digest, "staging "+name)
        (folder/"proof-apps").chmod(0o700)
        run("validate.py", "--tiny", cwd=folder)


def main():
    os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true", help="verify main-branch publication order")
    parser.add_argument("--full", action="store_true", help="repeat all native, GCC and TinyCC contracts")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--browser", action="store_true", help="compare the offline JavaScript and Linux files")
    args = parser.parse_args()
    require(1 <= args.workers <= 6, "choose 1 to 6 workers")
    files = inventory()
    if args.history:
        history(files)
    for script in ("writer.py", "chain_writer.py", "packed_writer.py", "many_writer.py", "wide_train.py"):
        run(script)
    run("-m", "table.train")
    run("-m", "bulk.train")
    run("-m", "unittest", "test_apps", "test_revised", "test_table")
    run("certify.py")
    evidence()
    if args.browser:
        run("studio.py", "--browser")
    if args.full:
        workers = str(args.workers)
        fixed_panel(files)
        for cmd in (("limits.py", "--tiny"),
                    ("packed_validate.py", "--tiny"), ("chain_eval.py",),
                    ("chain_validate.py", "--tiny", "--workers", workers),
                    ("wide_validate.py", "--rebuild", "--workers", workers),
                    ("many_validate.py",), ("benchmark.py", "fixtures"),
                    ("-m", "table.panel"), ("-m", "table.verify", "--rebuild", "--workers", workers),
                    ("-m", "table.external"), ("-m", "bulk.validate")):
            run(*cmd)
    print("Proof replay passed")


if __name__ == "__main__":
    main()
