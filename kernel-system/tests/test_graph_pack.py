#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check lossless dependency packing at sparse and dense extremes."""
import itertools
from pathlib import Path
import random
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import graph_pack as pack


class Consumers(unittest.TestCase):
    def test_subsets(self):
        for n in range(1,11):
            for row in itertools.combinations(range(10),n):
                self.assertEqual(pack.decode(pack.encode(row),10),list(row))

    def test_runs(self):
        self.assertEqual(pack.encode(range(19000)),[-19000])
        self.assertEqual(pack.encode([7,8,9,10,14,17]),[7,-3,3,2])
        generator=random.Random(173)
        graph=dict(objects=list(range(20000)),readers=[sorted(generator.sample(range(20000),n))
                          for n in [1,2,7,17,900,10000,17000,19999,20000]])
        restored=pack.restore(pack.portable(graph))
        self.assertEqual(restored,graph)

    def test_invalid(self):
        for row in ([],[3,3],[4,1],[-1],[False]):
            with self.assertRaises(ValueError):
                pack.encode(row)
        for row in ([],[10],[-1],[-11],[4,-6],[True],[1.5]):
            with self.assertRaises(ValueError):
                pack.decode(row,10)


if __name__=="__main__":
    unittest.main()
