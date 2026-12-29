#!/usr/bin/python3.13
# SPDX-License-Identifier: GPL-2.0-only
"""Independent two-CPU validation, outside all measured intervals."""
import os
import re
import mmap
import gc
import hashlib
import json

def chunks(path, n):
    with open(path, "rb", buffering=0) as f:
        parts = []
        while True:
            b = f.read(n)
            if not b:
                return b"".join(parts)
            parts.append(b)

def report(c):
    print("AUDIT", json.dumps(c, sort_keys=True, separators=(",", ":")), flush=True)

def vmstat():
    return {k: int(v) for k,v in (ln.split() for ln in open("/proc/vmstat"))}

assert len(os.sched_getaffinity(0)) == 2
# Names, order, field shape and leading spaces must survive tiny reads.
fingerprints = set()
for n in [1, 2, 3, 7, 13, 63, 255, 511, 1023, 4095, 4096, 16384]:
    rows = []
    for file in ["netstat", "snmp"]:
        data = chunks("/proc/net/" + file, n)
        assert data.endswith(b"\n")
        lines = data.splitlines()
        assert len(lines) % 2 == 0
        for h,v in zip(lines[::2], lines[1::2]):
            assert v.startswith(h.split()[0]) and len(h.split()) == len(v.split())
            assert v == b" ".join(v.split()) and h == b" ".join(h.split())
            assert all(re.fullmatch(b"-?[0-9]+", col) for col in v.split()[1:])
            if h.startswith(b"Tcp:"):
                assert v.split()[h.split().index(b"MaxConn")] == b"-1"
            if not h.startswith(b"IcmpMsg:"):
                rows.append(h)
    fingerprints.add(hashlib.sha256(b"\n".join(rows)).hexdigest())
    for row in chunks("/proc/net/dev", n).splitlines()[2:]:
        dev, data = row.split(b":",1)
        fmt = b" %7d %7d %4d %4d %4d %5d %10d %9d %8d %7d %4d %4d %4d %5d %7d %10d"
        assert data == fmt % tuple(map(int, data.split()))
assert len(fingerprints) == 1

# Sample a quiescent child so the parent collecting the report cannot
# change the child's working set by allocating parsing buffers.
import subprocess
sample = subprocess.Popen(["/bench/resident"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
assert sample.stdout.read(1) == b"r"
child = sample.pid
def mapping(pid, file):
    raw = chunks(f"/proc/{pid}/{file}", 211)
    values = {}
    for name, kb in re.findall(rb"^(\w+): +(\d+) kB$", raw, re.M):
        key=name.decode()
        values[key] = values.get(key,0)+int(kb)
    return values, len(re.findall(b"^Rss:",raw,re.M))
try:
    full, count = mapping(child, "smaps")
    rolled, n = mapping(child, "smaps_rollup")
    assert count > 5 and n == 1
    for key in ["Rss","Anonymous","Private_Dirty","Shared_Dirty","Swap"]:
        assert full[key] == rolled[key], (key,full[key],rolled[key])
    assert 0 <= rolled["Pss"]-full["Pss"] <= count
finally:
    sample.stdin.write(b"1")
    sample.stdin.close()
    assert sample.wait() == 0
report(dict(chunk_reads=12, schema=fingerprints.pop(), mappings=count, rollup_ok=True))

# Reclaim a bounded region using Linux MADV_PAGEOUT. The separate virtio
# swap device belongs only to this disposable VM. Confirm actual transfers
# in both directions, read every marker back and release the mapping.
assert "/dev/vdb" in open("/proc/swaps").read()
before = vmstat()
free_kb = int(re.search(r"MemAvailable:\s+(\d+)", open("/proc/meminfo").read())[1])
size = 96 * 1024**2
mapping = mmap.mmap(-1, size, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS,
                    prot=mmap.PROT_READ | mmap.PROT_WRITE)
for pos in range(0, size, 4096):
    mapping[pos] = (pos // 4096 % 251) + 1
# Debian Python omits the symbolic name. Value 21 comes from
# include/uapi/asm-generic/mman-common.h in the pinned Linux release.
MADV_PAGEOUT = getattr(mmap, "MADV_PAGEOUT", 21)
mapping.madvise(MADV_PAGEOUT)
os.sync()
mapping.madvise(MADV_PAGEOUT)
written = vmstat()
# Page-out may leave clean pages in the swap cache. Use a distinct, temporary
# working set to evict them before reading the original mapping back.
hot_bytes = min(368, free_kb // 1024 + 48) * 1024**2
hot = mmap.mmap(-1, hot_bytes, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS,
                prot=mmap.PROT_READ | mmap.PROT_WRITE)
for pos in range(0, hot_bytes, 4096):
    hot[pos] = 91
assert all(hot[i] == 91 for i in range(0, hot_bytes, 4096))
hot.close()
for pos in range(0, size, 4096):
    assert mapping[pos] == (pos // 4096 % 251) + 1
mapping.close()
gc.collect()
after = vmstat()
ins = after["pswpin"]-before["pswpin"]
outs = after["pswpout"]-before["pswpout"]
assert ins > 0 and outs > 0, (ins, outs, written["pswpout"]-before["pswpout"])
report(dict(bytes=size, swap_in=ins, swap_out=outs, verified_pages=size//4096,
            working_set=hot_bytes, available_kb=free_kb))
