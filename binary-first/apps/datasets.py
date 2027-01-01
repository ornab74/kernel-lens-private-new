"""Rebuild the four real application inputs. Only --collect runs a private Nginx."""
import argparse
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import which
import socket
import subprocess
from tempfile import TemporaryDirectory
import time

from language import ROOT, require


INPUTS = ROOT/"inputs"
KERNEL = ROOT.parents[1]/"kernel-system"
KEYS = ("find", "sort", "http", "png")
REQUESTS = 16384
NGINX = """daemon off;
master_process off;
error_log stderr error;
pid app.pid;
events { worker_connections 32; }
http {
    log_format local 'unix - - [local] "$request" $status $body_bytes_sent "-" "local"';
    access_log requests.log local;
    client_body_temp_path client_body;
    proxy_temp_path proxy;
    fastcgi_temp_path fast_client;
    uwsgi_temp_path uwsgi;
    scgi_temp_path scgi;
    keepalive_requests 20000;
    server {
        listen unix:@SOCKET@;
        location = /empty { return 204; }
        location = /small { return 200 "sample"; }
        location = /large { return 200 "much larger sample for the local measurement"; }
        location = /queue { return 503 "please retry"; }
        location = /missing { return 404 "no such file"; }
        location = /submit { return 202 "queued"; }
        location = /new { return 201 "created"; }
        location = /denied { return 403 "not allowed"; }
    }
}
"""


def sha(raw):
    return sha256(raw).hexdigest()


def access_log():
    program = os.environ.get("LENS_NGINX") or which("nginx")
    require(program is not None, "set LENS_NGINX to the local Nginx executable")
    exe = Path(program).resolve()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        sock = str(folder/"site.sock")
        config = folder/"site.conf"
        config.write_text(NGINX.replace("@SOCKET@", sock))
        proc = subprocess.Popen([exe, "-p", tmp+"/", "-c", config, "-e", "stderr"],
                                cwd=tmp, stdout=subprocess.DEVNULL)
        try:
            stop = time.monotonic()+5
            while not Path(sock).exists() and proc.poll() is None and time.monotonic() < stop:
                time.sleep(.01)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
                conn.settimeout(4)
                conn.connect(sock)
                sites = (("empty", 204), ("small", 200), ("large", 200), ("queue", 503),
                         ("missing", 404), ("submit", 202), ("new", 201), ("denied", 403))
                with conn.makefile("rb") as stream:
                    for i in range(REQUESTS):
                        path, code = sites[(i*37 + i//5) % len(sites)]
                        line = f"GET /{path}?row={i} HTTP/1.1"
                        conn.sendall((line+"\r\nHost: local\r\n\r\n").encode())
                        require(stream.readline().startswith(f"HTTP/1.1 {code} ".encode()),
                                "unexpected Nginx response")
                        size = 0
                        while True:
                            line = stream.readline()
                            require(line, "truncated response")
                            if line == b"\r\n":
                                break
                            if line.lower().startswith(b"content-length:"):
                                size = int(line.split(b":")[1])
                        require(len(stream.read(size)) == size, "response size")
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)
        data = (folder/"requests.log").read_bytes()
        require(len(data.splitlines()) == REQUESTS, "log size")
        version = subprocess.check_output([exe, "-v"], stderr=subprocess.STDOUT).decode().strip()
        return data, {"requests": REQUESTS, "nginx": sha(exe.read_bytes()), "version": version}


def get(k):
    raw = gzip.decompress((INPUTS/(k+".gz")).read_bytes())
    receipt = json.loads((INPUTS/"manifest.json").read_bytes())[k]
    require(sha(raw) == receipt["sha256"] and len(raw) == receipt["bytes"], "modified input "+k)
    return raw


def corpus():
    pieces = {k: get(k) for k in KEYS}
    lines = pieces["find"].splitlines(keepends=True)
    require(len(lines) > 1000, "short log corpus")
    return pieces


def prepare(collect):
    from PIL import Image
    logs = sorted((KERNEL/"logs").glob("*/kunit/serial.txt"))
    require(len(logs) == 29, "changed KUnit cohort")
    images = {str(p.relative_to(KERNEL)): sha(p.read_bytes()) for p in logs}
    raw = (KERNEL/"builds/base/index.json.gz").read_bytes()
    symbols = json.loads(gzip.decompress(raw))["symbols"]
    require(len(symbols) == 67387, "symbol index")
    shot = ROOT.parent/"hello-proof.png"
    with Image.open(shot) as raster:
        rgb = raster.convert("RGB")
        ppm = f"P6\n{rgb.width} {rgb.height}\n255\n".encode()+rgb.tobytes()
    store = INPUTS/"manifest.json"
    if collect:
        log, metadata = access_log()
    else:
        item = json.loads(store.read_bytes())["http"]
        log, metadata = get("http"), item["source"]
    datasets = {
        "find": (b"".join(p.read_bytes() for p in logs), images),
        "sort": (b"".join(f"{s[3]}\n".encode() for s in symbols), {"index": sha(raw)}),
        "http": (log, metadata),
        "png": (ppm, {"screenshot": sha(shot.read_bytes())}),
    }
    index = {}
    for key, (data, info) in datasets.items():
        dest = INPUTS/(key+".gz")
        if collect and not dest.exists():
            INPUTS.mkdir(exist_ok=True)
            with dest.open("xb") as out:
                out.write(gzip.compress(data, mtime=0))
        require(gzip.decompress(dest.read_bytes()) == data, "different data "+key)
        index[key] = dict(bytes=len(data), sha256=sha(data), source=info)
        print(key, len(data), sha(data))
    text = (json.dumps(index, indent=2, sort_keys=True)+"\n").encode()
    if collect and not store.exists():
        with store.open("xb") as out:
            out.write(text)
    require(store.read_bytes() == text, "different manifest")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--collect", action="store_true", help="recreate Nginx traffic in a local socket")
    prepare(cli.parse_args().collect)
