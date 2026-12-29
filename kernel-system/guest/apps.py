#!/usr/bin/python3.13
# SPDX-License-Identifier: GPL-2.0-only
"""Fixed-work application validation. All data and services stay inside one guest."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import time

job=sys.argv[1]
content=bytes(range(256))*256


def check(message):
    print("CHECK",job,message,flush=True)


def one_request(c,close=False):
    headers={"Connection":"close"} if close else {}
    c.request("GET","/content",headers=headers)
    r=c.getresponse()
    assert r.status==200 and r.read()==content
    assert r.will_close==close


if job=="prepare":
    Path("/data/content").write_bytes(content)
elif job=="ready":
    for i in range(200):
        c=http.client.HTTPConnection("127.0.0.1",8083,timeout=4)
        try:
            one_request(c)
            break
        except ConnectionRefusedError:
            time.sleep(0.01)
        finally:
            c.close()
    else:
        raise RuntimeError("nginx did not start")
elif job=="kbuild":
    os.environ.update(KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC",
                      KBUILD_BUILD_USER="lab", KBUILD_BUILD_HOST="offline",KBUILD_BUILD_VERSION="1")
    sp.run(["make","--no-print-directory","-C","/linux","-j2","M=/data/modules","modules"],check=True)
    parts=[]
    for name in ["kobject-example","kset-example"]:
        path=Path("/data/modules")/(name+".ko")
        data=path.read_bytes()
        assert data[:4]==b"\x7fELF" and b"vermagic=6.12.123" in data
        assert b".modinfo" in data and b"init_module" in data and b"cleanup_module" in data
        parts.append(name+"="+hashlib.sha256(data).hexdigest())
    check(" ".join(parts))
elif job=="repack":
    os.chdir("/data/git")
    def git(*cmd):
        return sp.check_output(["git",*cmd],text=True).strip()
    original=git("rev-parse","HEAD^{tree}")
    git("-c","pack.threads=1","repack","-a","-d","--window=4","--depth=8")
    git("fsck","--full","--strict")
    info=dict(x.split(": ",1) for x in git("count-objects","-v").splitlines())
    assert int(info["packs"])==1 and int(info["in-pack"])>=346
    assert original==git("rev-parse","HEAD^{tree}")
    check("tree="+original+" packed="+info["in-pack"])
elif job in ("aio","ring"):
    engine={"aio":"libaio","ring":"io_uring"}[job]
    path="/data/"+job+".bin"
    report="/tmp/"+job+".json"
    expected=8*1024*1024
    cmd=["fio","--name=verify","--thread=1","--direct=1","--ioengine="+engine,"--rw=write",
         "--filename="+path,"--bs=16k","--size=8m","--iodepth=8","--verify=pattern",
         "--verify_pattern=0x5a","--do_verify=1","--verify_fatal=1","--end_fsync=1",
         "--eta=never","--output-format=json","--output="+report]
    rc=sp.run(cmd).returncode
    if rc or not Path(report).exists():
        if Path(report).exists():
            print(Path(report).read_text()[:800])
        raise RuntimeError("fio failed")
    d=json.loads(Path(report).read_text())
    assert "fio-3.39" in d["fio version"] and len(d["jobs"])==1
    values=d["jobs"][0]
    assert values["error"]==0 and os.stat(path).st_size==expected
    assert all(values[k]["io_bytes"]==expected and values[k]["total_ios"]==512 for k in ("read","write"))
    assert Path(path).read_bytes()==b"\x5a"*expected
    check(engine+" direct=1 writes=512 reads=512 verified="+str(expected))
elif job in ("keepalive","connect"):
    close=(job=="connect")
    count=64 if close else 96
    c=http.client.HTTPConnection("127.0.0.1",8083,timeout=8)
    try:
        for i in range(count):
            one_request(c,close)
    finally:
        c.close()
    check("nginx replies="+str(count)+" bytes="+str(count*len(content)))
elif job=="threads":
    cmd=["hackbench","-T","-g","2","-l","32","-f","8","-s","64"]
    s=sp.check_output(cmd,text=True)
    print(s,flush=True)
    assert "Time:" in s and "2" in s and "32" in s and "64" in s
    check("hackbench threads=32 groups=2 loops=32 message_bytes=64")
else:
    raise ValueError(job)
