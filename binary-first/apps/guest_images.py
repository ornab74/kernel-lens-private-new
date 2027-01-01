"""Read the stock reference images in this repository's pre-existing release."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys

from language import ROOT, require
from support import h

REPO = ROOT.parent.parent
REVISION = "bb8119c5c6c6ae8a9cc7a88e7822daee6174b2f4"
VERSIONS = ("6.12.100", "6.12.122", "6.12.123", "6.12.124", "6.13.12", "6.14.11")
BASE = REPO/"kernel-system/builds/base/bzImage"
BASE_HASH = "d62656d4d1f239dbbc4e482d531147e61f7025f80e0b881c83e735274ea243d6"


def reference(v):
    require(v in VERSIONS, "unknown release")
    path, = (REPO/"hyperscale").glob("*/evidence/deltas-"+v+".json")
    entry = json.loads(path.read_bytes())["reference"]
    require(entry.get("parent", BASE_HASH) == BASE_HASH, "wrong parent")
    return entry


def prepare(artifacts, folder):
    sys.path.insert(0, str(REPO))
    from restore import checked_path, unpack, verify_manifest
    from hyperscale.unseen.images import expanded_payload, restore_bytes

    def read(path):
        return subprocess.check_output(["git", "-C", artifacts, "cat-file", "blob", REVISION+":"+path])

    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    index = verify_manifest(read("manifest.json"), folder)
    base = BASE.read_bytes()
    require(h(base) == BASE_HASH, "base image differs")
    expanded = expanded_payload(base)[0]
    for v in VERSIONS:
        meta = reference(v)
        image = folder/v
        if not image.exists():
            key = "downloads/linux-field/"+v+"/reference.bsdiff"
            patch = checked_path(folder, key)
            unpack(index[key], patch, read)
            data = restore_bytes(expanded, patch.read_bytes(), meta)
            with image.open("xb") as f:
                f.write(data)
        require(image.is_file() and not image.is_symlink() and h(image.read_bytes()) == meta["image"],
                "wrong image "+v)
        print(v, meta["image"], flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--artifacts", type=Path, default=REPO, help="local checkout or bare Git database")
    prepare(**vars(cli.parse_args()))
