#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Integrity and coverage of generated module source records."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import linked_inputs as links
from surface import read,tag,digest


class LinkedInputTests(unittest.TestCase):
    def test_exact_declaration(self):
        obj="lib/example/lookup.o"
        src="lib/example/lookup.c"
        command="source_"+obj+" := "+src
        self.assertEqual(links.declaration(command,obj),src)
        for row in ("",command+"\n"+command,command+".old",command.replace(src,"../"+src),
                    command.replace(src,"/"+src),command.replace(src,"lib/example/alias.c"),
                    command.replace(obj,"lib/example/new.o")):
            with self.subTest(row=row),self.assertRaises(ValueError):
                links.declaration(row,obj)

    def test_saved_artifact(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            file=root/"demo.c"
            file.write_text("int demo;\n")
            saved=links.keep(root,file)
            self.assertEqual(links.stored(root,saved,".c"),root/saved)
            self.assertEqual(Path(saved).stem,digest(file))
            with self.assertRaises(ValueError):
                links.stored(root,saved,".o")
            (root/saved).write_text("int changed;\n")
            with self.assertRaises(ValueError):
                links.stored(root,saved,".c")

    def test_supplemental_primary_inputs(self):
        present=[k for k in links.KEYS if (ROOT/links.record(k)).is_file()]
        if not present:
            self.skipTest("no generated components captured")
        snapshots=[]
        for k in present:
            with self.subTest(build=k):
                doc=read(ROOT/links.record(k))
                self.assertEqual(doc["count"],len(read(ROOT/"builds"/k/"build.json")["modules"]))
                self.assertEqual(len(doc["generated"]),len(doc["inputs"]))
                self.assertIn("@build/lib/raid6/tables.c",doc["inputs"])
                for o,v in doc["generated"].items():
                    name=links.declaration(links.stored(ROOT,v["command"],".cmd").read_text(),o)
                    self.assertEqual(v["source"],doc["inputs"]["@build/"+name])
                    self.assertTrue(links.stored(ROOT,v["source"],Path(name).suffix).stat().st_size)
                    self.assertTrue(links.stored(ROOT,v["output"],".o").stat().st_size)
                if k in links.WIDE:
                    snapshots.append((tag(doc["inputs"]),doc["resolved"]))
        self.assertLessEqual(len(set(snapshots)),1)

    def test_later_record_preserves_arm_pilot(self):
        self.assertEqual(links.wide_keys("armstack"),[])
        self.assertEqual(links.wide_keys("broadbase"),["armstack","broadbase"])
        for k in ("broadopt","zpages","broadstack"):
            self.assertEqual(links.wide_keys(k),[k])


if __name__=="__main__":
    unittest.main()
