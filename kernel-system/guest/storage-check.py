#!/usr/bin/python3.13
# SPDX-License-Identifier: GPL-2.0-only
"""Check all typed rows in the restored SQLite WAL database."""
import sqlite3

if not __debug__:
    raise RuntimeError("checks disabled")
db=sqlite3.connect("/tmp/restored.db")
assert db.execute("PRAGMA integrity_check").fetchall()==[("ok",)]
expected=[(i,i%31,i*3+5*(i%7==0),str(i)*8) for i in range(2048) if i%11]
assert db.execute("SELECT id,grp,n,info FROM jobs ORDER BY id").fetchall()==expected
db.close()
print("STORAGE_WAL",len(expected),sum(r[2] for r in expected),flush=True)
