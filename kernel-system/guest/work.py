#!/usr/bin/python3.13
# SPDX-License-Identifier: GPL-2.0-only
"""Deterministic guest-side jobs. Assertions are part of the experiment."""
import os
import sys

case = sys.argv[1]
if not __debug__:
    raise RuntimeError("checks disabled")


def get(path):
    with open(path, "rb") as f:
        return f.read()


def check(out):
    print("CHECK", case, out, flush=True)


def sql():
    import sqlite3
    read = case == "sqlread"
    path = {"sqlread": "/data/pre.db", "prepare": "/data/pre.db",
            "sqlwal": "/data/wal.db", "sqltemp": "/tmp/db/ram.db"}[case]
    cx = sqlite3.connect(path)
    if not read:
        wal = case == "sqlwal"
        mode = "WAL" if wal else "DELETE"
        assert cx.execute("pragma journal_mode=" + mode).fetchone()[0] == mode.lower()
        cx.execute("pragma synchronous=FULL")
        cx.execute("create table jobs(id integer primary key, grp integer, n integer, info text)")
        cx.execute("create index groups on jobs(grp, n)")
        for batch in range(16):
            with cx:
                cx.executemany("insert into jobs values(?,?,?,?)", [
                    (i, i % 31, i * 3, str(i) * 8)
                    for i in range(batch * 128, batch * 128 + 128)])
        with cx:
            cx.execute("update jobs set n=n+5 where id%7=0")
            cx.execute("delete from jobs where id%11=0")
        if wal:
            assert cx.execute("pragma wal_checkpoint(TRUNCATE)").fetchone()[0] == 0
    expected = [0] * 31
    for i in range(2048):
        if i % 11:
            expected[i % 31] += 3 * i + 5 * (i % 7 == 0)
    for _ in range(18 if read else 1):
        found = [cx.execute("select sum(n) from jobs where grp=?", (g,)).fetchone()[0]
                 for g in range(31)]
        assert expected == found
    assert cx.execute("pragma integrity_check").fetchall() == [("ok",)]
    cx.close()
    check(sum(expected))


groups = {
    "memstat": ["meminfo", "vmstat"],
    "procstat": ["self/stat", "self/status", "self/statm", "self/io"],
    "smaps": ["self/maps", "self/smaps", "self/smaps_rollup"],
    "netstat": ["net/netstat"],
    "snmp": ["net/snmp"],
    "interfaces": ["net/dev"],
    "sysstat": ["stat", "diskstats", "uptime", "loadavg", "schedstat"],
}


def invariants():
    import re
    import hashlib
    # A contract independent of the learner. Counts themselves vary between boots.
    fingerprint = []
    for name in ["net/snmp", "net/netstat"]:
        lines = get("/proc/" + name).splitlines()
        assert len(lines) % 2 == 0 and len(lines) >= 4
        for head, values in zip(lines[::2], lines[1::2]):
            assert head.split()[0] == values.split()[0]
            assert len(head.split()) == len(values.split()) >= 2
            assert head == b" ".join(head.split())
            assert values == b" ".join(values.split())
            assert all(re.fullmatch(b"-?[0-9]+", v) for v in values.split()[1:])
            if head.startswith(b"Tcp:"):
                assert values.split()[head.split().index(b"MaxConn")] == b"-1"
            fingerprint.append(head)
    dev = get("/proc/net/dev").splitlines()
    assert len(dev) >= 3 and dev[2].startswith(b"    lo:")
    counters = [int(x) for x in dev[2].split(b":")[1].split()]
    assert len(counters) == 16
    fingerprint.extend(dev[:2])
    mem = get("/proc/meminfo").splitlines()
    assert mem[0].startswith(b"MemTotal:") and len(mem) > 20
    for line in mem:
        key, val = line.split(b":", 1)
        assert val.split()[0].isdigit()
        fingerprint.append(key)
    vm = get("/proc/vmstat").splitlines()
    assert len(vm) > 40
    for line in vm:
        key, val = line.split(b" ")
        assert val.isdigit()
        fingerprint.append(key)
    st = get("/proc/self/stat").split()
    assert int(st[0]) == os.getpid() and len(st) == 52
    assert b"\nVmRSS:" in get("/proc/self/status")
    assert b"\nRss:" in get("/proc/self/smaps")
    assert get("/proc/stat").startswith(b"cpu  ")
    assert b"vda" in get("/proc/diskstats")
    check(hashlib.sha256(b"\n".join(fingerprint)).hexdigest())


def sample():
    group = [f for fields in groups.values() for f in fields] if case == "collector" else groups[case]
    paths = ["/proc/" + f for f in group]
    repeats = {"collector": 20, "smaps": 24, "interfaces": 320}.get(case, 96)
    n = 0
    for _ in range(repeats):
        for path in paths:
            buf = get(path)
            assert buf and b"\n" in buf, path
            n += 1
    check(n)


if case in ("prepare", "sqlwal", "sqltemp", "sqlread"):
    sql()
elif case == "invariants":
    invariants()
elif case in groups or case == "collector":
    sample()
elif case == "mmap":
    import mmap
    data = get("/fixture/payload")
    path = "/data/mapped"
    with open(path, "w+b") as f:
        f.truncate(len(data))
        with mmap.mmap(f.fileno(), 0) as m:
            for i in range(0, len(data), 4096):
                m[i:i+4096] = data[i:i+4096]
            m.flush()
    assert get(path) == data
    check(len(data))
elif case == "pycompile":
    import py_compile
    import importlib.util
    for mod in ("argparse", "inspect", "ast", "tarfile", "pathlib/__init__", "http/client"):
        src = "/usr/lib/python3.13/" + mod + ".py"
        dst = "/tmp/" + mod.replace("/", "_") + ".pyc"
        py_compile.compile(src, cfile=dst, doraise=True)
        assert get(dst).startswith(importlib.util.MAGIC_NUMBER)
    check(6)
elif case == "http":
    import http.client
    data = get("/data/http.c")
    for _ in range(24):
        conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
        conn.request("GET", "/http.c")
        res = conn.getresponse()
        assert res.status == 200 and res.read() == data
        conn.close()
    check(len(data) * 24)
elif case in ("unix", "udp"):
    import socket
    if case == "unix":
        a, b = socket.socketpair()
    else:
        a, b = [socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in range(2)]
        a.bind(("127.0.0.1", 0))
        b.bind(("127.0.0.1", 0))
        a.connect(b.getsockname())
        b.connect(a.getsockname())
    for i in range(1024):
        msg = i.to_bytes(4, "little") * 256
        a.sendall(msg)
        assert b.recv(1024) == msg
        b.sendall(msg[:8])
        assert a.recv(8) == msg[:8]
    a.close()
    b.close()
    check(1024)
else:
    raise ValueError(case)
