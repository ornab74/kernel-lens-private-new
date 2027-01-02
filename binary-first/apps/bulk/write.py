"""Write a checked directory of up to 256 six-mode TSV programs with one Linux process."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess

from language import FILE, ROOT, require
from proof import save
from table.reader import request, source

HOME = ROOT/"bulk"
WRITER = HOME/"proof-batch"
LIMIT = 2**20


def infer(data):
    require(platform.system() == "Linux" and platform.machine() == "x86_64", "requires x86-64 Linux")
    require(len(data) <= LIMIT, "batch exceeds 1 MiB")
    require(sha256(WRITER.read_bytes()).hexdigest() == json.loads((HOME/"model.json").read_bytes())["file"],
            "writer checksum differs")
    p = subprocess.run([WRITER], input=data, capture_output=True, env={}, timeout=10)
    if p.returncode == 2 and not p.stdout:
        raise ValueError("unsupported TSV batch, supply 1 to 256 prompts each terminated by LF")
    require(p.returncode == 0 and not p.stderr, "writer or Linux policy setup failed")
    return p.stdout


def readback(data, raw):
    lines = data.split(b"\n")
    require(len(data) <= LIMIT and 2 <= len(lines) <= 257 and lines.pop() == b"" and all(lines),
            "invalid batch framing")
    require(len(raw) == len(lines)*FILE, "wrong total file length")
    items = []
    for i, line in enumerate(lines):
        blob = raw[i*FILE:(i+1)*FILE]
        require(request(blob) == line, f"unexpected program on line {i+1}")
        items.append((line.decode("ascii"), blob))
    return items


def output(data, raw, directory, sources=False):
    # Check the whole stream before creating even the first output.
    items = readback(data, raw)
    manifest = []
    directory.mkdir(mode=0o700)
    for i, (text, blob) in enumerate(items, 1):
        name = f"app-{i:03d}"
        row = dict(file=name, prompt=text, sha256=sha256(blob).hexdigest(), bytes=len(blob))
        save(directory/name, blob, True)
        if sources:
            code = source(blob)
            save(directory/(name+".c"), code)
            row["source_sha256"] = sha256(code).hexdigest()
        manifest.append(row)
    # If storage fails partway, no complete manifest is present.
    save(directory/"manifest.json", (json.dumps(manifest, indent=2)+"\n").encode())
    return len(items)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("prompts", type=Path)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--sources", action="store_true", help="recover a C file for every program")
    args = cli.parse_args()
    try:
        with args.prompts.open("rb") as f:
            data = f.read(LIMIT+1)
        count = output(data, infer(data), args.directory, args.sources)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        cli.error(str(error))
    print("Wrote", count, "checked programs to", args.directory)


if __name__ == "__main__":
    main()
