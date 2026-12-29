#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Copy scripts into a blank replay lab. Leave the published evidence intact."""
from pathlib import Path
import argparse
import shutil
import stat
import json
from library import accepted, NAME
from provenance import ROOT, ARCHIVE_SHA, digest

def init(work,archive):
    codec = accepted(archive)
    if work.exists():
        raise FileExistsError("choose a new directory")
    work.mkdir(parents=True)
    dest=work/"lab"
    for folder in ("tools","tests","guest","app","vendor","LICENSES"):
        shutil.copytree(ROOT/folder,dest/folder,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    for folder in ("devices","volumes","counter-samples"):
        if (ROOT/"notes"/folder).is_dir():
            shutil.copytree(ROOT/"notes"/folder,dest/"notes"/folder)
    for name in ("COPYING","GPL-2.0","ask.js","README.md","METHODS.md"):
        if (ROOT/name).is_file():
            shutil.copyfile(ROOT/name,dest/name)
    for folder in ("config","models","builds","results","logs","analysis","patches"):
        (dest/folder).mkdir()
    for path in (ROOT/"config").iterdir():
        if path.suffix==".config" or path.name.startswith(("debian-","exporter-packages","application-packages","device-packages")) or \
            path.name in ("protocol.json","release.json.gz","release-links.json","round2.json","library.json.gz","compiler-policy.json","entry-control.json","entry-apps.json","wide-apps.json","pairwrite.json","reportpair.json","armplus.json","location-policy.json","postgres-policy.json"):
            shutil.copyfile(path,dest/"config"/path.name)
    for name in ("tools/feedback-cc","tools/replay-cc","tools/locality-cc","tools/run-lab.sh","tools/configure.sh"):
        p=dest/name
        if p.exists(): p.chmod(p.stat().st_mode|stat.S_IXUSR)
    actions=json.loads((ROOT/"config/actions.json").read_text())
    fixed=("mib","digits","smaps","batch","filemap","guided","coverage","base")
    (dest/"config/actions.json").write_text(json.dumps({k:v for k,v in actions.items() if k in fixed},indent=2)+"\n")
    for name in (*fixed,"vmlookup","zpages","pairwrite","reportpair"):
        p=ROOT/"patches"/(name+".patch")
        if p.is_file():
            shutil.copyfile(p,dest/"patches"/p.name)
    for path in sorted((ROOT/"review").glob("linux-6.12.123-*.patch")):
        (dest/"review").mkdir(exist_ok=True)
        shutil.copyfile(path,dest/"review"/path.name)
    (work/("linux-6.12.123.tar."+codec)).symlink_to(archive.resolve())
    print("Fresh lab",dest.resolve())

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("--archive",type=Path,default=ROOT/NAME)
    args=p.parse_args()
    init(args.work.resolve(),args.archive)
