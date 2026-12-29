# SPDX-License-Identifier: GPL-2.0-only
"""The local hash cache must never collapse two distinct module files."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import learn


class LedgerIdentity(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        (self.root/"models").mkdir()
        self.a=self.root/"a.ko"
        self.a.write_bytes(b"model test")
        self.b=self.root/"b.ko"
        self.b.hardlink_to(self.a)
        self.c=self.root/"c.ko"
        self.c.write_bytes(self.a.read_bytes())
        self.paths={q.name:learn.digest(q) for q in (self.a,self.b,self.c)}
        self.record()

    def record(self):
        item=dict(previous=None,number=0,build="base",files=self.paths)
        item["hash"]=learn.tag(item)
        (self.root/"models/ledger.jsonl").write_text(json.dumps(item)+"\n")

    def test_reuse_only_same_object_in_one_pass(self):
        with patch.object(learn,"digest",wraps=learn.digest) as observed:
            learn.ledger(self.root)
            self.assertEqual(observed.call_count,2)
            learn.ledger(self.root)
            self.assertEqual(observed.call_count,4)
        self.b.write_bytes(b"model tesx")
        with self.assertRaisesRegex(ValueError,"altered"):
            learn.ledger(self.root)

    def test_wrong_expectation_for_second_reference(self):
        self.paths["b.ko"]="0"*64
        self.record()
        with self.assertRaisesRegex(ValueError,"altered evidence b.ko"):
            learn.ledger(self.root)

    def test_change_during_digest(self):
        before=learn.digest
        def changing(p):
            value=before(p)
            if p==self.a:
                p.write_bytes(b"unexpected different length")
            return value
        with patch.object(learn,"digest",side_effect=changing):
            with self.assertRaisesRegex(ValueError,"changed while reading"):
                learn.ledger(self.root)


if __name__=="__main__":
    unittest.main()
