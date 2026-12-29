#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Small local tests. No guest boot or network required."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from fields import resolve
from surface import Surface, tag, save, amount, read, trial, compare_runtime, digest, load_gz
from learn import ledger, identity, units, summary, check_audit
from stack import forecast
from lines import arcs
from run import validate


class KnownExperiments(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chain=ledger(ROOT)
        cls.s=Surface()
    def test_split(self):
        s=self.s
        self.assertEqual((len(s.ids),len(s.train),len(s.test)),(35,25,10))
        self.assertNotIn("noop",s.ids)
        self.assertFalse(set(s.train)&set(s.test))
        self.assertEqual(len(set(s.ids)),len(s.ids))

    def test_active_design(self):
        s=self.s
        for e in self.chain:
            if e["update"]["role"]!="single":
                continue
            n=e["build"]
            saved=read(ROOT/"models"/n/"plan.json")
            design=s.design(n,saved["budget"])
            self.assertEqual(saved["selected"],design["selected"])
            ind=[s.ids.index(v["case"]) for v in saved["selected"]]
            self.assertTrue(0<len(ind)<=4)
            self.assertTrue(set(ind)<=set(s.train))
            q=[r["remaining_proxy"] for r in saved["selected"]]
            self.assertTrue(all(b<=a for a,b in zip([1]+q,q)))
            self.assertGreaterEqual(np.linalg.eigvalsh(s.prior([n])).min(),-1.e-7)
            t=read(ROOT/"models"/n/"training.json")
            self.assertEqual(t["targets"],[s.ids[i] for i in s.train])
            np.testing.assert_allclose(np.asarray(t["A"])@np.asarray(t["labels"]),
                        [t["cases"][name]["predicted_pp"] for name in s.ids],atol=1e-7)
            r=read(ROOT/"models"/n/"released.json")
            self.assertEqual(r["targets"],s.ids)
            self.assertEqual(r["evaluation"],digest(ROOT/"results"/n/"score.json"))
            self.assertEqual(tag(r),e["update"]["model"])

    def test_reject_duplicate_labels(self):
        with self.assertRaises(ValueError):
            self.s.fit(["mib"],[0,0],[1,1])

    def test_immutable_record(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"f.json"
            save(p,{"q":1})
            save(p,{"q":1})
            with self.assertRaises(ValueError):save(p,{"q":2})
            self.assertEqual(read(p),{"q":1})

    def test_compound(self):
        for row in self.chain:
            if row["update"]["role"]!="composite":
                continue
            key=row["build"]
            f=forecast(self.s,key)
            spec=self.s.actions[key]
            self.assertEqual(f,read(ROOT/"models"/key/"forecast.json"))
            self.assertEqual(tag(f),row["update"]["forecast"])
            self.assertEqual(f["targets"],[])
            for part in spec["candidates"]:
                doc=read(ROOT/"models"/part/"screen.json")
                self.assertEqual(doc["gate"],part in spec["members"])
            status=read(ROOT/"results"/key/"outcomes.json")
            self.assertTrue(status["paired"])
            self.assertGreaterEqual(len(status["trial_ids"]),7)
            self.assertAlmostEqual(np.median(status["all"]["runs"]),status["all"]["change_pp"],places=7)

    def test_holdout_isolation(self):
        s=self.s
        t=read(ROOT/"models/mib/training.json")
        labels=np.full(len(s.ids),np.nan)
        labels[s.train]=t["labels"]
        a=s.fit(["mib"],s.train,labels[s.train],3)
        labels[s.test]=np.linspace(-500,500,len(s.test))
        b=s.fit(["mib"],s.train,labels[s.train],3)
        self.assertEqual(a,b)
        self.assertEqual(a["targets"],t["targets"])

    def test_evidence_mismatch(self):
        actual=copy.deepcopy(self.s.baseline[0])
        actual["checks"]["gitindex"]="different"
        with self.assertRaises(ValueError):
            compare_runtime(self.s.baseline[0],actual)
        with self.assertRaises(ValueError):
            trial(ROOT,"base","mib/m01")
        with self.assertRaises(ValueError):
            trial(ROOT,"base","base/m01","profile")
        with self.assertRaises(ValueError):
            trial(ROOT,"base","mib/probe-base")

    def test_two_cpu(self):
        for e in self.chain:
            key=e["build"]
            path=ROOT/"logs/validation"/key/"trial.json"
            if path.is_file():
                result=check_audit(ROOT,key,e["update"]["role"] in ("transfer","composite"))
                self.assertEqual(result["audit"][1]["verified_pages"],24576)
                self.assertEqual(result["cpus"],2)

    def test_chain_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/"models"
            folder.mkdir()
            path=folder/"ledger.jsonl"
            blob=Path(d)/"proof.txt"
            blob.write_text("a")
            e=dict(build="base",number=0,previous=None,update={"id":42},files={"proof.txt":digest(blob)})
            e["hash"]=tag(e)
            path.write_text(json.dumps(e)+"\n")
            self.assertEqual(ledger(Path(d)),[e])
            blob.write_text("b")
            with self.assertRaises(ValueError):
                ledger(Path(d))
            blob.write_text("a")
            e["update"]["id"]=43
            path.write_text(json.dumps(e)+"\n")
            with self.assertRaises(ValueError):
                ledger(Path(d))

    def test_cross_arch(self):
        for e in self.chain:
            if e["update"]["role"]!="transfer":
                continue
            model=read(ROOT/"models/armstack/forecast.json")
            self.assertEqual(model["teacher"],tag(read(ROOT/"models/stack/released.json")))
            self.assertEqual(digest(ROOT/"patches/stack.patch"),digest(ROOT/"patches/armstack.patch"))
            self.assertEqual(read(ROOT/"builds/armstack/build.json")["arch"],"arm64")
            self.assertEqual(model["targets"],[])
            with self.assertRaises(ValueError):
                compare_runtime(self.s.baseline[0],trial(ROOT,"armbase","armbase/m01"))


class FailureModes(unittest.TestCase):
    def test_ambiguous_trace(self):
        root="long_name_"+"x"*20
        raw={"test":"simple 123\n%s 120\nambig 14\n"%root}
        symbols=[["simple","ok.c",3,10,"t",""],["ambig","x.c",10,3,"t",""],
                 ["ambig","y.c",10,3,"t",""]]
        hits,unknown,locations=resolve(raw,["simple","ambig",root+"a",root+"b"],symbols)
        self.assertEqual(hits["test"]["simple"],123)
        self.assertEqual(unknown["test"][root],120)
        self.assertNotIn(root,locations)
        self.assertNotIn("ambig",locations)
        self.assertEqual(locations["simple"],("ok.c",3))

    def test_bad_run(self):
        for raw in ["LENS READY measure all\n","Kernel panic","BUG: invalid","WARNING: assertion",
                    "LENS READY measure all\nLENS COMPLETE\n"]:
            with self.assertRaises(ValueError):
                validate(raw,["noop"],"measure",Path("/unavailable"))

    def test_counter_format(self):
        with self.assertRaises(ValueError):list(arcs(b"adcg"))
        with self.assertRaises(ValueError):list(arcs(b"adcg*24B"+bytes(8)+bytes(8)))

    def test_wrong_build(self):
        with self.assertRaises(ValueError):
            identity(ROOT,"../base")


if __name__=="__main__":
    unittest.main(verbosity=2)
