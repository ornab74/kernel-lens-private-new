#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Independent reconstruction of common file evidence from separate build indexes."""
from pathlib import Path
import csv
import gzip
import hashlib
import io
import json
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from common_sources import Agreement


def stamp(i):
    return f"{i:064x}"


def add(groups,i,alias=False):
    mods={"net.ko":{"sha256":stamp(200)},"unused.ko":{"sha256":stamp(201)}}
    data=dict(modules=mods,elf=stamp(i*2+1),image=stamp(i*2))
    labels={"a.c":stamp(500),"b.c":stamp(510+i),"extra.c":stamp(520),"core.c":stamp(530)}
    entries=[("net.ko","a.c"),("net.ko","b.c"),("net.ko","a.c"),("","core.c")]
    if i==1:
        entries.append(("net.ko","extra.c"))
    if alias:
        mods["alias.ko"]=mods["net.ko"]
        entries.append(("alias.ko","b.c"))
    groups.add("k"+str(i),data,dict(sources=labels,symbols=[
        ["func",p,91,10,"",m] for m,p in entries]))


class CommonLocations(unittest.TestCase):
    def test_intersection(self):
        a=Agreement()
        add(a,1)
        self.assertEqual(a.results()[0]["repeated"],0)
        add(a,2)
        stats,raw=a.results()
        self.assertEqual(stats["repeated"],2)
        self.assertEqual(stats["repeated_modules"],2)
        self.assertEqual(stats["usable"],1)
        self.assertEqual([stats[k] for k in ("union","absent","different","accepted")],[3,1,1,1])
        main=next(r for r in csv.DictReader(io.StringIO(raw.decode())) if r["sha256"]==stamp(200))
        expected=hashlib.sha256((stamp(500)+"  a.c\n").encode()).hexdigest()
        self.assertEqual(main["shared_path_list_sha256"],expected)

    def test_multiple_parts_need_all_locations(self):
        a=Agreement()
        add(a,1,alias=True)
        add(a,2)
        stats=a.results()[0]
        self.assertEqual(stats["accepted"],0)
        self.assertEqual(stats["different"],1)
        self.assertEqual(stats["absent"],2)
        with self.assertRaises(ValueError):
            add(a,1)

    def test_missing_module(self):
        data=dict(modules={},elf=stamp(5),image=stamp(6))
        with self.assertRaises(ValueError):
            Agreement().add("missing",data,dict(sources={},symbols=[["x","x.c",1,2,"","bad.ko"]]))

    def test_census(self):
        path=ROOT/"results/shared-source.csv.gz"
        if not path.exists():
            self.skipTest("no shared-source census")
        totals=json.loads(gzip.decompress((ROOT/"results/tree.json.gz").read_bytes()))["agreement"]
        raw=gzip.decompress(path.read_bytes())
        rows=list(csv.DictReader(io.StringIO(raw.decode())))
        self.assertEqual(hashlib.sha256(raw).hexdigest(),totals["csv_sha256"])
        self.assertEqual(len(rows),totals["repeated"])
        self.assertEqual(len({r["sha256"] for r in rows}),len(rows))
        for row in rows:
            self.assertGreater(len(set(row["builds"].split())),1)
            self.assertEqual(int(row["union_paths"]),sum(int(row[k]) for k in
                             ("missing_context","unverified_version","shared_paths")))
        self.assertEqual(sum(int(r["shared_paths"])>0 for r in rows),totals["usable"])


if __name__=="__main__":
    unittest.main()
