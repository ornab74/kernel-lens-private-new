#!/usr/bin/env python3
"""Restore the large Kernel Lens files from a local Git reference, offline.

Run git fetch origin artifacts:refs/remotes/origin/artifacts first if your
clone was limited to main. Existing files must match. No overwrite mode.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
DEFAULT="refs/remotes/origin/artifacts"
MAX=32*1024*1024
HASH=re.compile("[a-f0-9]{64}")


def git(*args):
    return subprocess.check_output(["git","-C",str(HERE),*args])


def checked_path(root,name):
    if (not re.fullmatch("[a-zA-Z0-9_./-]+",name)
        or any(part in ("",".","..",".git") for part in name.split("/"))
        or name.split("/")[0] not in {"kernel-lab","kernel-system","downloads","debug"}):
        raise ValueError("unexpected output path")
    out=root/name
    if not out.resolve().is_relative_to(root) or out.resolve()!=out or out.is_symlink():
        raise ValueError("refusing an indirect output path")
    return out


def verify_manifest(raw,root):
    doc=json.loads(raw)
    if doc["schema"]!=1 or not isinstance(doc["files"],dict):
        raise ValueError("unsupported artifact manifest")
    for name,item in doc["files"].items():
        checked_path(root,name)
        if (not HASH.fullmatch(item["sha256"]) or not item["parts"]
            or type(item["size"])!=int or not isinstance(item["group"],str)):
            raise ValueError("incomplete manifest for "+name)
        total=0
        for i,part in enumerate(item["parts"]):
            if (part["path"]!=f'parts/{item["sha256"]}/{i:04d}' or not HASH.fullmatch(part["sha256"])
                or type(part["size"])!=int or not 0<part["size"]<=MAX):
                raise ValueError("invalid part for "+name)
            total+=part["size"]
        if total!=item["size"]:
            raise ValueError("incorrect total for "+name)
    return doc["files"]


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda:stream.read(2**20),b""):
            h.update(data)
    return h.hexdigest()


def unpack(item,path,read,verify_only=False):
    if not verify_only:
        if path.exists():
            if (not path.is_file() or path.is_symlink() or path.stat().st_size!=item["size"]
                    or digest(path)!=item["sha256"]):
                raise ValueError("different file already exists at "+str(path))
            return "Already verified"
        path.parent.mkdir(parents=True,exist_ok=True)
    h=hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=None if verify_only else path.parent) as folder:
        staged=Path(folder)/"download"
        with staged.open("xb") as output:
            for part in item["parts"]:
                data=read(part["path"])
                if len(data)!=part["size"] or hashlib.sha256(data).hexdigest()!=part["sha256"]:
                    raise ValueError("damaged part "+part["path"])
                h.update(data)
                if not verify_only:
                    output.write(data)
        if h.hexdigest()!=item["sha256"]:
            raise ValueError("assembled file differs for "+str(path))
        if verify_only:
            return "Verified stored bytes"
        if digest(staged)!=item["sha256"]:
            raise ValueError("readback failed for "+str(path))
        os.link(staged,path)
        return "Restored"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ref",default=DEFAULT,help="local artifacts ref or commit")
    p.add_argument("--output",type=Path,default=HERE)
    p.add_argument("--list",action="store_true")
    p.add_argument("--verify-only",action="store_true",help="hash the branch data without writing files")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--group",help="restore a group, such as source")
    mode.add_argument("--file",help="restore one named output")
    mode.add_argument("--all",action="store_true")
    args=p.parse_args()
    if not (args.list or args.all or args.group or args.file):
        p.error("select --list, --group, --file or --all")
    try:
        ref=git("rev-parse","--verify","--end-of-options",args.ref+"^{commit}").decode("ascii").strip()
    except subprocess.CalledProcessError:
        p.error("missing artifacts ref. Run git fetch origin artifacts:refs/remotes/origin/artifacts")
    root=args.output.resolve()
    def read(name):
        return git("cat-file","blob",ref+":"+name)
    files=verify_manifest(read("manifest.json"),root)
    matches=0
    for name,x in sorted(files.items()):
        if args.group and x["group"]!=args.group or args.file and name!=args.file:
            continue
        if args.list:
            print(x["group"],name,x["size"],x["sha256"])
        else:
            action=unpack(x,checked_path(root,name),read,args.verify_only)
            print(action,name,x["sha256"],flush=True)
        matches+=1
    if not matches:
        p.error("no matching files. Run python3 restore.py --list")


if __name__=="__main__":
    main()
