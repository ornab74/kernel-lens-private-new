#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Unit checks for the separate guest with loadable modules."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import modules as mo


class LoadableTests(unittest.TestCase):
    def test_ambiguous_truncation(self):
        def row(name,file="drivers/block/brd.ko",path="drivers/block/brd.c",line=97):
            return [name,path,line,56,"g",file]
        n="0123456789"*3
        self.assertEqual({},mo.locations([row(n+"a"),row(n+"b")]))
        self.assertEqual({},mo.locations([row(n),row(n+"x","")]))
        self.assertEqual({},mo.locations([row("same"),row("same","drivers/net/dummy.ko")]))
        self.assertEqual({},mo.locations([row("x",line=0),row("y",path="")]))
        hit=mo.locations([row(n+"a"),row(n+"b","drivers/other/unloaded.ko")])
        self.assertEqual(hit[n],dict(name=n+"a",driver="brd",path="drivers/block/brd.c",line=97))

    @staticmethod
    def case():
        data=dict(sums="ab"*32,files={"one":dict(bytes=77)})
        names={name+"_fn":dict(name=name+"_fn",driver=name,line=1,path=name+".c") for name in mo.WORKLOAD}
        lines=["MODULES_BEGIN 6.12.123"]+["MODULE_LOADED "+k for k in mo.DRIVERS]
        lines+=["MODULE_FILES 1 "+data["sums"],"MODULE_LINKS 32 24"]
        lines+=["MODULE_HITS "+k+" 16" for k in names]
        lines+=["MODULE_REMOVED "+k for k in reversed(mo.DRIVERS)]+["MODULES_COMPLETE"]
        return "\n".join(lines)+"\n",data,names

    def test_parse(self):
        text,fixture,names=self.case()
        record=mo.parse(text,fixture,names)
        self.assertEqual(record["observed"],len(mo.WORKLOAD))
        self.assertEqual(record["calls"]["mtd"],0)
        self.assertEqual(record["calls"]["cramfs"],16)
        self.assertEqual(record["source_bytes"],77)

    def test_missing_or_damaged_proof(self):
        text,fixture,names=self.case()
        variants=[text.replace(k+"\n","") for k in text.splitlines()]
        for a,b in [("MODULE_FILES 1","MODULE_FILES 2"),("MODULE_LINKS 32","MODULE_LINKS 31"),
                    (" 16\n"," 0\n"),("dummy_fn","missing_fn"),("MODULE_REMOVED mtd","MODULE_REMOVED bfs"),
                    ("MODULE_HITS brd_fn 16","MODULE_HITS brd_fn 16\nMODULE_HITS brd_fn 1")]:
            variants.append(text.replace(a,b))
        variants+=["Oops:\n"+text,text+"MODULES_INCOMPLETE\n",text+"MODULES_COMPLETE\n",
                   "MODULES_COMPLETE\n"+text.replace("MODULES_COMPLETE","")]
        for i,variant in enumerate(variants):
            with self.subTest(malformed=i),self.assertRaises(ValueError):
                mo.parse(variant,fixture,names)

    @unittest.skipUnless((ROOT/mo.TEMPLATE/"manifest.json").is_file(),"No module fixtures in this lab")
    def test_payloads(self):
        info=mo.fixtures(ROOT)
        self.assertEqual(len(info["files"]),96)
        self.assertEqual(sum(x["bytes"] for x in info["files"].values()),1255910)
        self.assertTrue(all(k["length"]<=8*1024*1024 for k in info["images"].values()))

    def test_minimal_initramfs(self):
        files={"init":(0o100755,b"script\n"),"dev":(0o40755,b""),"dev/console":(0o20600,b"")}
        encoded=mo.encode(files)
        self.assertEqual(mo.encode(dict(reversed(files.items()))),encoded)
        self.assertTrue(encoded.startswith(b"070701"))
        self.assertEqual(len(encoded)%512,0)
        for bad in ["../p","/tmpfile","sub/../outside"]:
            with self.assertRaises(ValueError):
                mo.encode({bad:(0o100755,b"")})
        if shutil.which("cpio"):
            result=subprocess.run(["cpio","-it"],input=encoded,capture_output=True,check=True)
            self.assertEqual(result.stdout.decode().splitlines(),sorted(files))


if __name__=="__main__":
    unittest.main()
