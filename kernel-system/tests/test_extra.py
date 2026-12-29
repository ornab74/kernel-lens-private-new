#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Properties of transfer, coverage and new-build selection."""
from pathlib import Path
import json
import sys
import struct
import unittest
import numpy as np
from unittest.mock import patch
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from memory import coefficients, History
from learn import ledger
from surface import read, load_gz
from feedback import derive
from lines import arcs
from summarize import distribution
from run import cases
from library import release_index
from policy import selection
from deviceuser import devices
from provenance import digest


class AdditionalTests(unittest.TestCase):
    def test_no_matching_prior(self):
        w,covered,remaining=coefficients({"a":3.},[{"b":1.},{"c":2.}])
        np.testing.assert_allclose(w,[0.,0.])
        self.assertEqual((covered,remaining),(0.,1.))

    def test_overlapping_donors(self):
        w,covered,r=coefficients({"a":1.,"b":2.},[{"a":1.},{"a":1.},{"b":2.}])
        self.assertAlmostEqual(w[0],w[1],places=8)
        self.assertLess(w[0]+w[1],1.001)
        self.assertGreater(w[2],.98)
        self.assertEqual(covered,1.0)
        self.assertLess(r,.02)

    def test_memory_in_revision_order(self):
        state=History()
        if not (ROOT/"builds/stack/build.json").is_file():
            self.skipTest("no combination yet")
        original=state.predict("stack")
        self.assertFalse(any(d["build"]=="stack" for d in original["history"]))
        if state.s.actions["stack"]["members"]==["mib","digits","smaps"]:
            self.assertEqual({a["build"] for a in original["history"] if a["coefficient"]>.0001},
                             {"mib","digits","smaps"})
        self.assertEqual(len(original["targets"]),25)
        self.assertEqual(set(original["targets"]),{r["id"] for r in cases() if r["split"]=="train"})
        for entry in state.prior:
            p=ROOT/"models"/entry["build"]/"history.json"
            if p.exists():
                locked=state.check(entry["build"])
                self.assertLessEqual(locked["start"],entry["number"])
                self.assertEqual(entry["update"]["history"],__import__("surface").tag(locked))

    def test_early_jobs_disjoint(self):
        if not (ROOT/"results/probe-costs.csv").exists():
            self.skipTest("report not built")
        import csv
        with (ROOT/"results/probe-costs.csv").open() as f:
            for row in csv.DictReader(f):
                self.assertTrue(0<float(row["fraction_pct"])<100)
                names=row["selected"].split()
                self.assertTrue(0<len(set(names))==int(row["jobs"])<=4)
                self.assertTrue(set(names)<={j["id"] for j in cases() if j["split"]=="train"})

    def test_coverage_reader(self):
        header=b"adcg*24B"+bytes(8)
        block=struct.pack("<2I2Q",0x01A10000,16,0,10007)
        self.assertEqual(list(arcs(header+block)),[0,10007])
        for sample in [b"x"+header[1:],header+block[:-1],header+struct.pack("<2I",123,0)]:
            with self.assertRaises(ValueError):
                list(arcs(sample))

    def test_feedback_must_be_real(self):
        a={"files":{"a.gcda":{"feedback":"known"}},"active":1}
        row=dict(object="a.o",input="known",arcs=30,functions=7,status="applied")
        self.assertEqual(derive([row],a)["confirmed_arcs"],30)
        for delta in ({"arcs":0},{"functions":0},{"input":"x"},{"status":"fallback"}):
            with self.assertRaises(ValueError):
                derive([dict(row,**delta)],a)

    def test_library_table(self):
        p=ROOT/"config/library.json.gz"
        if not p.exists():
            self.skipTest("no local source archive")
        record=load_gz(p)
        index=release_index()
        self.assertEqual(set(index),set(record["files"])|set(record["links"]))
        self.assertTrue(all(record["offsets"][i]<record["offsets"][i+1]
                            for i in range(len(record["offsets"])-1)))
        for name,(start,length,sha) in record["files"].items():
            self.assertEqual(index[name],[length,sha])
            self.assertLessEqual(start+length,record["meta"]["raw_size"])

    def test_weighted_contributions(self):
        jobs={r["id"]:r for r in cases()}
        for e in ledger(ROOT):
            if e["update"]["role"] not in ("composite","transfer"):
                continue
            key=e["build"]
            d=read(ROOT/"results"/key/"outcomes.json")
            r=distribution(key,jobs,d)
            a,b,all_jobs=r[-3:]
            self.assertEqual(a["workloads"]+b["workloads"],35)
            self.assertAlmostEqual(a["mean_contribution_pp"]+b["mean_contribution_pp"],
                                   all_jobs["mean_contribution_pp"],places=6)

    def test_isolated_devices(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            f=root/"usb.raw"
            f.write_bytes(b"FAT32 test descriptor")
            cmd=["qemu","-nic","none","-append","console=ttyS0"]
            devices(cmd,root,{"usb.raw":digest(f)},True)
            peers=[cmd[i+1] for i,s in enumerate(cmd) if s=="-netdev"]
            self.assertEqual(peers,["hubport,id=left,hubid=0","hubport,id=right,hubid=0"])
            self.assertEqual(len([s for s in cmd if "snapshot=on" in s]),3)
            self.assertIn("lens_include_boot",cmd[cmd.index("-append")+1])

    def test_locality_excludes_unseen_code(self):
        path=ROOT/"models/locality/plan-compiler.json"
        if not path.exists():
            self.skipTest("compiler study not yet run")
        plan=selection()
        self.assertEqual(plan,read(path))
        self.assertEqual(len(plan["training"]),25)
        self.assertLessEqual(len(plan["units"]),plan["policy"]["limit"])
        for row in plan["units"].values():
            self.assertGreaterEqual(row["jobs"],plan["policy"]["minimum_training_jobs"])
            self.assertGreaterEqual(row["training_calls"],plan["policy"]["minimum_calls"])


if __name__=="__main__":
    unittest.main(verbosity=2)
