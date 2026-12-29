#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Checks for learning to request compiler evidence rather than filling all gaps."""
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import probe_fit as model
import source_probe as request


class CompilerNames(unittest.TestCase):
    def test_relative_source_targets(self):
        for raw in ("../file.c","/lib/func.c","drivers/../func.c","-j.c","bad name.c","a.S","foo/./x.c","a//x.c"):
            with self.assertRaises(ValueError):
                request.unit(raw)
        self.assertEqual(request.unit("sound/input-1.c"),"sound/input-1.i")
        with self.assertRaises(ValueError):
            request.build_targets({"a":{"path":"a.c"},"b":{"path":"a.c"}},["a","b"])

    def test_do_not_guess_on_prototypes_calls_or_quoted_names(self):
        raw=b'''# 1 "/tmp/test/main.c" 1
extern int read_counter(void);
if (read_counter()) { use_counter(); }
const char *s = "int read_counter(void){";
'''
        self.assertFalse(model.origins(raw,"/tmp/test",["read_counter"],lambda x:True))

    def test_compiler_locations_and_aliases(self):
        raw=b'''# 110 "/src/drivers/chip.c" 1
static void pulse(void)
{
}
# 17 "/src/headers/../lib/hooks.h" 1
static int make_hook(int x) { return x; }
# 22 "/src/lib/helper.c" 1
int init_module(void) __attribute__((alias("chip_init")));
'''
        values=model.origins(raw,"/src",["pulse.isra.2","make_hook","init_module"],lambda p:True)
        self.assertEqual(values["pulse.isra.2"]["line"],111)
        self.assertEqual(values["make_hook"],dict(path="lib/hooks.h",line=17,kind="definition"))
        self.assertEqual(values["init_module"],dict(path="lib/helper.c",line=22,kind="alias"))
        self.assertFalse(model.origins(raw,"/src",["make_hook"],lambda p:p=="drivers/chip.c"))

    def test_multiple_paths_or_lines(self):
        seq=b'# 1 "/src/lib/a.h"\nint render(void) { return 0; }\n'
        both=seq+seq.replace(b"a.h",b"b.h")
        self.assertFalse(model.origins(both,"/src",["render"],lambda p:True))
        options=model.origins(seq+seq.replace(b"# 1",b"# 3"),"/src",["render"],lambda p:True)
        self.assertIsNone(options["render"]["line"])
        self.assertIsNone(model.source_path("/src/../../lib/no.c","/src"))
        self.assertIsNone(model.source_path("/src2/lib/no.c","/src"))

    def test_only_primary_gaps_requested(self):
        raw=b"int defined_here(void) { return 0; }\n"
        r=request.describe("drivers/main.c",raw,{"defined_here":(20,"g"),"elsewhere":(31,"l")})
        self.assertEqual(r["names"],["elsewhere"])
        self.assertEqual(len(r["features"]),len(request.FEATURES))
        self.assertIsNone(request.describe("drivers/main.c",raw,{"defined_here":(20,"g")}))


class Budget(unittest.TestCase):
    def example(self,include,n):
        fields=[0]*len(request.FEATURES)
        fields[0]=1
        fields[request.FEATURES.index("c_includes")]=int(include)
        return dict(features=fields,unresolved=n)

    def test_rollout_and_control_budgets(self):
        pairs=[(self.example(True,20),{"correct_external":16}),(self.example(False,20),{"correct_external":0})]*32
        weights=model.fit(pairs)
        n=request.BUDGET
        rows={str(i):self.example(i<n,10 if i<n else 11) for i in range(2*n)}
        view=model.ranked(rows,weights)
        self.assertTrue(all(int(x)<n for x in view["orders"]["learned"]))
        self.assertTrue(all(int(x)>=n for x in view["orders"]["most_unresolved"]))
        self.assertEqual(set(view["union"]),set(rows))
        self.assertEqual(model.ranked(dict(reversed(list(rows.items()))),weights),view)
        with self.assertRaises(ValueError):
            model.fit([(self.example(True,2),{"correct_external":3})]*10)
        with self.assertRaises(ValueError):
            model.sum_scores(["a","a"],{"a":{}})

    def test_distinct_training_units(self):
        rows={str(i):self.example(i%2,i%20+1) for i in range(300)}
        pilot=request.pilot(rows)
        self.assertEqual(len(set(pilot)),request.TRAINING)
        self.assertEqual(pilot,request.pilot(dict(reversed(list(rows.items())))))


if __name__=="__main__":
    unittest.main()
