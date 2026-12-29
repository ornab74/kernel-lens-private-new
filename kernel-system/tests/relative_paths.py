#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare the wide build objects with parent directory references in Kbuild."""
import argparse
import hashlib
import json
from pathlib import Path
import posixpath

ROOT=Path(__file__).resolve().parents[1]
OBS=ROOT/"analysis/relocation/kbuild-paths"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def records():
    wanted=json.loads((OBS/"relative-expect.json").read_text())
    sample=json.loads((OBS/"first-relative.json").read_text())
    if not wanted or any(values!=[wanted[name]]*2 for name,values in sample.items()):
        raise ValueError("incorrect sample")
    for path in wanted:
        if ("/../" not in path or not path.endswith(".o") or
                not posixpath.normpath(path).startswith("drivers/")):
            raise ValueError("not a driver object")
    if len(set(map(posixpath.normpath,wanted)))!=len(wanted):
        raise ValueError("duplicated driver")
    return wanted


def check(objects,save=None):
    expected=records()
    observed={}
    for name in expected:
        path=(objects/posixpath.normpath(name)).resolve(strict=True)
        if not path.is_relative_to(objects):
            raise ValueError("unexpected driver directory")
        observed[name]=digest(path)
    different=[name for name in expected if expected[name]!=observed[name]]
    print(len(observed),"Kbuild driver objects checked,",len(different),"differences")
    if different:
        raise ValueError("different driver objects "+str(different[:8]))
    if save:
        with save.open("x") as f:
            json.dump(observed,f,sort_keys=True,indent=1)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("objects",type=Path,help="the rebuilt broadbase Kbuild output")
    p.add_argument("--output",type=Path,help="write a fresh table, refusing replacement")
    a=p.parse_args()
    check(a.objects.resolve(),a.output)
