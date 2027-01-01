"""Retain rejected counter streams without changing a frozen collector.

Only observe dedicated scratch files created by a child measurement job. A
runner's temporary directory disappears before its parent sees the error.
Keep read-only file handles until the child exits. Read a counter stream only
if its associated serial hash is in the published rejection directory.
"""

import argparse
from base64 import b64decode, b64encode
from contextlib import ExitStack
import gzip
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile

from ..forward import design as forward
from ..transport import design as transport
from .design import DATA, require
from .records import LIMIT, digest, parse, unpack, write_or_verify


STUDIES = {"unseen": (DATA, ["hyperscale.unseen.collect"]),
           "transport": (transport.DATA, ["hyperscale.transport.study", "collect"]),
           "forward": (forward.DATA, ["hyperscale.forward.study", "collect"]),
           "drill": (DATA.parents[1]/"shadow/exercise", ["hyperscale.shadow.drill", "collect"])}


def watch(scratch, opened, stack):
    for path in scratch.glob("field-*/counters.csv"):
        if path in opened:
            continue
        try:
            log = stack.enter_context(path.with_name("serial.txt").open("rb"))
            counters = stack.enter_context(path.open("rb"))
        except FileNotFoundError:
            continue
        opened[path] = log, counters


def preserve(dest, failures, handles, error):
    """Join on the full SHA-256 of the serial file, never on order or a timestamp."""
    expected = {}
    for file in failures:
        raw = file.read_bytes()
        with gzip.open(file) as stream:
            doc = parse(stream.read(LIMIT))
        files = unpack(raw, doc["assignment"], ("serial.txt",))
        key = sha256(files["serial.txt"]).hexdigest()
        require(file.name.endswith("."+key[:16]) and key not in expected, "ambiguous rejection")
        expected[key] = (file, doc["assignment"])
    identified = set()
    for log, stream in handles:
        log.seek(0)
        key = sha256(log.read(LIMIT)).hexdigest()
        if key not in expected:
            continue
        require(key not in identified, "duplicate rejected serial logs")
        identified.add(key)
        file, row = expected[key]
        stream.seek(0)
        raw = stream.read(LIMIT)
        require(len(raw) < LIMIT, "oversize counter stream")
        record = {"assignment": row, "rejection": str(file.relative_to(dest)),
                  "rejection_sha256": digest(file), "serial_sha256": key,
                  "counter_sha256": sha256(raw).hexdigest(), "counters_csv": b64encode(raw).decode(),
                  "runner_errors": error}
        write_or_verify(dest/"diagnostics"/(key+".json"), record)
        print("Preserved rejected counters for", row, flush=True)
    if expected.keys() != identified:
        print("No counter handle for", sorted(expected.keys()-identified), file=sys.stderr)


def verify(dest):
    for file in sorted((dest/"diagnostics").glob("*.json")):
        doc = parse(file.read_bytes())
        rejected = (dest/doc["rejection"]).resolve()
        require(rejected.is_relative_to((dest/"failures").resolve()) and
                digest(rejected) == doc["rejection_sha256"], "different rejection")
        log = unpack(rejected.read_bytes(), doc["assignment"], ("serial.txt",))["serial.txt"]
        require(file.stem == doc["serial_sha256"] == sha256(log).hexdigest()
                and doc["counter_sha256"] == sha256(b64decode(doc["counters_csv"], validate=True)).hexdigest(),
                "rejection diagnostic mismatch")


def run(study, scratch, args):
    dest, command = STUDIES[study]
    require(not any(s.startswith(("--dest", "--scratch")) for s in args),
            "the capture tool manages scratch and uses the study's registered destination")
    before = set((dest/"failures").rglob("*.gz.*"))
    with TemporaryDirectory(prefix="retain-", dir=scratch) as root, ExitStack() as stack:
        tmp = Path(root)
        opened = {}
        err = stack.enter_context(TemporaryFile(dir=tmp))
        invocation = [sys.executable, "-B", "-m", *command, *args, "--scratch", root]
        with subprocess.Popen(invocation, stderr=err) as process:
            while True:
                try:
                    status = process.wait(timeout=2)
                    break
                except subprocess.TimeoutExpired:
                    watch(tmp, opened, stack)
        err.seek(0)
        message = err.read().decode(errors="replace")
        if message:
            print(message, file=sys.stderr, end="")
        new = set((dest/"failures").rglob("*.gz.*"))-before
        # Persist only validation errors, excluding command lines and absolute paths.
        errors = [s for s in message.splitlines() if re.fullmatch(
            r"ValueError: [A-Za-z0-9 _.,=-]{1,160}", s)]
        if new:
            preserve(dest, new, opened.values(), errors)
        verify(dest)
        return status


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("study", choices=STUDIES)
    cli.add_argument("--scratch", type=Path, required=True)
    if "--" not in sys.argv:
        cli.error("put the original measurement arguments after --")
    pos = sys.argv.index("--")
    args = cli.parse_args(sys.argv[1:pos])
    raise SystemExit(run(args.study, args.scratch.resolve(), sys.argv[pos+1:]))
