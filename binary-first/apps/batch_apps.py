#!/usr/bin/env python3
"""Check every TSV prompt and image before writing a new directory of programs."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess

from language import FILE
from proof import checked_writer, describe, save


def unpack(data, raw):
    texts = data.decode("ascii").split("\n")
    if not 2 <= len(texts) <= 257 or texts.pop() or not all(texts):
        raise ValueError("expected 1 to 256 nonempty lines with a final LF")
    if len(raw) != FILE*len(texts):
        raise ValueError("incomplete batch")
    items = []
    for i, request in enumerate(texts):
        program = raw[i*FILE:(i+1)*FILE]
        info, reader = describe(program)
        if info["target"] != "pipe" or info["prompt"] != request:
            raise ValueError(f"file differs from request on line {i+1}")
        items.append((info, program, reader))
    return items


def output(data, raw, folder, sources=False):
    items = unpack(data, raw)
    manifest = []
    # Unknown inputs, model errors and recognition failures cannot leave
    # a partial directory. The manifest is last so storage errors are visible.
    folder.mkdir(mode=0o700)
    for i, (info, program, reader) in enumerate(items, 1):
        name = f"app-{i:03d}"
        save(folder/name, program, True)
        if sources:
            save(folder/(name+".c"), reader.source(program))
        manifest.append(dict(file=name, **info))
    save(folder/"manifest.json", (json.dumps(manifest, indent=2)+"\n").encode())
    return len(manifest)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("prompts", type=Path)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--sources", action="store_true", help="also recover each standalone C file")
    cli.add_argument("--dense", action="store_true", help="use the full linear model")
    args = cli.parse_args()
    try:
        writer = checked_writer("many/proof-dense" if args.dense else "many/proof-many")
        with args.prompts.open("rb") as f:
            data = f.read(2**20+1)
        if len(data) > 2**20:
            raise ValueError("more than 1 MiB of prompt bytes")
        result = subprocess.run([writer], input=data, capture_output=True, timeout=10, env={})
        if result.returncode != 0 or result.stderr:
            raise ValueError("unsupported prompt or missing final LF, see README.md")
        count = output(data, result.stdout, args.directory, args.sources)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        cli.error(str(exc))
    print("Checked and wrote", count, "applications in", args.directory)


if __name__ == "__main__":
    main()
