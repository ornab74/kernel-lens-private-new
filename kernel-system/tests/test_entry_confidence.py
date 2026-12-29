# SPDX-License-Identifier: GPL-2.0-only
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from entry_confidence import Reliability,exclusive,bin_for,reviews,CUTS,CUTOFF,SCALE,METHODS
from first_lines import row_for
from first_model import Model,Site
from confidence_panel import accuracy,score,tag


def example():
    return Site("files.ko","read_count","index.c",12,13,14,64,"l","arm64")


class EntryConfidence(unittest.TestCase):
    def test_nonoverlap_counts_one_observation_once(self):
        s=example()
        model=Model()
        for _ in range(24):
            model.learn(s,s.path,s.brace)
        # (24 + 24 * .25) / (24 + 24) for a single non-empty group.
        self.assertEqual(exclusive(model,s,s.brace),625000)
        self.assertGreater(model.project(s)["confidence"],900000)
        self.assertEqual(exclusive(model,replace(s,arch="riscv64"),s.brace),625000)
        model.hist[()][0]=23
        with self.assertRaises(ValueError):
            exclusive(model,s,s.brace)

    def test_same_line_mass_and_other_class(self):
        s=replace(example(),token=13,first=13)
        model=Model()
        self.assertEqual(exclusive(model,s,13),750000)
        for _ in range(24):
            model.learn(s,"other.c",13)
        self.assertEqual(exclusive(model,s,13),375000)
        with self.assertRaises(ValueError):
            exclusive(model,s,99)

    def test_previous_build_scores_replay(self):
        fit=Reliability()
        m=Model()
        base=example()
        total=0
        for t,f in ((12,14),(12,13),(13,14),(13,13)):
            s=replace(base,token=t,first=f)
            for path,line in ((s.path,t),(s.path,13),(s.path,f),("another.c",13),(s.path,24)):
                total+=int(path==s.path and line==fit.model.project(s)["line"])
                m.learn(s,path,line)
        delta=m.dump()
        self.assertEqual(fit.update(delta),[20,total])
        self.assertEqual(sum(n for n,c in fit.bins),20)
        self.assertEqual(fit.model.dump(),delta)
        self.assertEqual(fit.rate(SCALE),SCALE)
        self.assertEqual(fit.bins[0],[5,1])
        self.assertEqual(fit.rate(SCALE//4),round((1+.5)*SCALE/(5+1)))
        self.assertEqual(fit.model.samples,20)

    def test_bins_and_smoothing(self):
        fit=Reliability()
        self.assertEqual([bin_for(b) for b in CUTS],list(range(len(CUTS))))
        self.assertEqual(bin_for(999599),bin_for(999000))
        fit.bins[-1]=[1,1]
        self.assertEqual(fit.rate(SCALE),750000)
        for x in (False,1.0,-1,SCALE+1):
            with self.assertRaises(ValueError):
                bin_for(x)

    def test_no_replacement_and_review_without_outcomes(self):
        a=[["","one",48,"l","a.c",2,3,4,3],["m","two",40,"l","b.c",1,2,3,2],
           ["","three",30,"l","a.c",6,7,8,7]]
        rows=[[0,CUTOFF,999000,999800],[1,SCALE,500000,SCALE],[2,CUTOFF-1,200,0]]
        x=reviews(rows,a)
        self.assertEqual(x["population"],2)
        self.assertEqual(x["budget"],1)
        self.assertEqual([x["methods"][k]["first"]["index"] for k in METHODS],[0,1,0])
        self.assertEqual(reviews(rows[-1:],a)["methods"]["original"],dict(first=None,indices=[]))

    def test_held_subset_remains_fixed_when_a_check_has_no_answer(self):
        a=[["","one",48,"l","a.c",2,3,4,3,CUTOFF,70,True],
           ["m","two",40,"l","b.c",1,2,3,2,SCALE,90,True],
           ["","three",30,"l","a.c",6,7,8,7,CUTOFF-1,90,True]]
        rows=[[0,CUTOFF,999000,999800],[1,SCALE,500000,SCALE],[2,CUTOFF-1,200,0]]
        control=dict(predictions=tag(rows),review=reviews(rows,a),estimated=3,
                     stage="test",build="toy",samples=0)
        labels=[[*a[1],"different.c",2],[*a[2],"a.c",7]]
        results,detail=score(control,rows,a,labels)
        self.assertEqual(results["no_label"],1)
        self.assertEqual(detail[0]["exact"],"")
        for model in results["methods"].values():
            self.assertEqual(model["above_9996"]["n"],1)
            self.assertEqual(model["above_9996"]["misses"],1)
        original=results["methods"]["original"]
        self.assertIsNone(original["review"]["first"]["exact"])
        self.assertEqual(original["review"]["labelled"],0)
        self.assertEqual(original["above_9996"]["brier"],1)
        self.assertEqual(results["methods"]["disjoint"]["review"]["misses"],1)
        self.assertEqual(accuracy([],1)["brier"],None)
        with self.assertRaises(ValueError):
            score(control,rows,a,labels+labels)
        with self.assertRaises(ValueError):
            score(control,rows[:-1],a,labels)
        labels[0][9]-=1
        with self.assertRaises(ValueError):
            score(control,rows,a,labels)

    def test_scores_cannot_move_the_entry(self):
        fit=Reliability()
        x=row_for(fit.model,("","example"),(40,"l"),"arch","m.c",1,2,3)
        y=row_for(fit.model,("","abstain"),(42,"l"),"arch","",0,0,0)
        self.assertEqual(fit.forecast([y,x],"arch"),[[1,250000,250000,250000]])
        with self.assertRaises(ValueError):
            fit.forecast([x,x],"arch")
        x[8]+=1
        with self.assertRaises(ValueError):
            fit.forecast([x],"arch")


if __name__=="__main__":
    unittest.main()
