# SPDX-License-Identifier: GPL-2.0-only
import sys
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import line_transfer as model
from next_lines import filename,project,verified,compare
from surface import digest,tag,save


class NewEdit(unittest.TestCase):
    def test_forecast_in_journal(self):
        doc=dict(schema=1,build="example",predictions="digest",examples=[])
        row=dict(mode="history",seen=47,build="example",predictions="digest")
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            p=filename("example")
            entry=dict(build="example",files={})
            self.assertIsNone(verified(root,entry,row))
            save(root/p,doc)
            with self.assertRaises(ValueError):
                verified(root,entry,row)
            entry["files"][str(p)]=digest(root/p)
            self.assertEqual(verified(root,entry,row),doc)
            with self.assertRaises(ValueError):
                verified(root,entry,dict(row,predictions="different"))
            with self.assertRaises(ValueError):
                compare(dict(doc,extra=1),row)
            (root/p).write_text("{}")
            with self.assertRaises(ValueError):
                verified(root,entry,row)

    def test_disallow_names_and_self_training(self):
        for key in ("../edit","abc/de","Edit","a","e"*33,"edit\n"):
            with self.assertRaises(ValueError):
                filename(key)
        for entries in ([],[{"build":"test"}]):
            with self.assertRaises(ValueError):
                project(Path("."),entries,"test",None)

    def test_only_older_indexes_supply_labels(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            c=model.Context
            old=c("prev","x86_64","config",{})
            new=c("edit","x86_64","config",{"a.c":"next"})
            archive={"a.c":[5,"prev"]}
            editions=model.Versions(lambda path,h:b"a\nb\n" if not h else b"x\na\nb\n")
            earlier={"weights":[0.0]*len(model.TERMS),"total_comparisons":5}
            before={"prev":{"after":earlier}}
            meta=dict(functions=2,elf="elf",image="boot",modules={})
            save(root/model.POLICY,{"model":"test"})
            for key in ("prev","edit"):
                save(root/"builds"/key/"build.json",meta)
            entry=dict(build="prev",hash="head")
            # No current index is created. An accidental read fails the test.
            def past(directory,row,info):
                self.assertEqual(row,entry)
                return {"symbols":[["foo","a.c",1,57,"g",""],["old","a.c",2,58,"g",""]],
                        "sources":{"a.c":"prev"}}
            current={("","foo"):(58,"g"),("","new"):(22,"g")}
            with (patch("line_panel.review",return_value=before),
                  patch.object(model,"bytes_context",return_value=(archive,{"prev":old,"edit":new},editions)),
                  patch.object(model,"verified_index",side_effect=past) as originally_known,
                  patch.object(model,"from_binary",return_value=(current,0))):
                f=project(root,[entry],"edit",root)
            originally_known.assert_called_once()
            self.assertEqual((f["offered"],f["eligible"]),(1,2))
            self.assertEqual(f["examples"],[dict(module="",name="foo",prior="prev",
                 last=["a.c",1],nearest=["a.c",2],learned=["a.c",2])])
            self.assertEqual(f["previous"],tag(earlier))
            self.assertEqual(f["prior"],entry["hash"])


if __name__=="__main__":
    unittest.main()
