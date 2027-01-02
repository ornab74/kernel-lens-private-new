"""Build or verify the shared primitives during development. No generation code imports this."""
from argparse import ArgumentParser
from pathlib import Path
from subprocess import check_output as run
from tempfile import TemporaryDirectory
import time
from shared import ROOT, align, check, encode, filehash, record, sha

FLAGS = "-c -std=c11 -O2 -fPIE -ffreestanding -fno-asynchronous-unwind-tables -fno-stack-protector " \
        "-fno-tree-loop-distribute-patterns -DPROOF_LIBRARY -Wall -Wextra -Werror"


def build(directory):
    tmp = Path(directory)
    o, lib, out = tmp/"runtime.o", tmp/"lib", tmp/"service.bin"
    root = ROOT/"lib"
    t = time.monotonic_ns()
    run(["gcc", *FLAGS.split(), "runtime.c", "-o", o], cwd=root)
    run(["ld", "--fatal-warnings", "-T", "library.ld", o, "-o", lib], cwd=root)
    run(["objcopy", "-O", "binary", "-j", ".service", lib, out])
    elapsed = time.monotonic_ns()-t
    check(not run(["nm", "-u", lib]), "unresolved library symbols")
    addresses = {}
    for row in run(["nm", "-n", lib], text=True).splitlines():
        address, kind, name = row.split()
        if kind == "T":
            check(name.startswith("op_"), "unexpected public routine")
            addresses[name[3:]] = int(address, 16)
    raw = out.read_bytes()
    sections = {p[0]: (int(p[1]), int(p[2])) for p in
                (s.split() for s in run(["size", "-A", lib], text=True).splitlines()) if p and p[0][0] == "."}
    length, address = sections[".state"]
    check(address == align(len(raw)) and sections[".service"] == (len(raw), 0) and
          len(sections) == 2 and len(set(addresses.values())) == len(addresses) and
          max(addresses.values()) < len(raw), "unexpected memory map")
    abi = dict(addresses=addresses, state_bytes=length, state_address=address, bytes=len(raw), sha256=sha(raw),
               source=filehash(root/"runtime.c"), layout=filehash(root/"library.ld"), flags=FLAGS,
               compiler=run(["gcc", "--version"], text=True).splitlines()[0],
               linker=run(["ld", "--version"], text=True).splitlines()[0])
    return raw, abi, elapsed


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    args = cli.parse_args()
    with TemporaryDirectory() as tmp:
        data, metadata, duration = build(tmp)
        record("lib/service.bin", data, args.create)
        record("lib/abi.json", encode(metadata), args.create)
        print(len(data), "bytes,", len(metadata["addresses"]), "primitives,", duration, "ns")
