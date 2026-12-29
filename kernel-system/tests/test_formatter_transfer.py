#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import sys
from pathlib import Path
import unittest
import tempfile
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import formatter_fit as f
import formatter_transfer as t
from formatter_replay import installed
from index import local_debug_name
from surface import ROOT,Surface,load_gz


class Study(unittest.TestCase):
    def test_orders(self):
        for row in t.SEQUENCE:
            self.assertEqual(sorted(row),sorted(t.KEYS))
        for p in zip(*t.SEQUENCE[:5]):
            self.assertEqual(set(p),set(t.KEYS))

    def test_roots(self):
        roots=("/old/source","/old/object")
        def local(p):
            return local_debug_name(Path(p),Path("/work/new/src"),Path("/work/new/obj"),roots)
        self.assertEqual(local("/old/source/fs/seq_file.c"),Path("/work/new/src/fs/seq_file.c"))
        self.assertEqual(local("/old/source/net/../mm/a.c"),Path("/work/new/src/mm/a.c"))
        self.assertEqual(local("/old/object/gen.c"),Path("/work/new/obj/gen.c"))
        self.assertEqual(local("generated.c"),Path("/work/new/obj/generated.c"))
        self.assertEqual(local("/old/source-other/a.c"),Path("/old/source-other/a.c"))
        with self.assertRaises(ValueError):
            local_debug_name(Path("a.c"),Path("/a"),Path("/b"),("/o","/o/obj"))

    def test_staged_failure_restores_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"a").write_bytes(b"a")
            (root/"b").write_bytes(b"b")
            with self.assertRaisesRegex(ValueError,"intentional"):
                with installed(root,{"a":b"a","b":b"b"},{"a":b"x","b":b"y"}):
                    self.assertEqual((root/"a").read_bytes(),b"x")
                    raise ValueError("intentional")
            self.assertEqual((root/"b").read_bytes(),b"b")
            self.assertEqual((root/"a").read_bytes(),b"a")

    def test_no_double_count(self):
        a,b=f.FNS
        fields={"loc":{name:["fs/seq_file.c",0] for name in f.FNS},
                "counts":{"noop":{a:1,b:1},"work":{a:7,b:12}}}
        row=f.rates(fields,["work"],[1000])
        np.testing.assert_allclose(row,[[.6,.5]])
        fields["counts"]["work"][a]=14
        with self.assertRaises(ValueError):
            f.rates(fields,["work"],[1000])

    def test_fit(self):
        x=np.array([[1,0],[0,1],[.5,.5],[0.,0.]])
        y=x@np.array([-3.,4.])
        weights,cov=f.fit(x,y,np.ones(4)*.2)
        np.testing.assert_allclose(weights,[-3.,4.],atol=.001)
        self.assertTrue(np.all(np.linalg.eigvalsh(cov)>0))
        with self.assertRaises(ValueError):
            f.fit(x,y,np.zeros(4))

    def test_design_sees_only_train(self):
        x=np.array([[.4,.2],[.3,.1],[0,.1],[.05,.3]])
        z=np.vstack([x,[2.,1.]])
        ids=list("ABCDE")
        mode=f.design(x,np.zeros(4),z,np.ones(5),np.ones(5),list(range(4)),ids)
        self.assertIn(mode["job"],ids[:4])
        self.assertEqual(len(mode["folds"]),5)
        with self.assertRaises(ValueError):
            f.design(z,np.zeros(5),z,np.ones(5),np.ones(5),list(range(4)),ids)
        with self.assertRaises(ValueError):
            f.choice(np.eye(3),np.ones(3),np.ones(3),[0,1])

    def test_under_disagreement(self):
        folds=[dict(prediction=[0.,0.,0.],gain=[1.,1.,-2.],limit=1.),
               dict(prediction=[0.,0.,0.],gain=[1.,-.5,-.5],limit=1.)]
        p={"mean":[0.,0.,0.],"folds":folds,"selected":0}
        out=f.update(p,100)
        self.assertEqual(out["one"],[1.,1.,-2.])
        self.assertEqual(out["guarded"],[1.,0.,-.5])
        self.assertEqual(out["skipped"],[1])

    def test_interaction_and_volume(self):
        pairs={"base":[100,900],"digits":[90,900],"pairwrite":[80,900],
               "stack":[80,900],"reportpair":[60,900]}
        data={k:dict(kernel=[p]*7,total=[[n+500 for n in p]]*7) for k,p in pairs.items()}
        result=f.effects(data,[0,1])
        self.assertEqual(result["kernel"]["interaction"]["cost_pct"],-1.)
        self.assertEqual(result["total"]["interaction"]["cost_pct"],-.5)
        self.assertEqual(result["kernel"]["pairwrite"]["below"],7)
        self.assertEqual(result["kernel"]["reportpair"]["cost_pct"],-4.)
        with self.assertRaises(ValueError):
            f.effects(data,[0,0])
        data["digits"]["total"].pop()
        with self.assertRaises(ValueError):
            f.effects(data,[0,1])

    def test_measured_exposures(self):
        if not (ROOT/"logs/stack/p09-change/trial.json").exists():
            self.skipTest("no recorded stack trials")
        s=Surface(ROOT)
        a,_=t.medians(s,"digits",["m01","m02","m03"])
        b,_=t.medians(s,"stack",[f"p{i:02d}-change" for i in range(1,10)])
        x=f.rates(load_gz(ROOT/"results/digits/fields.json.gz"),s.ids,a)
        z=f.rates(load_gz(ROOT/"results/stack/fields.json.gz"),s.ids,b)
        j=s.ids.index("netstat")
        self.assertGreater(z[j][0],x[j][0])
        design=f.design(x[s.train],np.zeros(len(s.train)),z,s.noise,s.cost,s.train.tolist(),s.ids)
        self.assertNotIn(design["selected"],s.test)
        self.assertGreater(max(design["scores"]),0)


if __name__=="__main__":
    unittest.main()
