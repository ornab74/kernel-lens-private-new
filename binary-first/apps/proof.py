#!/usr/bin/env python3
"""Optional checked front end for the two native writers and independent C readers."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess

from language import command, ROOT
import pipe_source
import packed_reader
import readback


def describe(raw):
    try:
        reader = packed_reader if len(raw) == 80 else readback
        family, fields, literal = reader.decode(raw)
    except ValueError:
        col, steps, mode = pipe_source.decode(raw)
        text = " | ".join([f"column {col}", *(f"{w} {n}" for w, n in steps), mode])
        family, reader = "pipe", pipe_source
    else:
        text = command(family, tuple(fields.values()), literal).decode("ascii")
    return {"target": family, "bytes": len(raw), "sha256": sha256(raw).hexdigest(),
            "prompt": text}, reader


def checked_writer(name):
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("the native writers require Linux x86-64")
    writer = ROOT/name
    digests = {file: digest for digest, file in (line.split() for line in
               (ROOT/"WRITERS.sha256").read_text().splitlines())}
    if sha256(writer.read_bytes()).hexdigest() != digests[name]:
        raise ValueError("writer checksum differs")
    return writer


def checked(prompt, compact=False):
    if compact and not prompt.startswith("accept telemetry "):
        raise ValueError("--compact is for the telemetry policy")
    name = "proof-pipe" if prompt.startswith("column ") else "proof-apps"
    writer = checked_writer("compact/proof-apps" if compact else name)
    raw_prompt = prompt.encode("ascii")
    if len(raw_prompt) >= 4095:
        raise ValueError("too long")
    proc = subprocess.run([writer], input=raw_prompt+b"\n", capture_output=True, timeout=5, env={})
    if proc.returncode == 2 and not proc.stdout:
        raise ValueError("unsupported prompt, see the grammar in README.md")
    if proc.returncode or proc.stderr:
        raise ValueError("writer failed")
    info, _ = describe(proc.stdout)
    if info["prompt"] != prompt:
        raise ValueError("decoded behavior does not correspond to the requested prompt")
    return info, proc.stdout


def save(path, data, program=False):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        if program:
            os.fchmod(f.fileno(), 0o700)


def main():
    cli = ArgumentParser(description=__doc__)
    cmds = cli.add_subparsers(dest="action", required=True)
    write = cmds.add_parser("write", help="generate a file and independently check its decoded behavior")
    write.add_argument("prompt")
    write.add_argument("output", type=Path)
    write.add_argument("--compact", action="store_true", help="emit the certified ten-instruction policy")
    for k in ("read", "recover"):
        p = cmds.add_parser(k, help="identify an image" if k == "read" else "write readable C")
        p.add_argument("image", type=Path)
        if k == "recover":
            p.add_argument("output", type=Path)
    args = cli.parse_args()
    try:
        if args.action == "write":
            info, raw = checked(args.prompt, args.compact)
            save(args.output, raw, info["target"] != "gate")
        else:
            with args.image.open("rb") as f:
                raw = f.read(4609)
            info, reader = describe(raw)
            if args.action == "recover":
                save(args.output, reader.source(raw))
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        cli.error(str(exc))
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
