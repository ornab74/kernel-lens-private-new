"""Offline verification, including abstention, alternative intent and scope."""
import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from collections import Counter
import numpy as np

from shared import ROOT,INPUT,digits,DOMAINS,load,csvread,summarize,bag
from fields import learn,fill_gaps
from policies import (language,answers,learn_policy,verdict,refine,information,
                      QUESTIONS,PROBE_AMOUNT,Rule,next_question)
from oracle import Frozen
from examples import WALKTHROUGH,KINDS,reordered,batches,fingerprint
from evaluate import classify
from limits import contradiction,scope_check
from followup import pair_design
from export_oracle import generate
import learned_invoice_oracle as portable

CAP=ROOT/'captured'
BASE=ROOT/'frozen'
RUN=ROOT/'results'
CAND=ROOT/'challenge'
AUX=ROOT/'extended'
META=load(INPUT/'archive.json')
PAST=META['training_amounts']
VAL=load(INPUT/'audit_amounts.json')
EXTRA=['$1,608.15','$1,608.10']
FOCUS=23

class Fields(TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(CAP/'training.npz',allow_pickle=False) as f:
            cls.planes=f['23']

    def test_replayed_summary_data(self):
        with (np.load(CAP/'training.npz',allow_pickle=False) as train,
              np.load(CAP/'validation.npz',allow_pickle=False) as val):
            x=np.load(INPUT/'fit.npy',allow_pickle=False)
            y=np.load(INPUT/'requests.npy',allow_pickle=False)
            for h in range(24):
                np.testing.assert_allclose(summarize(train[str(h)][:36]),x[h],rtol=0,atol=1e-10)
                np.testing.assert_allclose(summarize(val[str(h)]),y[h],rtol=0,atol=1e-10)

    def test_missing_levels(self):
        m=learn(PAST,self.planes[:36])
        self.assertEqual(m.missing,[(4,8),(6,5)])
        self.assertEqual(fill_gaps(PAST),EXTRA[0])
        self.assertIsNone(m.infer(WALKTHROUGH)[0])

    def test_identification_via_separation(self):
        m=learn(PAST+EXTRA[:1],self.planes[:37])
        self.assertEqual(m.missing,[])
        self.assertEqual(m.ambiguous.tolist(),[2881])
        self.assertEqual(m.separate(EXTRA[0]),EXTRA[1])
        self.assertEqual(m.conflicts(WALKTHROUGH).tolist(),[2881])
        self.assertIsNone(m.infer(WALKTHROUGH)[0])
        n=learn(PAST+EXTRA,self.planes)
        self.assertEqual(n.ambiguous.tolist(),[])
        self.assertEqual(n.explain(2881)[0]['slot'],4)
        self.assertEqual(n.infer(WALKTHROUGH)[0][14,81],0)

    def test_order_independence(self):
        a=learn(PAST+EXTRA,self.planes)
        b=learn((PAST+EXTRA)[::-1],self.planes[::-1].copy())
        self.assertTrue(np.array_equal(a.infer(WALKTHROUGH)[0],b.infer(WALKTHROUGH)[0]))

    def test_inconsistent_training(self):
        m=learn(PAST+EXTRA+[PAST[1]],np.concatenate([self.planes,self.planes[:1]]))
        self.assertGreater(m.impossible,0)
        self.assertIsNone(m.infer(WALKTHROUGH)[0])

    def test_split_and_prior_identity(self):
        groups=batches()
        excluded=set(map(bag,PAST+VAL+EXTRA+[PROBE_AMOUNT,WALKTHROUGH]))
        fresh=[a for batch in groups for a in batch if a!=WALKTHROUGH]
        self.assertEqual(len(fresh),576)
        self.assertEqual(len(set(fresh)),576)
        self.assertTrue(all(bag(a) not in excluded and reordered(a)!=a for a in fresh))
        self.assertNotIn(WALKTHROUGH,PAST+VAL+EXTRA+[PROBE_AMOUNT])
        self.assertEqual(fingerprint(BASE),load(CAND/'identity.json')['frozen'])

    def test_no_code_for_unsupported_profile(self):
        model=Frozen.load(BASE)
        blocked=[p['profile'] for p in model.config['profiles'] if not p['released']]
        self.assertEqual(blocked,[1,13])
        for h in blocked:
            self.assertNotIn(f'slot{h}',model.arrays)
            self.assertIsNone(model.expected(h,WALKTHROUGH,model.config['profiles'][h]['scope'])[0])

    def test_compiled_maps(self):
        m=Frozen.load(BASE)
        with np.load(CAP/'validation.npz',allow_pickle=False) as gold:
            for p in m.config['profiles']:
                if p['released']:
                    k=p['profile']
                    for t,want in zip(VAL,gold[str(k)]):
                        image,_=m.expected(k,t,p['scope'])
                        np.testing.assert_array_equal(want,image)


class Review(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m=Frozen.load(BASE)
        cls.env=cls.m.config['profiles'][FOCUS]['scope']
        cls.field,_=cls.m.expected(FOCUS,PROBE_AMOUNT,cls.env)
        with np.load(CAP/'questions.npz',allow_pickle=False) as d:cls.photos=dict(d)
        cls.decisions=load(INPUT/'review.json')

    def test_all_worlds_match_accepted(self):
        self.assertEqual(len(language()),20)
        with np.load(CAP/'training.npz',allow_pickle=False) as d:
            for t,y in zip(PAST+EXTRA,d['23']):
                prediction,_=self.m.expected(23,t,self.env)
                self.assertEqual(set(language()),answers(prediction,y))

    def test_rejection_and_three_active_questions(self):
        for policy,dx in [('fixed',0),('flexible',2)]:
            rules,log=learn_policy(self.field,self.photos,self.decisions[policy],{'cut_total':False})
            self.assertEqual(rules,[Rule('full image',False,dx)])
            self.assertEqual(len(log),4)
            self.assertEqual([x['remaining'] for x in log],[10,5,2 if dx==0 else 3,1])
            self.assertEqual([x['question'] for x in log[:3]],['cut_total','digits_swapped','right_2'])

    def test_policy_memory_is_external(self):
        rules,log=learn_policy(self.field,self.photos,{},required={'cut_total':False})
        self.assertEqual(len(rules),10)
        self.assertEqual(len(log),1)
        self.assertEqual(verdict(rules,answers(self.field,self.photos['right_2'])),'REVIEW')

    def test_information_max(self):
        self.assertEqual(information(10,20),1.)
        self.assertGreater(information(2,5),information(1,5))
        self.assertEqual(information(0,2),0)
        self.assertIsNone(next_question([],{k:set() for k in QUESTIONS}))

    def test_three_states(self):
        rules=language()
        self.assertEqual(verdict([],set()),'REVIEW')
        self.assertEqual(verdict(rules,None),'REVIEW')
        self.assertEqual(verdict(rules,set()),'FAIL')
        self.assertEqual(verdict(rules,set(rules)),'PASS')
        self.assertEqual(verdict(rules,set(rules[:1])),'REVIEW')
        with self.assertRaises(ValueError):refine(rules,set(),"accept")

    def test_conflicting_authority(self):
        a=answers(self.field,self.photos['digits_swapped'])
        rules=refine(refine(language(),a,False),a,True)
        self.assertEqual(rules,[])
        self.assertEqual(verdict(rules,a),'REVIEW')
        with self.assertRaises(ValueError):
            learn_policy(self.field,self.photos,{},required={'out_of_language':True})

    def test_bad_source_blocks_consensus(self):
        result=contradiction(INPUT/'bad_history.npz')
        self.assertEqual(result['agrees_before_review'],20)
        self.assertEqual(result['rules_after_feedback'],0)
        self.assertEqual(result['verdict'],'REVIEW')

    def test_scope_is_mandatory(self):
        for profile,amount,scope,obs,policy in [(23,'$1,234.56',{'font':'unknown'},self.field,'fixed'),
                (24,PROBE_AMOUNT,self.env,self.field,'fixed'),(23,'$0.01',self.env,self.field,'fixed'),
                (23,PROBE_AMOUNT,self.env,self.field.astype(float),'fixed'),
                (23,PROBE_AMOUNT,self.env,None,'fixed'),(23,PROBE_AMOUNT,self.env,self.field,'missing')]:
            self.assertEqual(self.m.check(profile,amount,scope,obs,policy)[0],'REVIEW')

    def test_paired_interpretation(self):
        self.assertEqual(classify('FAIL','PASS'),'corrected')
        self.assertEqual(classify('PASS','PASS'),'preserved')
        self.assertEqual(classify('PASS','FAIL'),'regressed')
        self.assertEqual(classify('FAIL','FAIL'),'still fails')
        self.assertEqual(classify('FAIL','REVIEW'),'review')

    def test_summary_collision(self):
        with np.load(CAND/'cases.npz',allow_pickle=False) as f:
            both=np.stack([f['23_revision'][-1],f['23_other_total'][-1]])
        summary=summarize(both)
        self.assertTrue(np.array_equal(summary[0],summary[1]))
        self.assertEqual(int((both[0]!=both[1]).sum()),360)

class Replay(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=csvread(RUN/'outcomes.csv')
        cls.scores=load(RUN/'summary.json')

    def test_predictions_first(self):
        predictions=csvread(RUN/'predictions.csv')
        self.assertEqual(len(predictions),3456+6)
        self.assertFalse({'reference','gold_fixed','gold_flexible','obligation'} & set(predictions[0]))
        self.assertEqual([r['fixed'] for r in predictions if r['sample']=='challenge'],
                         [r['fixed'] for r in self.rows])

    def test_diagnostics(self):
        total=self.scores['all']
        self.assertEqual(total['same_summary']['false_pass'],571)
        self.assertEqual(total['copy_incident']['false_pass'],72)
        self.assertEqual(total['copy_incident']['false_fail'],72)
        for policy in ('fixed','flexible'):
            t=total[policy]
            self.assertEqual((t['total'],t['decided'],t['review']),(3456,3168,288))
            self.assertEqual((t['false_pass'],t['false_fail']),(0,0))
        self.assertEqual(sum(r['gold_fixed']!=r['gold_flexible'] for r in self.rows),1063)
        self.assertEqual(sum(r['gold_fixed']!=r['gold_flexible'] and r['unreviewed']!='REVIEW' for r in self.rows),0)

    def test_incident_fixes(self):
        rows=[r for r in self.rows if r['variant']=='revision']
        self.assertEqual(Counter(r['relation_fixed'] for r in rows),dict(preserved=456,corrected=72,review=48))
        wrong=[r for r in self.rows if r['variant']=='moved_incident' and r['obligation']=='repair']
        self.assertEqual(len(wrong),72)
        self.assertTrue(all(r['copy_incident']=='FAIL' and r['relation_fixed']=='still fails' for r in wrong))

    def test_transfer_ambiguity(self):
        rows=scope_check(self.rows)
        self.assertEqual(Counter(r['reason'] for r in rows),
            {'agreement':2225,'field unavailable':288,'policy scope unresolved':943})
        self.assertTrue(all(r['status']=='REVIEW' for r in rows if r['shared']!=r['restricted']))

    def test_exported_source_identical(self):
        self.assertEqual(generate(),(ROOT/'learned_invoice_oracle.py').read_text())

    def test_standalone_does_not_read_observed_examples(self):
        with patch.object(portable,'OBSERVATIONS',{}):
            value=portable.expected(WALKTHROUGH)
            row=csvread(RUN/'walkthrough.csv')[0]
            self.assertEqual(hashlib.sha256(value).hexdigest(),row['reference'])
            self.assertEqual(portable.decide(WALKTHROUGH,value,{},'fixed'),'REVIEW')
            self.assertEqual(portable.decide(WALKTHROUGH,value,portable.SCOPE,'fixed'),'PASS')

    def test_standalone_covers_unseen_amounts(self):
        with np.load(CAND/'withheld.npz',allow_pickle=False) as src:
            for total,row in zip(batches()[FOCUS],src['23']):
                self.assertEqual(portable.expected(total),row.tobytes())

    def test_standalone_matches_scoped_results(self):
        for row in csvread(RUN/'walkthrough.csv'):
            obs=portable.unpack(portable.OBSERVATIONS[row['variant']])
            for policy in ('fixed','flexible'):
                self.assertEqual(portable.decide(WALKTHROUGH,obs,portable.SCOPE,policy),row[policy])
        out=subprocess.run([sys.executable,'-I','-S',str(ROOT/'learned_invoice_oracle.py')],
                           check=True,capture_output=True,text=True,timeout=15)
        self.assertIn('move_2',out.stdout)
        self.assertIn('FAIL',out.stdout)

    def test_pair_design_and_replay(self):
        m=Frozen.load(AUX)
        for h in (1,13):
            profile=m.config['profiles'][h]
            self.assertTrue(profile['released'])
            self.assertEqual(len(profile['pairs']),9 if h==1 else 6)
        a=load(ROOT/'more/frozen_before_audit.json')
        self.assertEqual(a['oracle'],fingerprint(AUX))
        x=[digits(t) for t in a['totals']]
        self.assertEqual(len(x),100)
        for j in range(5):
            self.assertEqual(len({(d[j],d[j+1]) for d in x}),len(DOMAINS[j])*10)
        with np.load(ROOT/'more/observed.npz',allow_pickle=False) as fields:
            for h in (1,13):
                for t,observed in zip(a['totals'],fields[str(h)]):
                    expected,_=m.expected(h,t,m.config['profiles'][h]['scope'])
                    np.testing.assert_array_equal(observed,expected)
        self.assertEqual(load(ROOT/'more/summary.json')['deferred']['exact'],48)


class DirectReview(TestCase):
    def test_active_review(self):
        from teach import elicit
        sample=elicit(['right_2'],['cut_total','digits_swapped'])
        self.assertEqual(len(sample['surviving']),3)
        self.assertEqual(sample['next_id'],'right_3')
        sample=elicit(['right_2'],['cut_total','digits_swapped','right_3'])
        self.assertEqual(sample['surviving'],[Rule('full image',False,2).as_dict()])

    def test_impossible_review(self):
        from teach import elicit
        result=elicit(['right_3'],['right_1'])
        self.assertEqual(result['surviving'],[])
        self.assertEqual(set(result['judgments'].values()),{'REVIEW'})
        self.assertIsNone(result['next_text'])

    def test_exact_policy_questions_identify_all_candidates(self):
        m=Frozen.load(BASE)
        field,_=m.expected(23,PROBE_AMOUNT,m.config['profiles'][23]['scope'])
        with np.load(CAP/'questions.npz',allow_pickle=False) as cases:
            membership={q:answers(field,cases[q]) for q in QUESTIONS}
            for rule in language():
                replies={q:rule in membership[q] for q in QUESTIONS}
                chosen,asked=learn_policy(field,cases,replies)
                self.assertEqual(chosen,[rule])
                self.assertLessEqual(len(asked),5)
