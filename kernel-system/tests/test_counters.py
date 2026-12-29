#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Regression checks for the aggregate guest and standalone native study."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import counter_code as cc
import counter_fit as fit
import counter_rows as cr
import report_samples as samples


class Counters(unittest.TestCase):
    def test_stage_boundaries(self):
        checks={j:"pass" for v in samples.STAGES.values() for j in v}
        checks.update(prepare="ok",invariants="schema")
        lines=["LENS BOOT 6.12.123 0","CHECK prepare ok","CHECK invariants schema"]
        for stage,jobs in samples.STAGES.items():
            lines.extend("CHECK "+job+" pass" for job in jobs)
            lines.append("SAMPLE "+stage)
            for path in samples.FILES:
                lines.extend(["COUNTERS "+path,"test 7","END_COUNTERS "+path])
        lines.append("SAMPLES_COMPLETE")
        text="\r\n".join(lines)
        self.assertEqual(set(samples.parse(text,checks)),set(samples.STAGES))
        for bad in (text.replace("prepare ok","prepare missing"),
                    text.replace("SAMPLE sqlite","SAMPLE files"),text+"\nSAMPLE network",
                    text.replace("CHECK disk pass","CHECK disk fail"),
                    text.replace("END_COUNTERS stat","END_COUNTERS incomplete"),
                    text+"\nWARNING: example",text[:-4]):
            with self.assertRaises(ValueError):
                samples.parse(bad,checks)

    def test_target_subset(self):
        lines=["Ip: Forwarding DefaultTTL Other","Ip: 2 64 1",
               "Icmp: Skip","Icmp: 999","Tcp: ActiveOpens MaxConn","Tcp: 12 -1",
               "Udp: In","Udp: 34","UdpLite: In","UdpLite: 56"]
        rows=cr.network("net/snmp",lines)
        self.assertEqual([r[0] for r in rows],[1,12,34,56])
        for bad in (lines[:-1],lines+lines[-2:],lines[:-1]+["Tcp: 56"],
                    lines[:-1]+["UdpLite: -1"],lines[:-1]+["UdpLite: 1 2"]):
            with self.assertRaises(ValueError):
                cr.network("net/snmp",bad)

    def test_format(self):
        valid=[(1,0," "),(10,0," "),(3,8,"Bytes: "),(2**64-1,0,"")]
        raw,output=cr.pack(valid)
        self.assertEqual(len(raw),4*48)
        self.assertEqual(output,b" 1 10Bytes:        318446744073709551615")
        info=cr.describe(valid)
        self.assertEqual((info["fast"],info["small"],info["padded"]),(1,2,1))
        for case in ([],[(2**64,0," ")],[(1,25," ")],[(0,0,"\0")],[(3,1," "*36)]):
            with self.assertRaises(ValueError):
                cr.pack(case)
        for raw in ("00","+2","-2","1.5",str(2**64)):
            with self.assertRaises(ValueError):
                cr.unsigned(raw)

    def test_reads_real_rows_if_present(self):
        if not (cr.ROOT/samples.LOG/"base/receipt.json").exists():
            self.skipTest("Guest not captured")
        groups=samples.collect("base")
        for data in groups.values():
            rows=cr.records(data,cr.source())
            self.assertGreater(len(rows["memory"]),20)
            self.assertEqual(len(rows["stat"]),31)
            self.assertEqual(cr.describe(rows["memory"])["fast"],0)
            self.assertTrue(all(w==8 for _,w,_ in rows["memory"]))

    def test_design_and_splits(self):
        split=[cr.split("/".join([cfg,s,f])) for cfg in cr.BUILD for s in cr.STAGES for f in cr.NAMES]
        self.assertEqual((split.count("train"),split.count("reserved")),(12,28))
        self.assertEqual(cr.split("broadbase/initial/vmstat"),"reserved")
        self.assertEqual(cr.split("base/network/snmp"),"reserved")
        self.assertEqual(cr.split("base/initial/netstat"),"reserved")
        self.assertEqual(cr.split("control/padded"),"control")
        for col in zip(*cc.SCHEDULE):
            self.assertEqual(set(col),set(range(4)))
        adjacent=[p for row in cc.SCHEDULE for p in zip(row,row[1:])]
        self.assertEqual(len(set(adjacent)),12)

    def test_raw_timing_and_order(self):
        fields=[(2,0," "),(14,0," ")]
        _,out=cr.pack(fields)
        text="\n".join("0 %d %d 10 900 0 1"%(step,key) for step,key in enumerate(cc.SCHEDULE[0]))
        info={"output":cc.hashed(out*8),"raw":text}
        good=cc.parse(info,fields,0,9,1)
        self.assertEqual(good[0]["digits"]["calls"],10)
        for bad in (dict(info,output="0"*64),dict(info,raw=text.replace("900","0")),
                    dict(info,raw=text.replace(" 10 "," 9 ")),dict(info,raw=text+"\nextra")):
            with self.assertRaises(ValueError):
                cc.parse(bad,fields,0,9,1)
        with self.assertRaises(ValueError):
            cc.parse(info,fields,1,9,1)

    def test_fit_does_not_admit_held_labels(self):
        idx={"a":dict(cr.describe([(0,0," ")]),split="train"),
             "b":dict(cr.describe([(1,8,"Bytes: ")]),split="reserved")}
        labels={"a":dict(digits=1.,pairwrite=-2.)}
        m=fit.model(idx,["a"],labels)
        self.assertEqual(fit.predict(m,idx["b"]),labels["a"])
        with self.assertRaises(ValueError):
            fit.model(idx,["a"],dict(labels,b=labels["a"]))
        with self.assertRaises(ValueError):
            fit.model(idx,["b"],{"b":labels["a"]})
        with self.assertRaises(ValueError):
            fit.model(idx,["a"],{"a":dict(digits=float("nan"),pairwrite=0)})

    def test_direction_and_noise_gate(self):
        original=dict(original=100,control=100,digits=90,pairwrite=80)
        good=fit.summary([original]*16)
        self.assertEqual(good["pairwrite"]["cost_pct"],-20.)
        self.assertLess(good["additional"]["cost_pct"],0)
        self.assertTrue(fit.screen(good)["investigate"])
        high=fit.summary([dict(original,control=200)]*16)
        self.assertFalse(fit.screen(high)["investigate"])
        one_layout=fit.summary([original]*11+[dict(original,pairwrite=101)]*5)
        self.assertFalse(fit.screen(one_layout)["investigate"])

    def test_aggregate_volume(self):
        idx={"a":{"count":10},"b":{"count":1}}
        a=dict(original=2,control=2,digits=2,pairwrite=1)
        b=dict(original=10,control=10,digits=10,pairwrite=14)
        row=fit.aggregate(idx,{"a":[a]*16,"b":[b]*16},["a","b"])
        self.assertEqual(row["pairwrite"]["cost_pct"],-20.)
        self.assertEqual(row["fields"],11)


if __name__=="__main__":
    unittest.main()
