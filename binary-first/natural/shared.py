"""Format, audit and bounded resource conventions. x86-64 Linux only."""
from hashlib import sha256
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAGE, DATA, ENTRY, LIB = 4096, 512, 65536, 1048576
STEPS = 150_000_000
OPS = 2048
MAX_FILE = 512*1024
MAX_C = 4*1024*1024


class Reject(ValueError):
    pass


def check(ok, why):
    if not ok:
        raise Reject(why)


def sha(raw):
    return sha256(raw).hexdigest()


def filehash(path):
    return sha(Path(path).read_bytes())


def encode(obj):
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False)+"\n").encode()


def save(path, data, executable=False):
    path = Path(path)
    fd = os.open(path, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(data)
        out.flush()
        if executable:
            os.fchmod(out.fileno(), 0o700)


def record(name, data, create=False):
    path = ROOT/name
    if create and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        save(path, data)
    check(path.read_bytes() == data, f"archive differs for {name}")


def read_program(path):
    with Path(path).open("rb") as f:
        data = f.read(MAX_FILE+1)
    check(len(data) <= MAX_FILE, "image too large")
    return data


def align(n, multiple=PAGE):
    return ((n+multiple-1)//multiple)*multiple


def library():
    raw = (ROOT/"lib/service.bin").read_bytes()
    abi = json.loads((ROOT/"lib/abi.json").read_bytes())
    check(abi["sha256"] == sha(raw) and len(raw) == abi["bytes"] and
          abi["state_address"] == align(len(raw)), "support library differs")
    return raw, abi
