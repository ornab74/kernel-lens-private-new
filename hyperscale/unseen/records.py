"""Lossless guest evidence and checks shared by the runner and offline replay."""

from base64 import b64decode, b64encode
from functools import lru_cache
import gzip
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
import os
from pathlib import Path
import tempfile

from ..linux_field.extract import JOBS, digest, validate
from .design import EXTRA_JOBS, LAB, canonical, require


PANELS = {"standard": JOBS, **EXTRA_JOBS}
RAW = ("counters.csv", "serial.txt", "trial.json")
LIMIT = 512 * 1024


def reject(value):
    raise ValueError(f"unsupported JSON number {value}")


def unique(pairs):
    out = dict(pairs)
    require(len(out) == len(pairs), "duplicate JSON keys")
    return out


def finite(token):
    value = float(token)
    require(isfinite(value), "nonfinite JSON value")
    return value


def parse(data):
    return json.loads(data, object_pairs_hook=unique, parse_constant=reject, parse_float=finite)


def read(path):
    return parse(path.read_bytes())


def put(path, data):
    """Atomic publication. No replacement, including when two jobs race."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, path)


def write_or_verify(path, value, verify=False):
    raw = (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    if verify or path.exists():
        require(path.read_bytes() == raw, f"record mismatch in {path.name}")
    else:
        put(path, raw)


def pack(row, path, files=RAW):
    values = {k: b64encode((path / k).read_bytes()).decode() for k in files}
    data = canonical({"schema": 1, "assignment": row, "files": values})
    require(len(data) < LIMIT, "unexpectedly large guest log")
    return gzip.compress(data, mtime=0)


def unpack(raw, row, files=RAW):
    require(len(raw) < LIMIT, "oversize record")
    with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
        data = stream.read(LIMIT)
    require(len(data) < LIMIT, "oversize unpacked record")
    value = parse(data)
    require(set(value) == {"schema", "assignment", "files"} and value["schema"] == 1
            and canonical(value["assignment"]) == canonical(row)
            and set(value["files"]) == set(files), "record assignment or file set changed")
    return {name: b64decode(value["files"][name], validate=True) for name in files}


def path_for(dest, row, train=False):
    folder = dest / "calibration" if train else dest / "trials" / row["release"] / row["panel"]
    return folder / f'{row["block"]:02d}-{row["slot"]}-{row["build"]}.json.gz'


@lru_cache(maxsize=None)
def reference(panel):
    name = "base" if panel == "standard" else panel
    runtime = "runtime.json" if panel == "standard" else panel+"-runtime.json"
    ref = read(LAB / "logs" / name / "profile/trial.json")
    require(ref["image"] == read(LAB / "builds/base/build.json")["image"]
            and ref["runtime"] == read(LAB / "config" / runtime), "bad panel reference")
    return ref


def check(directory, panel, release, image, mode="measure"):
    trial = read(directory / "trial.json")
    ref = reference(panel)
    require(trial["schema"] == 1 and trial["image"] == image
            and trial["mode"] == mode and trial["cpus"] == 1
            and trial.get("suite", "standard") == panel
            and trial.get("arch", "x86_64") == "x86_64"
            and type(trial["host_elapsed_s"]) in (int, float) and trial["host_elapsed_s"] > 0,
            "wrong image or execution mode")
    require(all(trial[k] == ref[k] for k in ("qemu_sha256", "qemu", "runtime", "firmware",
                                               "checks")), "runtime or output drift")
    expected = {"serial.txt", "counters.csv" if mode == "measure" else "profiles.tar.gz"}
    require(set(trial["artifacts"]) == expected and all(digest(directory / f) ==
            trial["artifacts"][f] for f in expected), "raw evidence digest mismatch")
    log = (directory / "serial.txt").read_text()
    require([s for s in log.splitlines() if s.startswith("LENS BOOT ")] ==
            [f"LENS BOOT {release} 0"], "unexpected boot release")
    actual = validate(log, ["noop", *PANELS[panel]], mode, directory)
    require(all(trial[k] == v for k, v in actual.items()), "raw counters disagree with trial")
    return trial


def inspect_pack(raw, row, image):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        for name, data in unpack(raw, row).items():
            (path / name).write_bytes(data)
        return check(path, row["panel"], row["release"], image)


def counts(trial, panel):
    return {key: trial["cases"][key]["kernel"] for key in PANELS[panel]}


def tag(trial):
    """Ignore timing metadata when detecting an exact reuse of both raw files."""
    return sha256(canonical([trial["image"], trial["artifacts"]])).hexdigest()
