"""Recreate ordinary invoice observations. Optional Linux/Cairo fixture only."""

import argparse
import ctypes
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def load(p):
    return json.loads(p.read_text())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def call(*args, stdin=None):
    return subprocess.run(
        args, input=stdin, stdout=subprocess.PIPE, check=True, timeout=45
    ).stdout


def collect(dest, audit=False):
    dest.mkdir(parents=True, exist_ok=False)
    meta = load(HERE / "archive.json")
    totals = meta["previous_exact_checks"]
    assert totals == ["$1,024.87", "$17.99", "$313.59", "$8,888.88"]
    changed = ["$1,204.87", "$71.99", "$331.59", "$8,888.89"]
    raw = (HERE / "invoice.c").read_bytes()
    assert digest(raw) == meta["source_sha256"]
    lib = ctypes.CDLL("libcairo.so.2")
    lib.cairo_version_string.restype = ctypes.c_char_p
    assert lib.cairo_version_string().decode() == meta["cairo"]
    for key, item in meta["fonts"].items():
        family, path = call("fc-match", "-f", "%{family}\\n%{file}", key).decode().splitlines()
        if key not in family.split(",") or digest(Path(path).read_bytes()) != item["sha256"]:
            raise ValueError("Environment differs from recorded renderer")
    if not audit:
        plan = [("anchor", 144, 0, totals)]
    else:
        plan = [("narrow", 112, 0, totals), ("restored", 128, 0, totals)]
        plan.extend(("right_" + str(d), 144, d, totals) for d in range(1, 5))
        plan.append(("wrong_digits", 144, 0, changed))
    log = []
    captured = {}
    with tempfile.TemporaryDirectory() as tmp:
        for kind, width, offset, items in plan:
            source = raw.replace(
                b"cairo_move_to(cr, 0, 29);", f"cairo_move_to(cr, {offset}, 29);".encode()
            )
            src = Path(tmp) / "invoice.c"
            program = Path(tmp) / "fixture"
            src.write_bytes(source)
            call(
                "cc",
                "-std=c11",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-DBOX=" + str(width),
                str(src),
                "-o",
                str(program),
                "-l:libcairo.so.2",
            )
            fields = []
            for p in meta["profiles"]:
                b = call(
                    str(program),
                    p["family"],
                    str(p["px"]),
                    stdin=("\n".join(items) + "\n").encode("ascii"),
                )
                a = np.frombuffer(b, np.uint8).reshape(4, 40, 200)
                assert np.all(a.any(axis=(1, 2)))
                fields.append(a)
            captured[kind] = np.stack(fields)
            log.append(
                dict(
                    variant=kind,
                    inputs=items,
                    width=width,
                    offset=offset,
                    program=digest(program.read_bytes()),
                    invocations=len(fields),
                    renders=4 * len(fields),
                    digest=digest(captured[kind].tobytes()),
                )
            )
    name = "later" if audit else "anchors"
    np.savez_compressed(dest / (name + ".npz"), **captured)
    (dest / (name + ".json")).write_text(json.dumps(log, indent=2) + "\n")
    print(name, len(log) * 24, "invocations", len(log) * 96, "invoice outputs")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("destination", type=Path)
    p.add_argument("--evaluation", action="store_true")
    a = p.parse_args()
    collect(a.destination, a.evaluation)
