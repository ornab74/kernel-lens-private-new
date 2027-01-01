"""Build an initial window without invoking a compiler, assembler or linker."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
import json

from engine import interpret
from native import Window, decode, elf, save
from proof_runtime import HOME, WHEELS, checked_wheel, payload, report


def fetch(wheels):
    for name, token in WHEELS.items():
        pkg, version, *_ = name.split("-")
        with urlopen(f"https://pypi.org/pypi/{pkg}/{version}/json", timeout=30) as response:
            index = json.load(response)
        location, = [x["url"] for x in index["urls"] if x["filename"] == name
                     and x["digests"]["sha256"] == token and
                     x["url"].startswith("https://files.pythonhosted.org/")]
        with urlopen(location, timeout=30) as response:
            (wheels/name).write_bytes(checked_wheel(name, response.read(1_000_000)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--prompt")
    cli.add_argument("--wheels", type=Path)
    cli.add_argument("--python", type=int, default=13, choices=range(10, 14))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    spec = interpret(args.prompt) if args.prompt is not None else Window()
    with TemporaryDirectory() as temp:
        wheels = args.wheels or Path(temp)
        if args.wheels is None:
            fetch(wheels)
        raw = elf(spec, args.python)+payload(HOME, wheels)
    if decode(raw) != (spec, args.python):
        raise ValueError("Different decoded window")
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Different executable")
    else:
        save(args.output, raw)
    print(json.dumps(report(raw), indent=2))
