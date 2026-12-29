#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Unit controls for isolated CPU measurements and independent forecast replay."""
import contextlib
import io
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import native_pages as bench
import zramdata as data
from surface import read,tag


def evidence(start=0):
    return [[i,(i+2*start)%4,4,1,13,80,60,72,90] for i in range(bench.COUNT)]


def pack(rows):
    return "\n".join(" ".join(map(str,row)) for row in rows).encode()


def input_pages():
    return (13).to_bytes(8,"little")*(data.PAGE//8)+bytes([23])+bytes(data.PAGE-1)


class NativeMeasurements(unittest.TestCase):
    def test_two_layouts(self):
        rows=[]
        for start in (0,1):
            raw=pack(evidence(start))
            rows.extend(bench.validate(raw,input_pages(),start))
            with self.assertRaises(ValueError):
                bench.validate(raw,input_pages(),1-start)
        out=bench.stats(rows,2)
        self.assertEqual(out["cost_pct"],-25.)
        self.assertEqual(out["absolute_control_pct"],25.)
        self.assertEqual(out["saved_ns_page"],2.5)
        self.assertEqual(out["faster"],2*bench.COUNT)
        self.assertEqual(out["layout_pct"],[-25.,-25.])

    def test_bad_timing_and_readbacks(self):
        # Iteration, schedule, repetitions, number and sum of uniform pages,
        # then four per-round CPU durations.
        for field,bad in enumerate((4,3,5,2,14,0,-1,0,0)):
            with self.subTest(field=field):
                x=evidence()
                x[0][field]=bad
                with self.assertRaises(ValueError):
                    bench.validate(pack(x),input_pages(),0)
        x=evidence()
        x[0][2]=8
        for rows in (x,x[1:],x[:-1],x+x,[x[0][:-1]]):
            with self.assertRaises(ValueError):
                bench.validate(pack(rows),input_pages(),0)

    def test_no_reused_label(self):
        model=dict(features=bench.FEATURES,names=["A"],weights=[1,2,3])
        with self.assertRaisesRegex(ValueError,"overlapping"):
            bench.predict(model,{},["A"])
        with self.assertRaises(ValueError):
            bench.fit({"A":{"saved_ns_page":3.}},
                      {"A":{"pages":2,"entered":1,"saved_steps":4}},["A"])

    def test_aggregate_by_matched_iteration(self):
        rows={"a":[[100,50,95,95]]*(2*bench.COUNT),"b":[[900,950,900,900]]*(2*bench.COUNT)}
        out=bench.summary(["a","b"],rows,{"a":{"pages":2},"b":{"pages":18}})
        self.assertEqual(out["cost_pct"],0)
        self.assertEqual(out["pages"],20)
        with self.assertRaises(ValueError):
            bench.stats(rows["a"][:-1],2)

    def test_stored_measurements(self):
        conditions=[v for v in (False,True) if (ROOT/bench.name(bench.RESULT,v)).exists()]
        if not conditions:
            self.skipTest("no native capture")
        for busy in conditions:
            with self.subTest(busy=busy),contextlib.redirect_stdout(io.StringIO()):
                doc=bench.study(root=ROOT,busy=busy)
                lock=read(ROOT/bench.name(bench.LOCK,busy))
                after=read(ROOT/bench.name(bench.FINAL,busy))
                self.assertEqual(set(lock["fit"]["names"]),set(data.PROBES))
                self.assertEqual(set(doc["inputs"]["real"]),set(data.REAL))
                self.assertFalse(set(data.REAL)&set(lock["fit"]["names"]))
                self.assertEqual(set(lock["predicted_ns_page"]),set(bench.HOLDOUT))
                self.assertEqual(after["labels"],tag(doc))
                self.assertEqual(set(after["fit"]["names"]),set(data.JOBS))


if __name__=="__main__":
    unittest.main()
