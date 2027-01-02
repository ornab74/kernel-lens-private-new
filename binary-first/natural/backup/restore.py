#!/usr/bin/env python3
"""Restore the model downloads from verified Git LFS pieces or the pinned upstream releases."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent
NAMES = ("q4.gguf","q9.gguf","llama.tar.gz")


def check(ok,why):
    if not ok:
        raise ValueError(why)


def verify(stream,info,dest=None):
    digest = sha256()
    for chunk in info["chunks"]:
        data = stream.read(chunk["size"])
        check(len(data)==chunk["size"] and sha256(data).hexdigest()==chunk["sha256"],
              "wrong data for "+chunk["name"])
        digest.update(data)
        if dest is not None:
            dest.write(data)
    check(not stream.read(1) and digest.hexdigest()==info["sha256"],"incorrect overall digest")


def pointer(item):
    return ("version https://git-lfs.github.com/spec/v1\noid sha256:"+item["sha256"]+
            "\nsize "+str(item["size"])+"\n").encode()


def fetch_piece(archive,item,headers_only):
    path = archive/item["name"]
    size = path.stat().st_size
    if size==item["size"]:
        raw = path.read_bytes()
    else:
        check(size<256 and path.read_bytes()==pointer(item),"wrong or missing LFS pointer "+item["name"])
        if headers_only:
            return None
        env = os.environ.copy()
        env.pop("GIT_LFS_SKIP_SMUDGE",None)
        raw = subprocess.check_output(["git","lfs","smudge","--",item["name"]],input=pointer(item),
                                      env=env,cwd=archive,timeout=600)
    check(len(raw)==item["size"] and sha256(raw).hexdigest()==item["sha256"],"bad piece "+item["name"])
    return raw


def restore(archive,name,info,target,upstream=False):
    target.mkdir(mode=0o700,parents=True,exist_ok=True)
    dest = target/name
    if dest.exists():
        with dest.open("rb") as f:
            verify(f,info)
        print("Already verified",dest)
        return
    with NamedTemporaryFile(dir=target) as temp:
        if upstream:
            subprocess.run(["curl","--fail","--location","--proto","=https","--retry","2",
                            "--max-time","3600","-o",temp.name,info["source"]],check=True)
        else:
            for i,chunk in enumerate(info["chunks"],1):
                temp.write(fetch_piece(archive,chunk,False))
                print(name,i,"/",len(info["chunks"]),flush=True)
        temp.flush()
        temp.seek(0)
        verify(temp,info)
        os.fsync(temp.fileno())
        os.link(temp.name,dest)
    print(info["sha256"],dest,flush=True)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("target",type=Path,nargs="?",help="private destination folder")
    cli.add_argument("--archive",type=Path,default=ROOT,help="checkout of the independent backup branch")
    cli.add_argument("--only",choices=NAMES,nargs="+",default=NAMES,help="restore a subset of the files")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--upstream",action="store_true",help="download the identical original releases with curl")
    group.add_argument("--verify",action="store_true",help="only verify the reconstructed files in TARGET")
    group.add_argument("--pointers",action="store_true",help="check the archive index without fetching weights")
    args = cli.parse_args()
    data = json.loads((ROOT/"manifest.json").read_bytes())
    check(set(data["files"])==set(NAMES),"unexpected inventory")
    if not args.pointers and args.target is None:
        cli.error("supply TARGET")
    for name in args.only:
        info = data["files"][name]
        check(sum(row["size"] for row in info["chunks"])==info["size"],"incomplete manifest")
        for i,chunk in enumerate(info["chunks"]):
            check(chunk["name"]==f"objects/{name}.{i:03}.part" and 0<chunk["size"]<=64*1024*1024,
                  "invalid manifest entry")
        if args.pointers:
            for chunk in info["chunks"]:
                fetch_piece(args.archive,chunk,True)
            print(name,len(info["chunks"]),"LFS entries match the index")
        elif args.verify:
            with (args.target/name).open("rb") as f:
                verify(f,info)
            print(info["sha256"],name)
        else:
            restore(args.archive,name,info,args.target,args.upstream)


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        print("Restore stopped.",exc,file=sys.stderr)
        sys.exit(1)
