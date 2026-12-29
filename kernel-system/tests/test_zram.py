#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Detect accidental changes to the independent module experiment."""
import sys
import unittest
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import zramdata as data
import zramstudy as study
import zramguest as guest
from zpages_check import MODULE,expected,action,SOURCE


class ShapeTests(unittest.TestCase):
    def test_scalar_and_grouped(self):
        fields=data.page_fields(bytes(data.PAGE))
        self.assertEqual(fields,dict(pages=1,entered=1,same=1,scalar=510,saved_steps=381))
        for j in range(512):
            page=bytearray(data.PAGE)
            page[8*j]=17
            row=data.page_fields(page)
            before=1
            after=1
            if j not in (0,511):
                before+=j
                after+=min(127,(j+3)//4)+max(j-508,0)
            self.assertEqual(row["scalar"],before-1)
            self.assertEqual(row["saved_steps"],before-after)
            self.assertFalse(row["same"])

    def test_bind_edited_source(self):
        self.assertEqual([SOURCE],action()["files"])
        self.assertEqual(action()["module"],MODULE)
        self.assertEqual(248180,sum(expected().values()))
        with self.assertRaises(ValueError):
            data.page_fields(b"123")

    def test_database(self):
        if not (ROOT/data.MANIFEST).exists():
            self.skipTest("zram inputs not present")
        raw=data.load()
        info=data.read(ROOT/data.MANIFEST)
        self.assertEqual(len(raw["catalog"]),len(raw["pruned"]))
        self.assertEqual(info["catalog"]["rows"]//4,info["pruned"]["rows"])
        self.assertLess(info["catalog"]["free_pages"],info["pruned"]["free_pages"])
        self.assertEqual({"842","lzo","lzo-rle","deflate","lz4","lz4hc","zstd"},
                         {v["codec"] for v in info["images"].values() if v["pages"]>v["same"]})

    def test_cost_fit(self):
        names=[*data.PROBES,*data.CHECKS]
        f={k:data.page_fields(data.synthetic(k)) for k in names}
        a={"cases":{}}
        b={"cases":{}}
        for k,v in f.items():
            a["cases"][k+"-write"]=dict(kernel=9000000)
            b["cases"][k+"-write"]=dict(kernel=9000000+7*v["pages"]-4*v["entered"]-3*v["saved_steps"])
        learned=study.fit([(a,b)],f,list(data.PROBES))
        np.testing.assert_allclose(learned["coefficients"],[-7,4,3],atol=1e-7)
        scored=study.predict(learned,f,a,list(data.CHECKS))
        self.assertEqual(scored["nonzero"]["saved"],9000000-study.value(b,"nonzero"))
        with self.assertRaises(ValueError):
            study.predict(learned,f,a,["middle"])
        with self.assertRaises(ValueError):
            study.fit([(a,b)],f,["edges","empty"])


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.metrics={"images":{"tree":dict(codec="lz4hc",bytes=4096,same=0,pages=1,sha256="abc")}}
        self.report="\n".join(["Z_START 6.12.123 count",*["Z_LOAD "+k for k in guest.PATHS],
            "Z_CASE tree lz4hc 4096","Z_INTERVAL write 4096 1000000","Z_INTERVAL read 4096 2000000",
            "Z_READBACK 4096","Z_STATS 4096 123 4096 0 4096 0 0 0 0","Z_IO 0 0 0 0",
            "Z_END tree",*["Z_DROP "+k for k in reversed(guest.PATHS)],"Z_COMPLETE"])
        self.rows=[[1,45100,25],[2,20000,10]]

    def parse(self):
        return guest.parse(self.report,["tree"],self.metrics,{},self.rows)

    def test_success(self):
        self.assertEqual(self.parse()["cases"]["tree-write"]["total"],45125)
        self.assertEqual(self.parse()["checks"]["tree"]["compressed"],123)

    def test_malformed(self):
        raw=self.report
        for before,after in [("Z_IO 0","Z_IO 1"),("Z_COMPLETE",""),("Z_DROP zram",""),
                             ("Z_LOAD zram","Z_LOAD zram\nZ_LOAD zram"),("Z_READBACK 4096","Z_READBACK 1"),
                             (" 4096 0 0 0 0"," 4096 1 0 0 0"),("read 4096","write 4096"),
                             ("tree lz4","tree lzo"),("Z_COMPLETE","Z_COMPLETE\nWARNING: CPU: 0")]:
            self.report=raw.replace(before,after)
            with self.subTest(change=before),self.assertRaises(ValueError):
                self.parse()

    def test_swapped_intervals(self):
        self.rows.reverse()
        with self.assertRaises(ValueError):
            self.parse()

    def test_trace(self):
        self.report=self.report.replace(" count"," trace").replace("Z_STATS","Z_CALL do_zram 176\nZ_STATS")
        catalog={"do_zram":{"module":MODULE}}
        doc=guest.parse(self.report,["tree"],self.metrics,catalog)
        self.assertEqual(doc["calls"]["tree"]["do_zram"],176)
        with self.assertRaises(ValueError):
            guest.parse(self.report,["tree"],self.metrics,{})

    def test_ambiguous_displayed_names(self):
        n="a"*30
        rows=[[n+"x","path",123,100,"t",MODULE],[n+"y","other",44,20,"t",""],
              ["ok","source",5,100,"T",MODULE],["other","",0,1,"t",MODULE]]
        self.assertEqual(list(guest.sources(rows)),["ok"])


if __name__=="__main__":
    unittest.main()
