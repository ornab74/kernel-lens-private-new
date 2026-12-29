#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate the cross-configuration summary independently of the display."""
import csv
from pathlib import Path
from statistics import median
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from comparisons import deltas, cohere, compare
from surface import read, tag


class MatchedTests(unittest.TestCase):
    def test_no_pooling_per_configuration(self):
        before=[1000,100,50]
        after=[900,90,60]
        r=deltas(before,after)
        self.assertEqual(r["lower"],2)
        self.assertAlmostEqual(r["cost_pct"],-10)
        self.assertAlmostEqual(r["high_pct"],20)
        self.assertNotAlmostEqual(r["cost_pct"],100*(sum(after)/sum(before)-1))
        for bad in [[],[0,1,1],[-1,3,5],[1,2]]:
            with self.assertRaises(ValueError):
                deltas(before,bad)

    def test_user_work_and_kernel_work_can_diverge(self):
        def trial(x,y):
            return {"cases":{"one":dict(kernel=x,user=y),"two":dict(kernel=10,user=5)}}
        a=[trial(100,50)]*7
        b=[trial(80,80)]*7
        outcomes=compare(a,b,["one","two"])
        self.assertEqual(outcomes["kernel"]["lower"],7)
        self.assertLess(outcomes["kernel"]["cost_pct"],0)
        self.assertEqual(outcomes["total"]["lower"],0)
        self.assertGreater(outcomes["total"]["cost_pct"],0)
        self.assertEqual(outcomes["total"]["before"],[165]*7)

    @unittest.skipUnless((ROOT/"results/comparisons.json").exists(),"needs a generated report")
    def test_report_agrees_with_all_matched_results(self):
        import re
        doc=read(ROOT/"results/comparisons.json")
        text=(ROOT/"REPORT.md").read_text()
        headings=re.findall(r"^## (.+)$",text,re.M)
        self.assertEqual(len(headings),len(set(headings)))
        for path in re.findall(r"\]\(([^)\s]+)\)",text):
            if "://" not in path:
                self.assertTrue((ROOT/path.split("#")[0]).exists(),path)
        rows=doc["comparisons"]
        self.assertEqual(headings.count("Matched workload comparisons"),int(bool(rows)))
        if not rows:
            return
        section=text.split("## Matched workload comparisons\n",1)[1].split("\n## ",1)[0]
        panels={p.splitlines()[0]:p.splitlines()[1:] for p in section.split("\n### ")[1:]}
        self.assertEqual(set(panels),{doc["panels"][r["panel"]] for r in rows})
        def display(x):
            return "0.000%" if abs(x)<.0005 else f"{x:+.3f}%"
        for title,lines in panels.items():
            wanted=[r for r in rows if doc["panels"][r["panel"]]==title]
            data=[line[2:-2].split(" | ") for line in lines if line.startswith("| ")][1:]
            self.assertEqual(len(data),len(wanted))
            for item,r in zip(data,wanted,strict=True):
                a,b=r["estimates"]["kernel"],r["estimates"]["total"]
                self.assertEqual(item[1:],[
                    r["build"]+" / "+r["reference"],display(a["cost_pct"]),
                    display(a["low_pct"])+" to "+display(a["high_pct"]),
                    f"{a['lower']}/{r['pairs']}",display(b["cost_pct"]),f"{b['lower']}/{r['pairs']}"])

    def test_replay_metadata_is_part_of_identity(self):
        from check_replay_mismatch import changed
        from reproduce import compare
        old=dict(build_id="first",text="code",elf="old",image="initial",
                 text_bytes=43,image_bytes=39,modules={"a.ko":{"sha256":"driver"}})
        same=dict(old)
        self.assertTrue(compare(old,same,{"a.ko":"driver"})["exact"])
        other=dict(old,build_id="second",elf="new",image="replacement")
        rejected=compare(old,other,{"a.ko":"driver"})
        self.assertFalse(rejected["exact"])
        self.assertEqual(set(rejected["different"]),{"image","elf","build_id"})
        self.assertEqual(rejected["module_differences"],[])
        self.assertFalse(compare(old,same,{})["exact"])
        self.assertEqual(changed({".text":5,".notes":3},{".text":5,".notes":8,".debug_line":1}),
                         [".debug_line",".notes"])

    @unittest.skipUnless((ROOT/"results/comparisons.json").exists(),"needs a generated report")
    def test_scorecard_rejects_mismatched_inputs(self):
        from scorecard import payload,check_pairs,predictions,publish
        data=payload(ROOT)
        if data is None:
            self.skipTest("needs a matched comparison")
        publish(ROOT,check=True)
        item=next(v for v in data["panels"]["standard"].values() if v["predicted"])
        item["results"]="different receipt"
        with self.assertRaisesRegex(ValueError,"different runs"):
            predictions(ROOT,item)
        job=next(iter(item["jobs"].values()))
        # Scaling both series preserves the percentages but breaks the panel sums.
        for side in ("before","after"):
            job["total"][side]=[2*n for n in job["total"][side]]
        with self.assertRaisesRegex(ValueError,"wrong sum"):
            check_pairs(item)

    def test_coherence_retains_ties_and_sign_changes(self):
        def frame(key,values):
            return dict(build=key,panel="standard",jobs={
                str(j):dict(kernel=dict(cost_pct=v),total=dict(cost_pct=0)) for j,v in enumerate(values)})
        rows=cohere([frame("stack",[-5,2,-1,0]),frame("armstack",[-1,3,1,-2])])
        self.assertEqual(rows[0]["lower"],["0"])
        self.assertEqual(rows[0]["higher"],["1"])
        self.assertEqual(rows[0]["mixed"],["2","3"])
        self.assertEqual(len(rows[1]["mixed"]),4)

    @unittest.skipUnless((ROOT/"results/comparisons.json").exists(),"needs a generated report")
    def test_all_exported_counts(self):
        doc=read(ROOT/"results/comparisons.json")
        summary=read(ROOT/"results/summary.json")
        self.assertEqual(tag(doc),summary["matched"])
        with (ROOT/"results/instruction-counts.csv").open() as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(doc["intervals"],len(rows))
        self.assertEqual(len(rows),summary["boundaries"]["intervals"])
        counts={}
        for row in rows:
            key=row["trial"],row["job"]
            self.assertNotIn(key,counts)
            counts[key]=row
            self.assertEqual(int(row["total"]),int(row["kernel"])+int(row["user"]))
        for comparison in doc["comparisons"]:
            for metric in ["kernel","total"]:
                effects=comparison["estimates"][metric]
                for series,side in [("base","before"),("changes","after")]:
                    for digest,reported in zip(comparison[series],effects[side],strict=True):
                        value=sum(int(counts[digest,n][metric]) for n in comparison["jobs"])
                        self.assertEqual(value,reported)
                diffs=[100*(b-a)/a for a,b in zip(effects["before"],effects["after"],strict=True)]
                self.assertAlmostEqual(median(diffs),effects["cost_pct"],8)
                self.assertEqual(sum(x<0 for x in diffs),effects["lower"])


if __name__=="__main__":
    unittest.main()
