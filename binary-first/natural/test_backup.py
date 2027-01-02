"""Offline model-archive acceptance tests. No network access or large files required."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from backup import pack,restore
import model
from shared import filehash,sha


class PinnedArchive(TestCase):
    def test_real_inventory(self):
        self.assertEqual(filehash(pack.HERE/"manifest.json"),
                         "838abc7b1e8fc5d2c0b0c7ca14c229cf4f6228290d0c5c32450171b53583f844")
        data = json.loads((pack.HERE/"manifest.json").read_bytes())
        self.assertEqual(data["repository"],pack.REPO)
        self.assertEqual(data["branch"],pack.BRANCH)
        self.assertEqual(set(data["files"]),set(restore.NAMES))
        ids = set()
        for name,info in data["files"].items():
            title,url,digest,license_name = pack.SOURCES[name]
            self.assertEqual([info[n] for n in ("title","source","sha256","license")],
                             [title,url,digest,license_name])
            if name in model.FILES:
                self.assertEqual((url,digest),model.FILES[name])
            self.assertGreater((pack.HERE/license_name).stat().st_size,1024)
            self.assertEqual(info["size"],sum(q["size"] for q in info["chunks"]))
            for i,item in enumerate(info["chunks"]):
                self.assertEqual(item["name"],f"objects/{name}.{i:03}.part")
                self.assertEqual(item["size"],min(pack.BLOCK,info["size"]-pack.BLOCK*i))
                self.assertEqual(len(bytes.fromhex(item["sha256"])),32)
                ids.add(item["sha256"])
        self.assertEqual(len(ids),124)
        self.assertEqual(sum(r["size"] for r in data["files"].values()),8202741188)


class RestoreExamples(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.target = self.root/"restored"
        self.name = "q9.gguf"
        self.dest = self.target/self.name
        self.pieces = (b"first piece"*32,bytes(range(256))*2,b"final bytes")
        self.whole = b"".join(self.pieces)
        self.items = [dict(name=f"objects/{self.name}.{i:03}.part",sha256=sha(b),size=len(b))
                      for i,b in enumerate(self.pieces)]
        self.info = dict(size=len(self.whole),sha256=sha(self.whole),chunks=self.items)
        (self.root/"objects").mkdir()
        for chunk,data in zip(self.items,self.pieces,strict=True):
            (self.root/chunk["name"]).write_bytes(data)

    def perform(self):
        with redirect_stdout(StringIO()):
            restore.restore(self.root,self.name,self.info,self.target)

    def test_restore_then_verify_without_overwrite(self):
        self.perform()
        self.assertEqual(self.dest.read_bytes(),self.whole)
        self.assertEqual(self.dest.stat().st_mode&0o077,0)
        identity = self.dest.stat().st_ino
        self.perform()
        self.assertEqual(self.dest.stat().st_ino,identity)
        self.dest.write_bytes(b"unrelated file")
        self.assertRaises(ValueError,self.perform)
        self.assertEqual(self.dest.read_bytes(),b"unrelated file")

    def test_missing_piece(self):
        (self.root/self.items[-1]["name"]).unlink()
        self.assertRaises(FileNotFoundError,self.perform)
        self.assertEqual(list(self.target.iterdir()),[])

    def test_damaged_piece(self):
        (self.root/self.items[1]["name"]).write_bytes(self.pieces[1][::-1])
        self.assertRaisesRegex(ValueError,"bad piece",self.perform)
        self.assertEqual(list(self.target.iterdir()),[])

    def test_assembly_hash(self):
        self.info["chunks"].reverse()
        self.assertRaisesRegex(ValueError,"overall digest",self.perform)
        self.assertEqual(list(self.target.iterdir()),[])

    def test_readback(self):
        for data in (b"",self.whole[:-1],self.whole+b"x",self.whole[::-1]):
            with self.subTest(size=len(data)):
                self.assertRaises(ValueError,restore.verify,BytesIO(data),self.info)

    def test_pointer_only_and_materialization(self):
        chunk = self.items[1]
        path = self.root/chunk["name"]
        path.write_bytes(restore.pointer(chunk))
        with patch.object(restore.subprocess,"check_output",return_value=self.pieces[1]) as git:
            self.assertIsNone(restore.fetch_piece(self.root,chunk,True))
            git.assert_not_called()
            self.perform()
            git.assert_called_once()
            self.assertEqual(git.call_args.kwargs["input"],restore.pointer(chunk))
        self.assertEqual(self.dest.read_bytes(),self.whole)
        path.write_bytes(b"unrecognized pointer\n")
        self.assertRaises(ValueError,restore.fetch_piece,self.root,chunk,True)

    def test_reject_damaged_materialization(self):
        chunk = self.items[1]
        (self.root/chunk["name"]).write_bytes(restore.pointer(chunk))
        with patch.object(restore.subprocess,"check_output",return_value=b"broken"):
            self.assertRaisesRegex(ValueError,"bad piece",self.perform)
            self.assertFalse(self.dest.exists())
