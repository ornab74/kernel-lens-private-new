# SPDX-License-Identifier: GPL-2.0-only
from collections import Counter
from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import line_model as m
import line_transfer as t


class Model(unittest.TestCase):
    def setUp(self):
        self.samples=[m.Context("a","x86","c",{}),m.Context("b","x86","c",{"x":"old"})]
        self.text={None:b"one\ntwo\nthree\nfour\n","old":b"intro\none\ntwo\nthree\nfour\n",
                   "new":b"prefix\nrow\none\ntwo\nthree\nfour\n"}
        self.v=m.Versions(lambda path,h:self.text[h])
        self.key=("","task")
        self.source=m.Context("c","arm","a",{"x":"new"})
        self.history=[m.Observation(0,70,"g","x",3),m.Observation(1,68,"g","x",4)]
        self.observe=lambda:m.proposals(self.history,self.samples,self.source,67,"g",self.v)

    def test_absent_and_repeated(self):
        self.assertIsNone(m.proposals([],[],self.source,40,"l",self.v))
        f,dup=t.symbols([("","task",1,"g"),("","task",2,"g"),("a.ko","task",1,"g")])
        self.assertEqual(dup,2)
        self.assertEqual(f,{("a.ko","task"):(1,"g")})

    def test_relocation(self):
        p=self.observe()
        self.assertTrue(p.version_changed and p.cross_arch)
        self.assertEqual(p.last,("x",4))
        self.assertEqual(p.nearest,("x",5))
        self.assertIn(("x",5),p.options)
        self.assertEqual(m.choose(p,[0]*len(m.TERMS)).learned,p.nearest)
        self.assertEqual({len(v) for v in p.matrix},{len(m.TERMS)})

    def test_removed_line(self):
        point=m.Point("x",1)
        self.assertEqual(self.v.move(point,"old","new"),(None,False))
        self.assertEqual(self.v.move(point,"old","old"),(point,True))
        self.assertEqual(self.v.move(m.Point("x",6),"new",None)[0],("x",4))

    def test_training(self):
        p=self.observe()
        c=Counter()
        for _ in range(12):
            m.feedback(c,p,p.last)
        m.feedback(c,p,m.Point("x",40))
        self.assertEqual(sum(c.values()),12)
        weights=m.train(c)
        self.assertEqual(m.choose(p,weights).learned,p.last)
        self.assertEqual(m.train(t.decode_counts(t.encode_counts(c))),weights)
        self.assertEqual(m.train(Counter()),[0]*len(m.TERMS))

    def test_gradient(self):
        p=self.observe()
        c=Counter({(p.matrix,0):50,(p.matrix,1):4})
        groups=list(m.batches(c))
        w=np.linspace(-.3,.3,len(m.TERMS))
        f,g,h=m.loss(groups,w,True)
        for i in range(len(w)):
            eps=np.zeros_like(w)
            eps[i]=1e-6
            a,ga,_=m.loss(groups,w+eps,True)
            b,gb,_=m.loss(groups,w-eps,True)
            self.assertAlmostEqual((a-b)/2e-6,g[i],places=5)
            np.testing.assert_allclose((ga-gb)/2e-6,h[:,i],atol=1e-6)
        self.assertTrue((np.linalg.eigvalsh(h)>0).all())
        self.assertLess(m.loss(groups,np.asarray(m.train(c))),f)

    def test_reuse_original_version(self):
        p=m.proposals(self.history,self.samples,self.samples[0],70,"g",self.v)
        self.assertFalse(p.cross_arch)
        self.assertEqual(p.nearest,("x",3))
        self.assertEqual(p.last,("x",4))
        self.assertTrue(p.version_changed)

    def test_only_one_line(self):
        p=m.proposals(self.history[:1],self.samples,self.samples[0],70,"g",self.v)
        self.assertEqual(p.options,(("x",3),))
        self.assertFalse(p.matrix)
        counts=Counter()
        m.feedback(counts,p,p.last)
        self.assertFalse(counts)

    def test_compiler_labels_only_after_prediction(self):
        x={self.key:(69,"g"),("a.ko","other"):(70,"g")}
        history={self.key:self.history}
        args=(history,self.samples,self.source,self.v,m.train(Counter()))
        guesses,sig=t.predict(x,*args)
        rev=dict(reversed(list(x.items())))
        self.assertEqual((guesses,sig),t.predict(rev,*args))
        truth={self.key:m.Point("x",4),("a.ko","other"):m.Point("y",1)}
        summary,learned,examples=t.evaluate(x,guesses,truth,self.samples,self.source,{"x"})
        self.assertEqual(summary["all"]["tested"],2)
        self.assertEqual(summary["module"]["abstained"],1)
        self.assertEqual(summary["returning"]["last"]["exact"],1)
        self.assertEqual(summary["returning"]["nearest"]["wrong_line"],1)
        self.assertEqual(summary["choice"]["tested"],1)
        self.assertEqual(len(examples),1)
        self.assertEqual(sum(learned.values()),1)
        truth[self.key]=m.Point("z",5)
        summary,learned,_=t.evaluate(x,guesses,truth,self.samples,self.source,{"x"})
        self.assertEqual(summary["returning"]["learned"]["wrong_file"],1)
        self.assertEqual(summary["missed_all"]["tested"],1)
        self.assertFalse(learned)
        self.assertEqual((guesses,sig),t.predict(x,*args))

    def test_invalid_shapes(self):
        with self.assertRaises(ValueError):
            m.train({(((0,1),(1,0)),1):4})
        with self.assertRaises(ValueError):
            t.symbols([("","task",0,"g")])
        with self.assertRaises(ValueError):
            m.proposals(self.history,self.samples,self.source,-1,"g",self.v)

    def test_labels(self):
        table=dict(sources={"x":"new"},symbols=[
            ["a","x",2,1,"g",""],["b","@build/file.c",3,2,"g",""],["c","",0,3,"g",""]])
        features,_=t.split(table)
        got=t.labels(table,features,{"x":[33,"original"]},self.source)
        self.assertEqual(got,({("","a"):m.Point("x",2)},1,1))
        table["sources"]["x"]="wrong"
        with self.assertRaises(ValueError):
            t.labels(table,features,{"x":[33,"original"]},self.source)


if __name__=="__main__":
    unittest.main()
