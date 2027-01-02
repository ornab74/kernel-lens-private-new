"""Controls for the cached-support timing experiment. No sample times are measured."""
from collections import Counter
from types import SimpleNamespace
from unittest import TestCase

from cached.bench import KEYS,PHASES,ROUNDS,WARMUPS,jobs,layout,library,summarize


class Comparison(TestCase):
    def test_schedule(self):
        rounds = list(layout(["editor","report"]))
        self.assertEqual(rounds,list(layout(["report","editor"])))
        self.assertEqual(len(rounds),WARMUPS+ROUNDS)
        for phase in PHASES:
            for app in ("editor","report"):
                items = [dict(sequence)[app][phase] for index,sequence in rounds if index>=0]
                for col in zip(*items,strict=True):
                    self.assertEqual(Counter(col),dict.fromkeys(KEYS,4))
                pairs = Counter(p for row in items for p in zip(row,row[1:]))
                self.assertEqual(pairs,{(a,b):4 for a in KEYS for b in KEYS if a!=b})

    def test_header_does_not_contain_programs(self):
        for live in (False,True):
            service,public = library(live)
            self.assertNotIn(b"{",public)
            self.assertNotIn(b"main(",service)
            self.assertIn(b"void op_stop(void);",public)
            self.assertIn(b"I *op_start(const U8 *data);",public)
        self.assertEqual(library(False)[1],library(True)[1])

    def test_shared_prefix(self):
        items = list(jobs(("assistant","live-assistant")))
        self.assertEqual(len(items),32)
        for key,job in items:
            for source in ("readable","recovered"):
                self.assertTrue(job.body[source].startswith(library(job.live)[1]),key)
                self.assertIn(b"int main(void)",job.body[source])

    def test_known_ratios(self):
        items = {key:SimpleNamespace(group="assistant") for key in ("a","b")}
        data = {}
        for key,k in (("a",4),("b",1)):
            data[key] = [{phase:{m:(k if m=="direct" else 2)*(i+1) for m in KEYS}
                          for phase in PHASES} for i in range(ROUNDS)]
        stats = summarize(items,data)
        for phase in PHASES:
            for key in KEYS[1:]:
                self.assertEqual(stats["groups"]["assistant"]["ratios"][phase][key],
                                 dict(estimate=1,low=1,high=1,lower_time=1))
                self.assertEqual(stats["measurements"]["a"]["ratios"][phase][key]["estimate"],2)
                self.assertEqual(stats["measurements"]["b"]["ratios"][phase][key]["estimate"],.5)
        self.assertEqual(stats["groups"]["supplement"],dict(count=0))
