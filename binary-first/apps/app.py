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
import wide_reader


def describe(raw):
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


def write(text, original=False):
    if original:
        return proof.checked(text)
    require(platform.system() == "Linux" and platform.machine() == "x86_64", "requires Linux x86-64")
    writer = ROOT/"wide"/("proof-pipe" if text.startswith("column ") else "proof-apps")
    trained = json.loads((ROOT/"wide/training.json").read_bytes())
    require(sha256(writer.read_bytes()).hexdigest() == trained["writers"][writer.name], "writer checksum")
    prompt = text.encode("ascii")+b"\n"
    require(len(prompt) < 4096, "prompt is too long")
    p = subprocess.run([writer], input=prompt, capture_output=True, timeout=5, env={})
    require(p.returncode == 0 and not p.stderr, "unsupported prompt or writer failure, see README.md")
    meta, reader = describe(p.stdout)
    require(reader is wide_reader and meta["prompt"] == text, "unexpected instruction sequence")
    return meta, p.stdout


def main():
    cli = ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    w = commands.add_parser("write", help="prompt to a new file, read back and checked before saving")
    w.add_argument("prompt")
    w.add_argument("destination", type=Path)
    w.add_argument("--original", action="store_true", help="use the first worker and policy measurements")
    for action in ("read", "recover"):
        r = commands.add_parser(action, help="inspect bytes" if action == "read" else "write equivalent C")
        r.add_argument("file", type=Path)
        if action == "recover":
            r.add_argument("destination", type=Path)
    args = cli.parse_args()
    try:
        if args.action == "write":
            info, raw = write(args.prompt, args.original)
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
