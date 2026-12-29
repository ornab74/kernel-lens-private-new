"""Offline reproduction with results withheld during learning and drafting."""

import shutil
import sys
from pathlib import Path

from drafts import prepare, verify
from experiment import run as grade
from explain import rebuild
from shared import DATA, ROOT
from update import run as update


def compare(a, b):
    def files(d):
        return sorted(p.relative_to(d) for p in d.rglob("*") if p.is_file())

    if files(a) != files(b):
        raise RuntimeError("Different output files")
    for f in files(a):
        if (a / f).read_bytes() != (b / f).read_bytes():
            raise RuntimeError("Files differ " + str(f))
    print("Matched", len(files(a)), "files in", a.name)


def run(dest):
    dest.mkdir(parents=True, exist_ok=False)
    training = dest / "available"
    training.mkdir()
    for path in DATA.iterdir():
        if path.name.startswith("later"):
            continue
        if path.is_file():
            shutil.copyfile(path, training / path.name)
    summary = prepare(dest / "frozen", data=training)
    verify(dest / "frozen")
    compare(dest / "frozen", ROOT / "frozen")
    print(
        "No later variants used to prepare the drafts.", summary["example"]["cases"], "cases."
    )
    rebuild(dest / "frozen", dest / "explanation", training)
    compare(dest / "explanation", ROOT / "explanation")
    update(dest / "frozen", dest / "revision", training)
    compare(dest / "revision", ROOT / "revision")
    for path in DATA.glob("later.*"):
        shutil.copyfile(path, training / path.name)
    grade(dest / "frozen", dest / "results", training)
    compare(dest / "results", ROOT / "results")
    verify(dest / "frozen")
    print("Replayed earlier decisions, queue preparation and separate later evaluation.")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
