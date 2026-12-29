# SPDX-License-Identifier: GPL-2.0-only
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import pathbook
from surface import read,save,tag,digest,load_gz
from provenance import write_gz


class RestoreHistory(unittest.TestCase):
    def history(self,root):
        rows=[]
        foo=["foo","fs.c",5,12,"g",""]
        bar=["bar","mm.c",70,8,"l","demo.ko"]
        absent=["bar",None,0,8,"l","demo.ko"]
        shift=["foo","moved.c",23,22,"g",""]
        new=["added","new.c",4,45,"g",""]
        for i,labels in enumerate(([foo,bar],[foo,absent,bar],[shift,bar,new],[shift,bar],[foo,bar,new])):
            key="v"+str(i)
            table={"symbols":labels}
            index=tag(table)
            meta=dict(config="c"+str(i%2),image="kernel"+key,functions=len(labels),
                      changed=["moved.c"],arch="arm64" if i==2 else "x86_64",index_hash=index)
            save(root/"builds"/key/"build.json",meta)
            write_gz(root/"builds"/key/"index.json.gz",table)
            rows.append(dict(build=key,hash=key,previous=rows[-1]["hash"] if rows else None,
                             update=dict(index=index,image=meta["image"])))
        return rows

    def test_exact_repeat_and_only_last_predicted(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            rows=self.history(root)
            ref=pathbook.learn(rows,root,quiet=True)
            for n in range(1,len(rows)+1):
                with patch("pathbook.predict",wraps=pathbook.predict) as predict:
                    got=pathbook.learn(rows[:n],root,quiet=True,incremental=True)
                    self.assertEqual(got,ref[:n])
                    item=ref[n-1]
                    self.assertEqual(predict.call_count,item["rows"]-item["duplicate_records"])
            with self.assertRaises(ValueError):
                pathbook.learn(rows,root,incremental=True,check=True)
            self.assertEqual(pathbook.learn(rows,root,quiet=True,check=True),ref)

    def test_prevent_self_confirming_labels(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            rows=self.history(root)
            pathbook.learn(rows,root,quiet=True)
            target=root/"models/locations/v0.json.gz"
            bad=load_gz(target)
            bad["changed"][0][-1]="unregistered.c"
            write_gz(target,bad)
            report=root/"analysis/locations/v0.json"
            summary=read(report)
            summary.update(model_delta=tag(bad),model_file=digest(target))
            import json
            report.write_text(json.dumps(summary))
            with self.assertRaisesRegex(ValueError,"different previous location label"):
                pathbook.learn(rows,root,quiet=True,incremental=True)

    def test_missing_retraction(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            rows=self.history(root)
            pathbook.learn(rows,root,quiet=True)
            target=root/"models/locations/v1.json.gz"
            bad=load_gz(target)
            self.assertEqual(bad["removed"],[["demo.ko","bar"]])
            bad["removed"]=[]
            write_gz(target,bad)
            with self.assertRaisesRegex(ValueError,"different previous location update"):
                pathbook.learn(rows,root,quiet=True,incremental=True)


if __name__=="__main__":
    unittest.main()
