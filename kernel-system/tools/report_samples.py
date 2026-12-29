#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Capture counter values at four points in two known clean Linux guests."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from modules import encode
from storage import run
from surface import ROOT, read, save, digest, tag

STAGES = {"initial": (), "files": ("copy","disk","cc"), "sqlite": ("sqlwal",),
          "network": ("redis","http","udp")}
BUILD = ("base","broadbase")
FILES = ("vmstat","stat","meminfo","net/snmp","net/netstat")
LOG = Path("logs/counter-samples")


def parse(text, checks):
    if any(token in text for token in ("LENS ERROR","Call Trace:","BUG:","WARNING:",
                                       "Kernel panic","Oops:")):
        raise ValueError("unexpected guest diagnostics")
    lines = iter(text.splitlines())
    for line in lines:
        if line.startswith("LENS BOOT "):
            if line != "LENS BOOT 6.12.123 0":
                raise ValueError("wrong guest release or CPU count")
            break
    else:
        raise ValueError("missing boot")

    def expect(expected):
        seen = next(lines, None)
        if seen != expected:
            raise ValueError("expected %r and saw %r" % (expected, seen))

    expect("CHECK prepare "+checks["prepare"])
    expect("CHECK invariants "+checks["invariants"])
    captures = {}
    for stage, jobs in STAGES.items():
        for job in jobs:
            expect("CHECK "+job+" "+checks[job])
        expect("SAMPLE "+stage)
        captures[stage] = {}
        for name in FILES:
            expect("COUNTERS "+name)
            raw = []
            for row in lines:
                if row == "END_COUNTERS "+name:
                    break
                if not row or len(row) > 16384 or not row.isascii():
                    raise ValueError("unexpected counter row")
                raw.append(row)
            else:
                raise ValueError("missing separator")
            if not raw:
                raise ValueError("no counters for "+name)
            captures[stage][name] = raw
    expect("SAMPLES_COMPLETE")
    if any(row.startswith(("SAMPLE","LENS ","CHECK ","COUNTERS ")) for row in lines):
        raise ValueError("extra guest record")
    return captures


def collect(key, runtime=None, root=ROOT):
    if key not in BUILD:
        raise ValueError("unexpected baseline")
    log = root/LOG/key
    records = log/"serial.txt"
    boot = read(root/"logs"/key/"m01/trial.json")
    meta = read(root/"builds"/key/"build.json")
    image = root/"builds"/key/"bzImage"
    files = read(root/"config/runtime.json")
    if boot["runtime"] != files or boot["image"] != meta["image"] or digest(image) != meta["image"]:
        raise ValueError("different kernel or guest disk")
    prefix, marker, _ = (root/"guest/init").read_bytes().partition(b'echo "LENS READY $mode $names"')
    if not marker or not prefix.endswith(b"\n"):
        raise ValueError("missing guest boundary")
    init = prefix+(root/"guest/report-samples.sh").read_bytes()
    overlay = encode({"storage-init":(0o100755,init)})
    info = dict(kernel=key, image=meta["image"], config=meta["config"], runtime=files,
                init=hashlib.sha256(init).hexdigest(), overlay=hashlib.sha256(overlay).hexdigest(),
                qemu=boot["qemu_sha256"], firmware=boot["firmware"],
                stages=STAGES, files=FILES, jobs=tag(boot["checks"]))
    if runtime is not None:
        fw=Path(os.environ["QEMU_DATA"])
        qemu=Path(shutil.which("qemu-system-x86_64"))
        if (digest(qemu)!=info["qemu"] or digest(fw/"qboot.rom")!=info["firmware"] or
            any(digest(runtime/f)!=files[f] for f in ("guest.cpio","ext4.raw","manifest.json"))):
            raise ValueError("different QEMU inputs")
        save(log/"inputs.json", info)
        if not records.exists():
            with TemporaryDirectory() as tmp:
                guest=Path(tmp)/"samples.cpio"
                with guest.open("xb") as dst,(runtime/"guest.cpio").open("rb") as src:
                    shutil.copyfileobj(src,dst,length=2**20)
                    dst.write(overlay)
                run(image,guest,runtime/"ext4.raw",records,qemu,fw,3600)
    if tag(read(log/"inputs.json")) != tag(info):
        raise ValueError("different guest plan")
    samples=parse(records.read_text(),boot["checks"])
    receipt=dict(inputs=tag(info), serial=digest(records), samples=tag(samples))
    if runtime is not None:
        save(log/"receipt.json",receipt)
    if read(log/"receipt.json") != receipt:
        raise ValueError("different sample receipt")
    return samples


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runtime",type=Path,help="actually boot guests using this runtime")
    ap.add_argument("--build",choices=BUILD)
    opt=ap.parse_args()
    for key in ([opt.build] if opt.build else BUILD):
        print(key,len(collect(key,opt.runtime)),"stages checked",flush=True)
