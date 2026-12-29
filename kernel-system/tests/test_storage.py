#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Recheck the filesystem readback and reject incomplete guest evidence."""
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import storage
import volumes
from surface import read


class StorageTests(unittest.TestCase):
    def test_runtime_checksum_requirement(self):
        key="broadbase"
        if not (ROOT/"builds"/key/"build.json").exists():
            self.skipTest("no wide build")
        meta=read(ROOT/"builds"/key/"build.json")
        rows=storage.driver_order(ROOT,key,meta,volumes.TARGETS["f2fs"])
        self.assertEqual(rows[0]["name"],"crc32_generic")
        self.assertEqual(rows[-1]["name"],"f2fs")
        self.assertEqual(sum(d["name"]=="crc32_generic" for d in rows),1)
        if (ROOT/"results/storage/broadbase/f2fs.json").exists():
            storage.mount_evidence(ROOT)

    def test_matching(self):
        path="fs/xfs/xfs.ko"
        common="0123456789"*3
        def sym(name,source,driver=""):
            return [name,source,11,300,"g",driver]
        items=[sym("built","fs/ext4/file.c"),sym("a","fs/xfs/a.c",path),
               sym(common+"1","fs/xfs/b.c",path),sym(common+"2","fs/c.c"),
               sym("a","fs/foo/a.c","unloaded.ko")]
        self.assertEqual(set(storage.resolve(items,"xfs",[{"path":path}])),{"a"})
        self.assertEqual(set(storage.resolve(items,"ext4",[])),{"built"})
        self.assertEqual(storage.resolve(items,"xfs",[]),{})

    def test_dependencies(self):
        text=" [    1]  depends=a,b,c\n [    3]   name=xfs\n"
        self.assertEqual(storage.single(text,"name"),"xfs")
        self.assertEqual(storage.single(text,"depends"),"a,b,c")
        for item in ["",text+text]:
            with self.assertRaises(ValueError):
                storage.single(item,"depends")

    @unittest.skipUnless((ROOT/"results/storage/base/ext4.json").is_file(),"No reference storage trial")
    def test_reference(self):
        doc=storage.record("base")["ext4"]
        self.assertTrue(doc["writable"])
        self.assertEqual(doc["wal"],"5715811")
        self.assertEqual(doc["files"],346)
        self.assertEqual(doc["functions"],len(doc["traces"]))
        self.assertEqual(doc["calls"],sum(s["calls"] for s in doc["traces"].values()))
        raw=(ROOT/"logs/storage/base/ext4/serial.txt").read_text()
        t=read(ROOT/"logs/base/m01/trial.json")["checks"]
        files,sums=volumes.corpus(ROOT)
        names={n:{k:x for k,x in r.items() if k!="calls"} for n,r in doc["traces"].items()}
        def parse(data):
            storage.parse(data,"ext4",[],names,t,sums,len(files))
        parse(raw)
        for marker in ("STORAGE_FILES","STORAGE_REMOUNT","STORAGE_WAL","STORAGE_STORED",
                       "CHECK sqlread","STORAGE_COMPLETE","STORAGE_HIT"):
            with self.subTest(missing=marker),self.assertRaises(ValueError):
                parse(raw.replace(marker,"hidden"))
        with self.assertRaises(ValueError):
            parse(raw+"STORAGE_HIT unknown 42\n")

    def test_compressed_volume(self):
        names={"test":dict(name="test",path="fs/erofs/data.c",line=99,module="fs/erofs/erofs.ko")}
        logs=["STORAGE_BEGIN erofs 6.12.123","STORAGE_LOAD erofs",
              "STORAGE_FILES 1 "+storage.sha(b"h"),"STORAGE_TREE abc","STORAGE_REMOUNT erofs",
              "STORAGE_HIT test 9","STORAGE_UNLOAD erofs","STORAGE_COMPLETE erofs"]
        parse=lambda rows:storage.parse("\n".join(rows),"erofs",[dict(name="erofs")],names,dict(gitindex="abc"),b"h",1)
        doc=parse(logs)
        self.assertFalse(doc["writable"])
        self.assertFalse(doc["wal"])
        self.assertEqual(doc["calls"],9)
        for index in range(len(logs)):
            with self.assertRaises(ValueError):
                parse(logs[:index]+logs[index+1:])


if __name__=="__main__":
    unittest.main()
