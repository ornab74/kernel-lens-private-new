#!/usr/bin/python3.13
# SPDX-License-Identifier: GPL-2.0-only
"""Measure one real deletion, then verify all remaining records after remount."""
import sqlite3
import sys

if len(sys.argv)!=2 or sys.argv[1] not in ("delete","verify") or not __debug__:
    raise ValueError("expected one operation and enabled assertions")

if sys.argv[1]=="delete":
    db=sqlite3.connect("/data/release.db")
    assert db.execute("pragma journal_mode=delete").fetchone()==("delete",)
    assert db.execute("pragma secure_delete=on").fetchone()==(1,)
    db.execute("pragma synchronous=full")
    rows=db.execute("select count(*) from files").fetchone()[0]
    with db:
        db.execute("delete from files where rowid > ?",(rows//4,))
    assert db.total_changes==rows-rows//4
    db.close()
else:
    db=sqlite3.connect("file:/data/release.db?mode=ro",uri=True)
    old=sqlite3.connect("file:/drive/catalog?mode=ro",uri=True)
    assert db.execute("pragma integrity_check").fetchall()==[("ok",)]
    assert db.execute("pragma page_size").fetchone()==(4096,)
    limit=old.execute("select count(*) from files").fetchone()[0]//4
    fields="select rowid,path,bytes,sha256 from files order by rowid"
    n=0
    for a,b in zip(db.execute(fields),old.execute(fields+" limit ?",(limit,)),strict=True):
        assert a==b
        n+=1
    assert n==limit
    count,size=db.execute("select count(*),sum(bytes) from files indexed by bysize where bytes>=4096").fetchone()
    print("ZD_SQL",n,count,size)
    db.close()
    old.close()
