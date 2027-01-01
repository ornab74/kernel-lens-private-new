"""Lossless storage for this study's images relative to the checked-in base."""

import argparse
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
import zlib

from ..linux_field.extract import image_record
from .design import ALL, DATA, LAB, RELEASES, require
from .records import digest, put, read, write_or_verify


BASE = LAB / "builds/base/bzImage"
BASE_HASH = "d62656d4d1f239dbbc4e482d531147e61f7025f80e0b881c83e735274ea243d6"


def expand(image, meta):
    image_record(image, meta)
    raw = image.read_bytes()
    offset, n = struct.unpack_from("<II", raw, 0x248)
    begin = ((raw[0x1f1] or 4)+1) * 512 + offset
    elf = zlib.decompress(raw[begin:begin+n], 31)
    return raw[:begin] + elf + raw[begin+n:], begin, len(elf)


def restore_bytes(base, delta, entry):
    require(len(delta) == entry["bytes"] and sha256(delta).hexdigest() == entry["delta"],
            "image delta mismatch")
    require(delta[:8] == b"BSDIFF40" and int.from_bytes(delta[24:32], "little")
            == entry["expanded_bytes"] <= 128*1024**2, "unrecognized image delta")
    import bsdiff4
    decoded = bsdiff4.patch(base, delta)
    start = entry["prefix"]
    end = start + entry["payload"]
    require(0 < start < end <= len(decoded), "bad payload range")
    gz = subprocess.check_output(["gzip", "-n", "-9", "-c"], input=decoded[start:end])
    raw = decoded[:start] + gz + decoded[end:]
    require(sha256(raw).hexdigest() == entry["image"], "image reconstruction failed")
    return raw


def process(stage, folder, images, release, name=None, dest=DATA, *, recipes=ALL):
    require(digest(BASE) == BASE_HASH, "wrong historical image")
    base, _, _ = expand(BASE, read(BASE.parent / "build.json"))
    manifest = dest / f"deltas-{release}.json"
    index = {} if stage == "export" and not manifest.exists() else read(manifest)
    for key in ((name,) if name else recipes):
        meta = read(dest / "builds" / release / (key + ".json"))["binary"]
        path = folder / (key + ".bsdiff")
        if stage == "export":
            import bsdiff4
            image = images / key
            if not path.exists():
                expanded, prefix, n = expand(image, meta)
                data = bsdiff4.diff(base, expanded)
                put(path, data)
            else:
                _, prefix, n = expand(image, meta)
            entry = {"bytes": path.stat().st_size, "delta": digest(path),
                     "prefix": prefix, "payload": n, "image": meta["image"],
                     "expanded_bytes": int.from_bytes(path.read_bytes()[24:32], "little")}
            require(index.setdefault(key, entry) == entry, "different packed image")
        entry = index[key]
        require(entry["image"] == meta["image"] and path.stat().st_size == entry["bytes"],
                "image identity mismatch")
        raw = restore_bytes(base, path.read_bytes(), entry)
        if stage == "restore":
            out = images / key
            if not out.exists():
                put(out, raw)
            image_record(out, meta)
        print(key, entry["image"][:12], f'{entry["bytes"]:,} bytes', flush=True)
    if stage == "export":
        require(index.keys() == recipes.keys(), "incomplete artifact collection")
        write_or_verify(manifest, index)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("export", "restore", "verify"))
    cli.add_argument("folder", type=Path, help="directory of verified .bsdiff files")
    cli.add_argument("--release", choices=RELEASES, required=True)
    cli.add_argument("--name", choices=ALL)
    cli.add_argument("--images", type=Path, help="image directory for export or restore")
    args = cli.parse_args()
    if args.stage != "verify" and not args.images:
        cli.error("expected --images")
    if args.name and args.stage == "export":
        cli.error("export requires a full set")
    process(**vars(args))
