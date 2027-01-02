#!/usr/bin/env python3
"""Fetch pinned third-party artifacts or run the checked local inference backend."""
from argparse import ArgumentParser
import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from shared import check

FINGERPRINT = "b13895-af9545a50"
FILES = {
    "q9.gguf": (
        "https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/"
        "3885219b6810b007914f3a7950a8d1b469d598a5/Qwen3.5-9B-Q4_K_M.gguf",
        "03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8"),
    "llama.tar.gz": (
        "https://github.com/ggml-org/llama.cpp/releases/download/b13895/llama-b13895-bin-ubuntu-x64.tar.gz",
        "81ceae9d635a396eb11a4e4d57249a70f5a59861aa32b8f43ff191abae753ae3"),
}
PROGRAM = "c4e8ceeca6218d9c0fe1d5e988b948b91c153049abb71882e9f1b42556da4488"
SERVER = ("--alias local --offline --no-ui --no-slots --reasoning on --reasoning-format deepseek "
          "--reasoning-budget 2048 --ctx-size 32768 --parallel 4 -t 4 -tb 4 -fa on --cache-ram 0").split()


def verify(path, expected):
    with path.open("rb") as file:
        check(hashlib.file_digest(file, "sha256").hexdigest() == expected, "unexpected digest for "+str(path))


def fetch(directory):
    for name, (url, digest) in FILES.items():
        dest = directory/name
        if not dest.exists():
            print("Downloading", name, flush=True)
            with TemporaryDirectory(dir=directory) as temp:
                artifact = Path(temp)/"archive"
                subprocess.run(["curl", "--disable", "--fail", "--location", "--proto", "=https",
                                "--proto-redir", "=https", "--retry", "2", "--output", artifact, url], check=True)
                verify(artifact, digest)
                os.link(artifact, dest)
        else:
            verify(dest, digest)
    print("Weights and server archive verified.")


def serve(directory):
    # Re-extract the hash-checked bundle to avoid trusting a stale shared library.
    for name, (_, digest) in FILES.items():
        verify(directory/name, digest)
    endpoint = directory/"proof.sock"
    check(len(os.fsencode(endpoint)) <= 100, "use a shorter model directory")
    check(not os.path.lexists(endpoint), "socket path already exists")
    with TemporaryDirectory(dir=directory) as temp:
        with tarfile.open(directory/"llama.tar.gz") as archive:
            archive.extractall(temp, filter="data")
        executable = Path(temp)/"llama-b13895"/"llama-server"
        verify(executable, PROGRAM)
        print("Starting", endpoint, flush=True)
        try:
            child = subprocess.Popen([executable, "-m", directory/"q9.gguf", "--host", endpoint, *SERVER])
            try:
                return child.wait()
            except KeyboardInterrupt:
                if child.poll() is None:
                    child.terminate()
                return child.wait()
        finally:
            if endpoint.is_socket():
                endpoint.unlink()


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["fetch", "serve"])
    cli.add_argument("directory", type=Path, help="a private directory with at least 6 GiB available")
    args = cli.parse_args()
    directory = args.directory.expanduser().resolve()
    os.umask(0o077)
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    st = directory.stat()
    check(st.st_uid == os.getuid() and st.st_mode & 0o077 == 0, "use a private directory owned by your user")
    if args.action == "fetch":
        fetch(directory)
        return 0
    return serve(directory)


if __name__ == "__main__":
    raise SystemExit(main())
