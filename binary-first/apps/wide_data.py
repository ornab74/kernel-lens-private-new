"""Additional real inputs for the post-optimization comparison."""
from argparse import ArgumentParser
import gzip
import json
import os
from pathlib import Path
from shutil import which
import socket
import subprocess
from tempfile import TemporaryDirectory
import time

from datasets import KERNEL, NGINX
from language import ROOT, require
from support import h, store

HOME = ROOT/"wide"
DATA = HOME/"inputs"
INDEX = DATA/"sources.json"
FIXED = {"find": ((1, 0, 0, 1, 1), b"linux"), "sort": ((0, 1, 0, 0, 0), b""),
         "http": ((1, 0, 0, 0, 1), b""), "png": ((0, 1, 1, 1, 1), b"")}
QUERIES = {"symbols": (2, (("at least", 256), ("plus", 63), ("divide", 64), ("times", 64)), "annotate"),
           "requests": (2, (("above", 0), ("at most", 0xffffffff)), "count")}
NAMES = (*FIXED, *QUERIES)


def traffic(table):
    exe = Path(os.getenv("LENS_NGINX") or which("nginx")).resolve()
    with TemporaryDirectory() as d:
        folder = Path(d)
        catalog = b"".join(table.splitlines(keepends=True)[:96])
        (folder/"catalog.txt").write_bytes(catalog)
        sock = str(folder/"service")
        config = folder/"run.conf"
        cfg = NGINX.replace("@SOCKET@", sock).replace("location = /empty",
                "location = /catalog.txt { root "+str(folder)+"; }\n        location = /empty")
        config.write_text(cfg)
        proc = subprocess.Popen([exe, "-p", d+"/", "-c", config, "-e", "stderr"],
                                cwd=d, stdout=subprocess.DEVNULL)
        try:
            stop = time.monotonic()+5
            while not Path(sock).exists() and proc.poll() is None and time.monotonic() < stop:
                time.sleep(.01)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
                conn.settimeout(4)
                conn.connect(sock)
                requests = [
                    ("GET", "catalog.txt", 200, catalog), ("HEAD", "catalog.txt", 200, b""),
                    ("GET", "catalog.txt", 206, catalog[17:96]), ("GET", "queue", 503, b"please retry"),
                    ("GET", "missing", 404, b"no such file"), ("GET", "empty", 204, b""),
                    ("GET", "small", 200, b"sample"), ("GET", "new", 201, b"created"),
                ]
                with conn.makefile("rb") as stream:
                    for i in range(8192):
                        verb, path, code, expected = requests[(i*13+i//11) % len(requests)]
                        extra = "Range: bytes=17-95\r\n" if code == 206 else ""
                        cmd = f"{verb} /{path}?id={i} HTTP/1.1\r\nHost: local\r\n{extra}\r\n"
                        conn.sendall(cmd.encode("ascii"))
                        require(stream.readline().startswith(f"HTTP/1.1 {code} ".encode()), "Nginx status")
                        n = 0
                        while True:
                            header = stream.readline()
                            require(header, "incomplete response")
                            if header == b"\r\n":
                                break
                            if header.lower().startswith(b"content-length:"):
                                n = int(header.split(b":")[1])
                        require(stream.read(0 if verb == "HEAD" else n) == expected, "Nginx body")
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)
        raw = (folder/"requests.log").read_bytes()
        require(len(raw.splitlines()) == 8192, "request count")
        return raw, dict(nginx=h(exe.read_bytes()), served_bytes=len(catalog), catalog=h(catalog))


def fixture(key):
    require(key in NAMES, "unknown input")
    data = gzip.decompress((DATA/(key+".gz")).read_bytes())
    meta = json.loads(INDEX.read_bytes())["files"][key]
    require(meta["sha256"] == h(data) and meta["bytes"] == len(data), "input differs")
    return data


def main(collect=False):
    from PIL import Image
    logs = sorted(p for p in (KERNEL/"logs").glob("*/*/serial.txt") if p.parent.name != "kunit")
    require(len(logs) == 466, "console cohort")
    identity = {str(p.relative_to(KERNEL)): h(p.read_bytes()) for p in logs}
    raw = (KERNEL/"builds/armbase/index.json.gz").read_bytes()
    syms = json.loads(gzip.decompress(raw))["symbols"]
    require(len(syms) == 142106 and all(0 <= s[3] < 2**32 and not
            any(c in s[0]+s[1] for c in "\n\t\r") for s in syms), "symbols")
    table = "".join(f"{s[0]}\t{s[3]}\t{s[1]}\n" for s in syms).encode()
    screen = ROOT.parent/"studio/word-vector.png"
    with Image.open(screen) as img:
        rgb = img.convert("RGB")
        ppm = f"P6\n{rgb.width} {rgb.height}\n255\n".encode()+rgb.tobytes()
    if collect:
        log, meta = traffic(table)
    else:
        log, meta = fixture("http"), json.loads(INDEX.read_bytes())["http"]
    success = []
    for line in log.splitlines():
        status, size = line.split(b'"')[2].split()[:2]
        if 200 <= int(status) < 300:
            success.append(status+b"\t"+size+b"\n")
    blobs = dict(find=b"".join(p.read_bytes() for p in logs), http=log,
                 sort=b"".join(f"{s[3]}\n".encode() for s in syms),
                 symbols=table, requests=b"".join(success), png=ppm)
    info = {}
    for k, value in blobs.items():
        require(k in NAMES, "key")
        if collect:
            DATA.mkdir(exist_ok=True)
            dest = DATA/(k+".gz")
            if not dest.exists():
                with dest.open("xb") as f:
                    f.write(gzip.compress(value, mtime=0))
            require(gzip.decompress(dest.read_bytes()) == value, "bytes changed")
        else:
            require(value == fixture(k), "different input")
        info[k] = dict(sha256=h(value), bytes=len(value))
        print(k, len(value))
    store(INDEX, dict(sources=identity, http=meta, index=h(raw), screenshot=h(screen.read_bytes()),
                      files=info, successful=len(success)), collect)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--collect", action="store_true")
    main(**vars(cli.parse_args()))
