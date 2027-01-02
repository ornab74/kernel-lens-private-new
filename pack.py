"""Inventory the exact pinned downloads. Optionally populate an empty, dedicated Git LFS checkout."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
BLOCK = 64*1024*1024
BRANCH = "model-backup/2027-01-02"
REPO = "ornab74/kernel-lens-private-new"
SOURCES = {
    "q4.gguf": (
        "Qwen3-4B-Instruct-2507 · Unsloth Q4_K_M",
        "https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/"
        "a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
        "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597",
        "LICENSE-Qwen3-4B"),
    "q9.gguf": (
        "Qwen3.5-9B · Unsloth Q4_K_M",
        "https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/"
        "3885219b6810b007914f3a7950a8d1b469d598a5/Qwen3.5-9B-Q4_K_M.gguf",
        "03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8",
        "LICENSE-Qwen3.5-9B"),
    "llama.tar.gz": (
        "llama.cpp b13895 · Linux x86-64",
        "https://github.com/ggml-org/llama.cpp/releases/download/b13895/llama-b13895-bin-ubuntu-x64.tar.gz",
        "81ceae9d635a396eb11a4e4d57249a70f5a59861aa32b8f43ff191abae753ae3",
        "LICENSE-llama.cpp"),
}


def require(ok,message):
    if not ok:
        raise ValueError(message)


def inventory(source):
    files = {}
    for name,(title,url,digest,license_name) in SOURCES.items():
        chunks,h = [],sha256()
        with (source/name).open("rb") as f:
            while data := f.read(BLOCK):
                h.update(data)
                location = f"objects/{name}.{len(chunks):03}.part"
                chunks.append(dict(name=location,size=len(data),sha256=sha256(data).hexdigest()))
        require(h.hexdigest()==digest,"wrong source bytes for "+name)
        files[name] = dict(title=title,source=url,license=license_name,sha256=digest,
                           size=sum(q["size"] for q in chunks),chunks=chunks)
        print(name,len(chunks),"pieces",h.hexdigest(),flush=True)
    return dict(branch=BRANCH,repository=REPO,block=BLOCK,files=files)


def stage(source,repo,manifest):
    """Use only a temporary LFS store. Retain verified pointer files after each upload."""
    def git(*args,raw=None):
        return subprocess.check_output(["git",*args],cwd=repo,input=raw,timeout=360)
    require(git("branch","--show-current").decode().strip()==BRANCH,"use the dedicated model branch")
    require(git("remote","get-url","origin").decode().strip()=="https://github.com/"+REPO+".git","wrong remote")
    (repo/"objects").mkdir(exist_ok=True)
    for name,file in manifest["files"].items():
        with (source/name).open("rb") as f:
            for item in file["chunks"]:
                data = f.read(BLOCK)
                key = item["sha256"]
                require(sha256(data).hexdigest()==key,"input changed")
                path = repo/item["name"]
                expected = ("version https://git-lfs.github.com/spec/v1\noid sha256:"+key+
                            "\nsize "+str(item["size"])+"\n").encode()
                if path.exists():
                    require(path.read_bytes()==expected,"not a pointer staging directory")
                    continue
                cache = repo/".git/lfs/objects"/key[:2]/key[2:4]/key
                fresh = not cache.exists()
                require(git("lfs","clean","--",item["name"],raw=data)==expected,"LFS chunk mismatch")
                for retry in range(4):
                    try:
                        git("lfs","push","--object-id","origin",key)
                        break
                    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
                        if retry==3:
                            raise
                        time.sleep(2**retry)
                with path.open("xb") as out:
                    out.write(expected)
                # The local cache is temporary. The original download and all pinned URLs remain intact.
                if fresh and cache.is_file() and cache.stat().st_size==len(data):
                    cache.unlink()
                print(item["name"],"on Git LFS",flush=True)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path,help="private directory with the three original downloads")
    cli.add_argument("--lfs-staging",type=Path,help="new dedicated Git LFS staging clone")
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    info = inventory(args.source)
    path = HERE/"manifest.json"
    raw = (json.dumps(info,indent=2,ensure_ascii=False,sort_keys=True)+"\n").encode()
    if args.create and not path.exists():
        with path.open("xb") as out:
            out.write(raw)
    require(raw==path.read_bytes(),"different model archive")
    if args.lfs_staging:
        stage(args.source,args.lfs_staging,info)
