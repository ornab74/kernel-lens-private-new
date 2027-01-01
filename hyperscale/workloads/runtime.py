"""Build a reproducible, small initramfs overlay and run isolated jobs."""

import argparse
from hashlib import sha256
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from ..unseen.collect import preflight
from ..unseen.design import LAB, require
from ..unseen.records import digest, read, write_or_verify
from .design import HERE, JOBS


# Output-only rehearsal on the historical unmodified reference. The /proc
# schema can vary across Linux series and is separately bound to the new stock.
OUTPUT = {"bundle": "346-55fbecfc0dfab11b972dffd79450dd7e199a6edb", "snapshot": "51140",
          "ledger": "872+128", "stream": "2861214720"}


def answers(checks):
    expected = {"prepare": "5715811", "invariants": checks["invariants"],
                **{name: OUTPUT[name.removesuffix("stats")] for name in JOBS}}
    require(checks == expected, "application output changed")


def files():
    return {"bench/ids": ("\n".join(("noop", *JOBS))+"\n").encode(),
            "bench/job.sh": b'#!/bin/sh\nexec /usr/bin/python3.13 /bench/application.py "$1"\n',
            "bench/application.py": (HERE/"application.py").read_bytes()}


def overlay():
    """A second, deterministic uncompressed newc archive, aligned to 512 bytes."""
    data = BytesIO()
    additions = files()
    for ino, (name, payload) in enumerate([*sorted(additions.items()), ("TRAILER!!!", b"")], 1):
        mode = 0 if name == "TRAILER!!!" else 0o100755
        n = name.encode()+b"\0"
        fields = (ino, mode, 0, 0, 1, 1798070400, len(payload), 0, 0, 0, 0, len(n), 0)
        data.write(b"070701"+"".join("%08x" % v for v in fields).encode()+n)
        data.write(b"\0"*(-data.tell() % 4))
        data.write(payload)
        data.write(b"\0"*(-data.tell() % 4))
    data.write(b"\0"*(-data.tell() % 512))
    return data.getvalue()


def manifest():
    base = read(LAB/"config/manifest.json")
    base.update({k: ["0o100755", len(v), sha256(v).hexdigest()] for k, v in files().items()})
    return (json.dumps(base, indent=1, sort_keys=True)+"\n").encode()


def receipt(initrd):
    descriptor = read(LAB/"config/runtime.json")
    require(len(initrd) == 64 and bytes.fromhex(initrd).hex() == initrd, "wrong archive digest")
    return {"base": descriptor, "overlay_sha256": sha256(overlay()).hexdigest(),
            "runtime": {**descriptor, "manifest.json": sha256(manifest()).hexdigest(),
                        "guest.cpio": initrd}}


def load():
    expected = read(HERE/"runtime.json")
    require(expected == receipt(expected["runtime"]["guest.cpio"]), "runtime receipt mismatch")
    return expected["runtime"]


def prepare(base, out):
    preflight(base, "standard")
    out.mkdir(exist_ok=False)
    for name in ("run", "ext4.raw", "counter.so"):
        (out/name).symlink_to((base/name).resolve())
    with (out/"guest.cpio").open("xb") as dst, (base/"guest.cpio").open("rb") as src:
        shutil.copyfileobj(src, dst)
        dst.write(overlay())
    (out/"manifest.json").write_bytes(manifest())
    doc = receipt(digest(out/"guest.cpio"))
    write_or_verify(out/"runtime.json", doc["runtime"])
    return doc


def boot(image, runtime, folder, mode):
    require(mode in ("verify", "measure", "profile"), "incorrect workload mode")
    # Use a private instance of the pinned harness. Do not change its global
    # case list for the independent correctness runner or any other study.
    spec = importlib.util.spec_from_file_location("application_runner", LAB/"tools/run.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    runner.cases = lambda: [{"id": j} for j in ("noop", *JOBS)]
    return runner.boot(image, runtime, folder, mode, timeout=3600)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--rehearse", action="store_true",
                        help="check outputs on the historical reference without counters")
    opts = parser.parse_args()
    result = prepare(opts.base, opts.out)
    if opts.rehearse:
        image = LAB/"builds/base/bzImage"
        require(digest(image) == read(image.parent/"build.json")["image"], "wrong historical image")
        with TemporaryDirectory(dir=opts.out) as t:
            trial = boot(image, opts.out, Path(t), "verify")
            print(trial["checks"])
            answers(trial["checks"])
    write_or_verify(HERE/"runtime.json", result, not opts.rehearse)
    print("Verified application runtime", result["runtime"]["guest.cpio"])
