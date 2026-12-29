"""Compare a fresh, offline replay to each bundled output."""

from pathlib import Path
from sys import argv
from experiment import run
from ledger import ROOT


def reproduce(target):
    run(target)
    result = ROOT / "results"
    files = sorted(p.name for p in result.iterdir() if p.is_file())
    if files != sorted(p.name for p in target.iterdir() if p.is_file()):
        raise ValueError("Different output files")
    for name in files:
        if (target / name).read_bytes() != (result / name).read_bytes():
            raise ValueError("Different result in " + name)
    print("Matched", len(files), "files byte for byte")


if __name__ == "__main__":
    reproduce(Path(argv[1]))
