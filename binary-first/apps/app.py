#!/usr/bin/env python3
"""Write a checked Linux application or policy, inspect it, or recover C from the file alone."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess

from language import ROOT, require
import proof
from table import reader as table_reader
import wide_reader


def describe(raw):
    try:
        text = table_reader.request(raw)
    except ValueError:
        pass
    else:
        return dict(revision="table", target="pipe", bytes=len(raw), sha256=sha256(raw).hexdigest(),
                    prompt=text.decode("ascii")), table_reader
    try:
        request = wide_reader.request(raw)
    except ValueError:
        info, reader = proof.describe(raw)
        info["revision"] = "first"
    else:
        k, _, _ = wide_reader.decode(raw)
        info = dict(revision="compact" if k == "gate" else "revised", target=k, bytes=len(raw),
                    sha256=sha256(raw).hexdigest(), prompt=request.decode("ascii"))
        reader = wide_reader
    return info, reader


def write(text, original=False, second=False):
    require(not (original and second), "select only one writer version")
    if original:
        info, raw = proof.checked(text)
        return dict(info, revision="first"), raw
    require(platform.system() == "Linux" and platform.machine() == "x86_64", "requires Linux x86-64")
    column = text.startswith("column ")
    if column and not second:
        writer = ROOT/"table/proof-table"
        digest = json.loads((ROOT/"table/training.json").read_bytes())["writer"]
        decoder = table_reader
    else:
        writer = ROOT/"wide"/("proof-pipe" if column else "proof-apps")
        digest = json.loads((ROOT/"wide/training.json").read_bytes())["writers"][writer.name]
        decoder = wide_reader
    require(sha256(writer.read_bytes()).hexdigest() == digest, "writer checksum")
    prompt = text.encode("ascii")+b"\n"
    require(len(prompt) < 4096, "prompt is too long")
    p = subprocess.run([writer], input=prompt, capture_output=True, timeout=5, env={})
    require(p.returncode == 0 and not p.stderr, "unsupported prompt or writer failure, see README.md")
    meta, reader = describe(p.stdout)
    require(reader is decoder and meta["prompt"] == text, "unexpected instruction sequence")
    return meta, p.stdout


def main():
    cli = ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    w = commands.add_parser("write", help="prompt to a new file, read back and checked before saving")
    w.add_argument("prompt")
    w.add_argument("destination", type=Path)
    versions = w.add_mutually_exclusive_group()
    versions.add_argument("--original", action="store_true", help="use the first application and policy writers")
    versions.add_argument("--second", action="store_true", help="use the second table runtime")
    for action in ("read", "recover"):
        r = commands.add_parser(action, help="inspect bytes" if action == "read" else "write equivalent C")
        r.add_argument("file", type=Path)
        if action == "recover":
            r.add_argument("destination", type=Path)
    args = cli.parse_args()
    try:
        if args.action == "write":
            info, raw = write(args.prompt, args.original, args.second)
            proof.save(args.destination, raw, info["target"] != "gate")
        else:
            with args.file.open("rb") as f:
                raw = f.read(4609)
            info, reader = describe(raw)
            if args.action == "recover":
                proof.save(args.destination, reader.source(raw))
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        cli.error(str(exc))
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
