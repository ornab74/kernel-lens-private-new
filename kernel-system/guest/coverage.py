#!/usr/bin/python3.13
# SPDX-License-Identifier: GPL-2.0-only
"""Read the kernel's gcov debugfs interface in stable order, skipping symlinks."""
import os
from pathlib import Path

source = Path("/sys/kernel/debug/gcov")
dest = Path("/tmp/profiles")
n = 0
for top, dirs, names in os.walk(source):
    dirs.sort()
    for name in sorted(names):
        if not name.endswith(".gcda"):
            continue
        p = Path(top) / name
        if p.is_symlink():
            continue
        data = p.read_bytes()
        assert data.startswith(b"adcg") and len(data) >= 16
        target = dest / p.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        n += 1
assert n > 100
print("GCOV FILES", n, flush=True)
