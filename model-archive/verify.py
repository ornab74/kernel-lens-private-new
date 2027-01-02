#!/usr/bin/env python3
"""Audit fitted parameters, saved data and inference dependencies against a concrete commit or checkout."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
INDEX = HERE/"index.json"
SOURCES = (
    "model-archive/snapshots/**/*", "kernel-lab/models/**/*", "kernel-system/models/**/*",
    "binary-first/**/*.f32", "binary-first/**/model.json", "binary-first/**/models.json",
    "binary-first/**/*training.json", "binary-first/natural/weights.json", "binary-first/natural/intervals.json",
    "binary-first/natural/live/intervals.json", "binary-first/natural/fit.json",
    "binary-first/natural/interval-fit.json", "binary-first/natural/backup/manifest.json",
    "hyperscale/**/learner.json", "hyperscale/**/model.json", "invoice-*/**/model.json",
    "invoice-*/**/learned.npz", "invoice-answer-lab/results/model_audit.json",
)


def inventory():
    return sorted(p for p in {f for pattern in SOURCES for f in PROJECT.glob(pattern)}
                  if p.is_file() and "__pycache__" not in p.parts)


def checksum(p):
    import hashlib
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def create():
    files = {f.relative_to(PROJECT).as_posix():dict(size=f.stat().st_size,sha256=checksum(f)) for f in inventory()}
    with INDEX.open("x") as f:
        json.dump(files,f,indent=2,sort_keys=True)
        f.write("\n")


def check(commit=None):
    files = json.loads(INDEX.read_bytes())
    if commit:
        ident = subprocess.check_output(["git","rev-parse","--verify","--end-of-options",commit+"^{commit}"],
                                        cwd=PROJECT,text=True).strip()
        proc = subprocess.Popen(["git","cat-file","--batch"],cwd=PROJECT,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    else:
        ident = "working tree"
    errors = []
    try:
        for path,record in files.items():
            if commit:
                proc.stdin.write(f"{ident}:{path}\n".encode())
                proc.stdin.flush()
                parts = proc.stdout.readline().split()
                if len(parts)!=3 or parts[1]!=b"blob":
                    errors.append(path)
                    continue
                b = proc.stdout.read(int(parts[2]))
                if proc.stdout.read(1)!=b"\n":
                    raise ValueError("broken Git response")
                seen = dict(size=len(b),sha256=sha256(b).hexdigest())
            else:
                p = PROJECT/path
                seen = dict(size=p.stat().st_size,sha256=checksum(p)) if p.is_file() else None
            if seen!=record:
                errors.append(path)
    finally:
        if commit:
            proc.stdin.close()
            if proc.wait():
                raise ValueError("Git blob retrieval failed")
    if errors:
        raise ValueError("wrong or missing files: "+", ".join(errors))
    print(ident,len(files),"records,",sum(v["size"] for v in files.values()),"bytes verified")
    return files


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--create",action="store_true",help="write a new index only if absent")
    parser.add_argument("--git",help="also verify blobs directly in this Git ref or commit")
    args = parser.parse_args()
    if args.create:
        create()
    check()
    if args.git:
        check(args.git)
