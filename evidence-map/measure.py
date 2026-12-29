"""Generate the fixed invoice observations used in this experiment.

The program executes the bundled layout fixture only. No external programs
under test or instrumented binaries are accepted. Linux with Fontconfig and
Cairo. All inputs are fictitious monetary amounts.
"""
from pathlib import Path
import argparse
import ctypes
import hashlib
import json
import os
import random
import subprocess
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
SPLIT = {
    "fit": ["Liberation Serif", "Noto Mono", "Liberation Mono", "Nimbus Sans",
            "Noto Serif Display", "Latin Modern Sans", "C059", "P052",
            "URW Gothic", "Noto Sans Display", "Nimbus Mono PS", "Latin Modern Mono"],
    "cal": ["DejaVu Sans", "Noto Serif", "Noto Sans Mono", "URW Bookman",
            "Latin Modern Roman", "Nimbus Sans Narrow"],
    "test": ["Open Sans", "DejaVu Sans Mono", "Liberation Sans", "Noto Sans",
             "Nimbus Roman", "DejaVu Serif"],
}
SIZES = [18, 20, 22, 24]
CLAIMS = ["$1,024.87", "$17.99", "$313.59", "$8,888.88"]
REFERENCE = 12
ARCHIVE = 36
NAMES = ["rightmost_ink_plus_one", "ink_height", "occupied_columns",
         "equivalent_opaque_pixels", "occupied_pixels", "vertical_centroid",
         "row_spread"] + [f"fraction_rows_{i:02}_{i+3:02}" for i in range(0, 40, 4)]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked(*args, payload=None):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, input=payload).stdout


def fontinfo(family):
    names, fname = checked("fc-match", "-f", "%{family}\n%{file}", family).decode().splitlines()
    if family not in names.split(","):
        raise RuntimeError(f"Substitute font for {family}: {names}")
    return {"family": family, "file": Path(fname).name, "sha256": sha(Path(fname))}


def amounts():
    rng = random.Random(321)
    out = []
    while len(out) < REFERENCE+ARCHIVE:
        value = f"${rng.randrange(1000,10000):,}.{rng.randrange(100):02d}"
        if value not in out and value not in CLAIMS:
            out.append(value)
    return out


def render(exe, family, px, amounts_):
    raw = checked(str(exe), family, str(px), payload=('\n'.join(amounts_)+'\n').encode())
    planes = np.frombuffer(raw, np.uint8).reshape(len(amounts_), 40, 200)
    if not np.all(planes.any(axis=(1, 2))):
        raise ValueError("Unexpected empty image")
    return planes


def summarize(images):
    """One aggregate observation per original, archived invoice."""
    ink = images != 0
    rows = images.sum(axis=2, dtype=float)
    weight = rows.sum(axis=1)
    fraction = rows / weight[:, None]
    y = np.arange(40)
    center = fraction @ y
    spread = np.sqrt((fraction*(y-center[:, None])**2).sum(axis=1))
    xmask = ink.any(axis=1)
    right = 200 - np.argmax(xmask[:, ::-1], axis=1)
    hist = fraction.reshape(-1, 10, 4).sum(axis=2)
    data = np.column_stack([right, ink.any(axis=2).sum(axis=1), xmask.sum(axis=1),
                            weight/255., ink.sum(axis=(1, 2)), center, spread, hist])
    assert np.isfinite(data).all() and data.shape[1] == len(NAMES)
    return data


def main(dest):
    dest.mkdir(parents=True, exist_ok=False)
    os.environ.setdefault("XDG_CACHE_HOME", str(dest.resolve()/".cache"))
    font = {f:fontinfo(f) for fs in SPLIT.values() for f in fs}
    assert len(set(f["sha256"] for f in font.values())) == 24
    cairo = ctypes.CDLL("libcairo.so.2")
    cairo.cairo_version_string.restype = ctypes.c_char_p
    money = amounts()
    compiler = os.environ.get("CC", "cc")
    meta = {"compiler": checked(compiler,"--version").decode().splitlines()[0],
            "cairo": cairo.cairo_version_string().decode(),
            "source_sha256": sha(HERE/"invoice.c"), "fonts": font, "sizes": SIZES,
            "split": SPLIT, "measurement_names": NAMES,
            "catalogue_amounts": money[:REFERENCE], "archive_amounts": money[REFERENCE:],
            "held_out_amounts": CLAIMS, "profiles": [], "binaries": {}}
    data, differences = [], []
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        builds = {}
        for role,width in (("old",144),("new",112)):
            exe = Path(temp)/role
            checked(compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    f"-DBOX={width}", str(HERE/"invoice.c"), "-o", str(exe), "-l:libcairo.so.2")
            meta["binaries"][role] = {"width": width, "sha256": sha(exe)}
            builds[role] = exe
        for split,families in SPLIT.items():
            for family in families:
                for px in SIZES:
                    old = render(builds["old"], family, px, money+CLAIMS)
                    new = render(builds["new"], family, px, CLAIMS)
                    # Record the complete alpha-plane comparison, withheld from training.
                    changed = (old[len(money):] != new).sum(axis=(1,2))
                    meta["profiles"].append({"family":family,"px":px,"split":split})
                    data.append(summarize(old[:len(money)]))
                    differences.append(changed)
    d = np.array(differences)
    np.save(dest/"original.npy", np.array(data), allow_pickle=False)
    np.save(dest/"compared.npy", d, allow_pickle=False)
    (dest/"meta.json").write_text(json.dumps(meta,indent=2)+'\n')
    print("Profiles, original observations, measurements:",np.shape(data))
    print("Paired comparisons, with changed output:",d.size,np.count_nonzero(d))
    for p, row in zip(meta['profiles'],d):
        if p["split"] == "test":
            print(p["family"],p["px"],row.tolist())


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("destination", type=Path)
    main(a.parse_args().destination)
