#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Controls for the transfer from raw writes to mounted applications."""
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import zdrive as drive
import zramdata as data
from surface import read,tag


def trial(t,key):
    earlier=key==drive.CONTROL
    return dict(trial=t,build=key,checks={"tree":"checked"},modules={"zram":key},
                cases={n:dict(kernel=100 if earlier else 98,user=1000) for n in drive.ORDER},
                accounting={n:dict(delta_sectors=8) for n in drive.JOBS})


class MountedTests(unittest.TestCase):
    def test_skipped_zero_and_changed_pages(self):
        zero=bytes(data.PAGE)
        other=b"\x13"*data.PAGE
        fields=drive.effects(dict(volume=zero+other+zero,catalog=other*2,pruned=other+zero))
        self.assertEqual([fields[k]["pages"] for k in drive.SCORED],[3,1,2,1])
        self.assertEqual(fields["zb_sparse"]["same"],1)
        self.assertEqual(fields["zd_sql"]["same"],1)
        with self.assertRaises(ValueError):
            drive.effects(dict(volume=zero+other,catalog=other,pruned=zero*2))
        with self.assertRaises(ValueError):
            drive.effects(dict(volume=zero+other+b"a",catalog=other,pruned=zero))

    def test_forecast_overlap(self):
        model={"features":drive.study.FEATURES,"order":["za_disk"],"coefficients":[1,2,3]}
        with self.assertRaisesRegex(ValueError,"overlapping"):
            drive.forecast({},model,{})

    def test_shared_control_and_abstention(self):
        pairs=[(trial("a"+str(i),drive.CONTROL),trial("b"+str(i),drive.KEY)) for i in range(drive.PAIRS)]
        repeats=[trial("r"+str(i),drive.CONTROL) for i in range(drive.PAIRS)]
        lock=dict(forecasts={"zero":dict.fromkeys(drive.SCORED,0.)})
        result=drive.score(pairs,repeats,lock,{})
        self.assertEqual(result["mae_pp"]["zero"],2.)
        self.assertEqual(result["groups"]["all"]["kernel"]["lower"],drive.PAIRS)
        self.assertEqual(result["groups"]["all"]["control"]["kernel"]["change_pp"],0.)
        self.assertNotIn("ze_pack",drive.SCORED)
        self.assertIn("ze_pack",result["cases"])
        repeats[0]=pairs[0][0]
        with self.assertRaisesRegex(ValueError,"repeat control"):
            drive.score(pairs,repeats,lock,{})
        with self.assertRaises(ValueError):
            drive.describe(pairs,["noop"])

    def test_application_evidence(self):
        if not (ROOT/drive.RESULT).is_file():
            self.skipTest("application data not collected")
        doc=read(ROOT/drive.RESULT)
        plan=read(ROOT/drive.PROTOCOL)
        pred=read(ROOT/drive.LOCK)
        self.assertEqual(pred["protocol"],tag(plan))
        self.assertEqual(doc["prediction"],tag(pred))
        self.assertEqual(doc["pairs"],drive.PAIRS)
        self.assertEqual(len(doc["repeats"]),drive.PAIRS)
        self.assertEqual(set(pred["forecasts"]["updated"]),set(drive.SCORED))
        self.assertEqual(set(read(ROOT/drive.FINAL)["order"]),set(data.JOBS)|set(drive.SCORED))
        self.assertTrue(set(doc["repeats"]).isdisjoint(t for pair in doc["trials"] for t in pair))
        original=ROOT/drive.LOG/"original"
        text=(original/"serial.txt").read_text()
        args=("measure",plan,read(ROOT/data.MANIFEST),{})
        drive.parse(original,*args)
        with TemporaryDirectory() as tmp:
            test=Path(tmp)
            (test/"counters.csv").write_bytes((original/"counters.csv").read_bytes())
            for missing in ("ZD_SAME ","ZD_SQL ","ZD_TREE ","ZD_IO ","ZD_DROP ","LENS COMPLETE"):
                with self.subTest(marker=missing):
                    (test/"serial.txt").write_text(text.replace(missing,"invalid ",1))
                    with self.assertRaises(ValueError):
                        drive.parse(test,*args)


if __name__=="__main__":
    unittest.main()
