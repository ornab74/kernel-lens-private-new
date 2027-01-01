#!/usr/bin/python3.13
# SPDX-License-Identifier: GPL-2.0-only
"""Only for the isolated guest. Check each workload's actual outputs."""

import os
from pathlib import Path
import subprocess
import sys


def observe(active):
    if not active:
        return
    # Four samples per checkpoint. Verify both the metric names and their values.
    for _ in range(4):
        line = next(x for x in Path("/proc/self/smaps_rollup").read_text().splitlines()
                    if x.startswith("Rss:"))
        assert int(line.split()[1]) > 0 and line.split()[2] == "kB"
        for name, section, key in [("snmp", "Tcp:", "InSegs"),
                                   ("netstat", "TcpExt:", "TCPTimeouts")]:
            lines = [s.split() for s in Path("/proc/net", name).read_text().splitlines()
                     if s.startswith(section)]
            assert len(lines) == 2 and len(lines[0]) == len(lines[1])
            assert int(lines[1][lines[0].index(key)]) >= 0


def bundle(active):
    def git(*args, where="/data/git"):
        return subprocess.check_output(["/usr/bin/git", *args], cwd=where).strip()

    before = git("rev-parse", "HEAD")
    tree = git("rev-parse", "HEAD^{tree}")
    observe(active)
    archive = str(Path.cwd()/"repo.bundle")
    git("bundle", "create", archive, "--all")
    observe(active)
    git("bundle", "verify", archive)
    dst = str(Path.cwd()/"copy")
    git("clone", "--quiet", "--template=/empty", archive, dst)
    observe(active)
    assert git("rev-parse", "HEAD", where=dst) == before
    assert git("rev-parse", "HEAD^{tree}", where=dst) == tree
    assert git("status", "--porcelain", where=dst) == b""
    files = git("ls-files", "-z", where=dst).count(b"\0")
    assert files == int(Path("/fixture/count").read_text())
    observe(active)
    return f"{files}-{tree.decode()}"


def snapshot(active):
    import sqlite3
    rows = [(i, (i*37) % 101, f"order-{i:06d}") for i in range(1024)]
    source = sqlite3.connect("live.db")
    source.execute("create table orders(id integer primary key, amount int, name text)")
    source.executemany("insert into orders values(?,?,?)", rows)
    source.commit()
    observe(active)
    destination = sqlite3.connect("snapshot.db")
    source.backup(destination, pages=4)
    destination.close()
    observe(active)
    source.execute("delete from orders where id % 2 = 0")
    source.commit()
    assert source.execute("select count(*) from orders").fetchone() == (512,)
    source.close()
    observe(active)
    recovered = sqlite3.connect("file:snapshot.db?mode=ro", uri=True)
    assert recovered.execute("pragma integrity_check").fetchall() == [("ok",)]
    assert recovered.execute("select * from orders order by id").fetchall() == rows
    recovered.close()
    observe(active)
    return str(sum(v for _, v, _ in rows))


def ledger(active):
    import socket
    import time
    daemon = subprocess.Popen(["redis-server", "--bind", "127.0.0.1", "--port", "6388",
                               "--dir", str(Path.cwd()), "--save", "", "--loglevel", "warning"],
                              stdout=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                link = socket.create_connection(("127.0.0.1", 6388), timeout=5)
                break
            except OSError:
                time.sleep(0.02)
        else:
            raise TimeoutError("guest database did not start")
        with link, link.makefile("rb") as reader:
            link.sendall(b"MSET left 1000 right 0\r\n")
            assert reader.readline() == b"+OK\r\n"
            for i in range(1, 129):
                link.sendall(b"MULTI\r\nDECR left\r\nINCR right\r\nEXEC\r\n")
                expected = f"+OK\r\n+QUEUED\r\n+QUEUED\r\n*2\r\n:{1000-i}\r\n:{i}\r\n".encode()
                assert reader.read(len(expected)) == expected
                if i % 32 == 0:
                    observe(active)
            link.sendall(b"MGET left right\r\n")
            expected = b"*2\r\n$3\r\n872\r\n$3\r\n128\r\n"
            assert reader.read(len(expected)) == expected
            link.sendall(b"SHUTDOWN NOSAVE\r\n")
            assert not reader.read(1)
        assert daemon.wait(timeout=30) == 0
    finally:
        if daemon.poll() is None:
            daemon.terminate()
            daemon.wait(timeout=30)
    return "872+128"


def stream(active):
    import csv
    import gzip
    import io
    record = lambda i: [str(i), f"part,{i % 17}", str(i*i)]
    with gzip.open("report.csv.gz", "wt", encoding="utf-8", newline="", compresslevel=1) as output:
        writer = csv.writer(output)
        for i in range(2048):
            writer.writerow(record(i))
            if i % 512 == 511:
                output.flush()
                observe(active)
    with Path("decoded.csv").open("wb") as recovered:
        subprocess.run(["/usr/bin/gzip", "-dc", "report.csv.gz"], stdout=recovered, check=True)
    with io.open("decoded.csv", encoding="utf-8", newline="") as f:
        data = list(csv.reader(f))
    assert data == [record(i) for i in range(2048)]
    return str(sum(int(row[2]) for row in data))


if __name__ == "__main__":
    if not __debug__ or not Path("/bench/run").is_file() or not Path("/fixture/count").is_file():
        raise RuntimeError("requires an isolated lab guest with assertions enabled")
    name, = sys.argv[1:]
    task = {f.__name__: f for f in (bundle, snapshot, ledger, stream)}[name.removesuffix("stats")]
    path = Path("/data")/("workload-"+name)
    path.mkdir()
    os.chdir(path)
    print("CHECK", name, task(name.endswith("stats")), flush=True)
