# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from wide_summary import PANELS,deltas,extract


class WideSummary(unittest.TestCase):
    def document(self):
        all_panels=[]
        for name,count in PANELS.items():
            job=dict(title="test",kernel=deltas([10]*7,[9]*7),total=deltas([20]*7,[21]*7))
            all_panels.append(dict(build="broadopt",reference="broadbase",arch="x86_64",panel=name,
               size=count,pairs=7,base=[name+"-a-"+str(i) for i in range(7)],
               changes=[name+"-b-"+str(i) for i in range(7)],jobs={str(i):job for i in range(count)},
               estimates=dict(kernel=deltas([10*count]*7,[9*count]*7),
                              total=deltas([20*count]*7,[21*count]*7))))
        return dict(comparisons=all_panels)

    def test_counts_and_signs_are_independent(self):
        d,jobs,pairs=extract(self.document())
        self.assertEqual((d["boots"],len(jobs),len(pairs)),(56,49,343))
        self.assertEqual(d["kernel"]["all_seven"],49)
        self.assertEqual(d["total"]["lower"],0)
        self.assertEqual(jobs[0]["kernel_cost_pct"],-10)
        self.assertEqual(jobs[0]["total_cost_pct"],5)

    def test_excludes_subsets_and_other_builds(self):
        d=self.document()
        d["comparisons"][0]["groups"]=dict(train=dict(),holdout=dict())
        d["comparisons"].append(dict(build="stack",reference="base"))
        self.assertEqual(extract(d)[0]["workloads"],49)

    def test_refuse_duplicate_guest_incomplete_panel_or_bad_effect(self):
        for case in (0,1,2,3):
            d=self.document()
            panels=d["comparisons"]
            if case==0:
                panels[1]["base"][1]=panels[0]["changes"][2]
            elif case==1:
                panels.pop()
            elif case==2:
                panels[3]["jobs"]["1"]["kernel"]["lower"]=4
            else:
                panels[0]["estimates"]["kernel"]["before"][0]-=1
            with self.subTest(case=case),self.assertRaises(ValueError):
                extract(d)


if __name__=="__main__":
    unittest.main()
