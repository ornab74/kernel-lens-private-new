# SPDX-License-Identifier: GPL-2.0-only
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import localizer as rank
from rank_state import collect,restore,apply
from surface import tag


class MiniInputs:
    def __init__(self):
        self.versions={}
        self.inverted={"fill":{"fs/file.c":(11,9),"mm/file.c":(2,4)}}

    def prepare(self,key,meta,table):
        self.active=self.direct=set(meta["paths"])
        self.versions.update(meta["paths"])
        return tag(meta["paths"])


class ResumeRanker(unittest.TestCase):
    def setUp(self):
        self.live=rank.History()
        self.index=MiniInputs()
        self.seen=rank.History()
        self.catalog={}
        self.symbol=["fill","fs/file.c",9,41,"l","dir/file.ko"]
        self.meta=dict(config="x",changed=[],paths={"fs/file.c":tag("a"),"mm/file.c":tag("b")})
        self.table=dict(symbols=[self.symbol])
        self.row=dict(build="early",hash=tag("entry 1"))
        self.doc=apply(self.live,self.index,self.catalog,self.row,self.table,self.meta)[0]
        self.changes=collect(self.live,self.seen,self.index.versions,self.catalog)

    def test_state_and_unseen_partition(self):
        fresh=rank.History()
        catalog={}
        restore(fresh,catalog,self.doc,self.changes)
        self.assertEqual(vars(fresh),vars(self.live))
        self.assertEqual(catalog,self.catalog)
        changed=deepcopy(self.table)
        changed["symbols"].append(["other","fs/new.c",2,21,"l","other.ko"])
        for path in ({"mm/file.c":tag("b")},{"fs/file.c":tag("next")},self.meta["paths"]):
            meta=dict(self.meta,paths=path)
            item=dict(build="late",hash=tag("entry 2"))
            snapshot=deepcopy(fresh)
            left=apply(snapshot,MiniInputs(),catalog,item,changed,meta)
            right=apply(deepcopy(self.live),deepcopy(self.index),self.catalog,item,changed,meta)
            self.assertEqual(left,right)
            self.assertEqual(left[0]["scores"]["new"]["tested"],1)

    def test_empty_delta_after_duplicate(self):
        second=apply(self.live,self.index,self.catalog,self.row,self.table,self.meta)[0]
        captured=collect(self.live,self.seen,self.index.versions,self.catalog)
        self.assertEqual(captured,dict(files=[],versions={},identities=[],observations=[]))
        fresh=rank.History()
        catalog={}
        restore(fresh,catalog,self.doc,self.changes)
        restore(fresh,catalog,second,captured)
        self.assertEqual(vars(fresh),vars(self.live))
        with self.assertRaises(ValueError):
            restore(fresh,catalog,self.doc,self.changes)

    def test_reject_duplicate_or_dropped_observations(self):
        for field in ("identities","observations","files"):
            changed=deepcopy(self.changes)
            changed[field]*=2
            with self.subTest(field=field),self.assertRaises(ValueError):
                restore(rank.History(),{},self.doc,changed)
        with self.assertRaises(ValueError):
            restore(rank.History(),{},self.doc,dict(self.changes,observations=[]))

    def test_reject_changed_counts(self):
        with self.assertRaises(ValueError):
            restore(rank.History(),{},dict(self.doc,weights_after=[1]),self.changes)
        with self.assertRaises(ValueError):
            restore(rank.History(),{},self.doc,dict(self.changes,versions={"fs/file.c":"short"}))

    def test_previous_versions_never_activate_old_file(self):
        fresh=rank.History()
        catalog={}
        restore(fresh,catalog,self.doc,self.changes)
        current=MiniInputs()
        apply(fresh,current,catalog,self.row,self.table,dict(self.meta,paths={"mm/file.c":tag("b")}))
        candidates,n=rank.choices(current,("dir/file.ko","fill"),41,"l")
        self.assertEqual(n,1)
        self.assertEqual(candidates[0][0],"mm/file.c")
        self.assertNotIn("fs/file.c",current.versions)


if __name__=="__main__":
    unittest.main()
