# SPDX-License-Identifier: GPL-2.0-only
"""Check every packaged source body against upstream or a versioned lab edit."""

import argparse
import gzip
import hashlib
import json
import tarfile
from pathlib import Path
from fields import ROOT
from index import ARCHIVE_SHA256


def digest(v):
    return hashlib.sha256(v).hexdigest()


def verify(archive):
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise ValueError("archive mismatch")
    catalog = json.loads(gzip.decompress((ROOT / "catalog/index.json.gz").read_bytes()))
    local = set()
    for file in sorted((ROOT / "src").glob("*")):
        dest = {
            "sort_lab.c": "lib/sort_lab.c",
            "sort_lab_hint.c": "lib/sort_lab_hint.c",
            "targeted-sort.h": "include/linux/sort.h",
        }.get(file.name, "lib/sort.c")
        if file.name not in ("original.c", "original-sort.h"):
            local.add((dest, digest(file.read_bytes())))
    expected = set()
    for (name, sha), text in zip(catalog["files"], catalog["fullText"], strict=True):
        if digest(text.encode()) != sha:
            raise ValueError("bad catalog text " + name)
        expected.add((name, sha))
    left = expected - local
    names = {n for n, _ in left}
    with tarfile.open(archive, "r|xz") as tar:
        for member in tar:
            n = member.name.removeprefix("linux-6.12.123/")
            if n in names and member.isfile():
                left.discard((n, digest(tar.extractfile(member).read())))
    if left:
        raise ValueError("unmatched source bodies " + str(left))
    for name, b in catalog["builds"].items():
        file = ROOT / "src" / (b["variant"] + ".c")
        if catalog["files"][b["sortFile"]] != ["lib/sort.c", digest(file.read_bytes())]:
            raise ValueError("wrong variant " + name)
    print(
        f"Verified {len(expected)} source versions, {len(expected - local)} upstream and {len(expected & local)} local"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    verify(p.parse_args().archive)
