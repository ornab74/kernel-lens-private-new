"""Offline tests for the two-stage invoice proposal and regression harness."""
import copy
import csv
import subprocess
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import numpy as np

import generator as g
import prepare
import study
import verify
import ambiguity
from layout import Reference, measurements
from export_case import export

EX = g.ROOT / "examples"
RESULTS = g.ROOT / "results"


class PolicyTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta, cls.x, cls.y, cls.seen = g.old_data()
        cls.model = g.fit(cls.meta['training_amounts'], cls.x[23])
        cls.target = cls.y[23, 0]

    def test_training_split(self):
        amounts = self.meta['training_amounts']
        historical = g.load(g.INPUT / 'audit_amounts.json')
        self.assertEqual((len(amounts), len(historical)), (36,12))
        self.assertFalse(set(amounts).intersection(historical))
        old = amounts + historical + [a for a in self.meta['previous_exact_checks'] if g.TEMPLATE.fullmatch(a)]
        self.assertEqual({g.bag(a) for a in old}, self.seen)
        self.assertEqual(len(self.seen), 49)

    def test_strict_format(self):
        self.assertEqual(g.amount_from([1,0,0,0,0,0]), '$1,000.00')
        self.assertEqual(g.amount_from(g.digits('$9,999.99')), '$9,999.99')
        for txt in ('999.91', '$1,000.3', '$0,002.31', '$3,000.00\n', '$2,000.00 USD', None):
            with self.assertRaises(ValueError):
                g.digits(txt)
        with self.assertRaises(ValueError):
            g.amount_from([0,1,0,0,0,1])

    def test_invalid_targets(self):
        for target in ([100,0],[0,300],[float('nan'),400],[100, np.inf], [3]):
            with self.assertRaises(ValueError):
                self.model.condition(target)

    def test_exact_boundary(self):
        self.assertTrue(g.hit([101,510],[100,500]))
        self.assertFalse(g.hit([102,500],[100,500]))
        self.assertFalse(g.hit([100,510.01],[100,500]))

    def test_fields_set_the_probabilities(self):
        first = self.model.condition(self.target).draw(g.seed(23,0),True)[1][0]
        other = self.model.condition([121,520]).draw(g.seed(23,0),True)[1][0]
        self.assertGreater(float(np.abs(np.array(first["probabilities"]) - other["probabilities"]).sum()), 1.)

    def test_ridge_noise_matches_refits(self):
        # Verify the analytic leave-one-out residual covariance via 36 actual refits.
        amounts = self.meta['training_amounts']
        fields = self.x[23]
        errors = []
        for j,a in enumerate(amounts):
            f = g.fit(amounts[:j]+amounts[j+1:], np.delete(fields,j,axis=0))
            errors.append(fields[j] - f.predict(a))
        e = np.array(errors)
        np.testing.assert_allclose(e.T@e / len(e), self.model.noise, rtol=1e-8, atol=1e-10)

    def test_six_legal_draws(self):
        result = self.model.condition(self.target)
        for k in range(30):
            a,records=result.draw(g.seed(23,0,k),True)
            seq=g.digits(a)
            self.assertEqual([r['slot']-1 for r in records],list(g.ORDER))
            for r in records:
                self.assertAlmostEqual(sum(r["probabilities"]),1)
                self.assertTrue(all(q >= 0 for q in r["probabilities"]))
                self.assertEqual(seq[r['slot']-1],r['chosen'])
            self.assertEqual(''.join(map(str,seq)),records[-1]['partial'])

    def test_previous_draw_is_excluded(self):
        condition = self.model.condition(self.target)
        a,n,_=g.fresh(condition,g.seed(23,0),self.seen)
        b,m,_=g.fresh(condition,g.seed(23,0),self.seen | {g.bag(a)})
        self.assertNotEqual(g.bag(a),g.bag(b))
        self.assertGreater(m,n)
        with self.assertRaises(RuntimeError):
            g.fresh(condition,g.seed(23,0),self.seen | {g.bag(a)},cap=1)

    def test_model_needs_no_renderer_or_audit_keys(self):
        reads=[]
        load=g.load
        def track(path):
            reads.append(Path(path).name)
            return load(path)
        with patch.object(g, 'load', side_effect=track), patch.object(Reference,'render',side_effect=AssertionError):
            meta,x,goals,seen=g.old_data()
            model=g.fit(meta['training_amounts'],x[23])
            a=g.propose(model,model.condition(goals[23,0]),goals[23,0],g.seed(23,0),seen)
        self.assertEqual(a[-1]['amount'],'$8,362.01')
        self.assertEqual(reads,['archive.json','seen_bags.json'])

    def test_study_comparisons_use_same_first_proposal(self):
        policies=study.sample_plan(self.model,self.y[23],self.seen,23,0,0,0)
        self.assertEqual(policies[0][0],policies[3][0])
        self.assertEqual(policies[2][0],policies[4][0])
        self.assertEqual(policies[2][0]['amount'],'$8,362.01')

    def test_attested_queue_counts(self):
        d=g.load(g.INPUT/'waiting.json')
        n=sum(d['counts_by_required_set'].values())
        self.assertEqual((n,d['local_only'],n+d['local_only']),(7748,500,8248))
        self.assertTrue(all(set(t)<=set(d['exact_amounts']) and len(t)>0 for t in d['counts_by_required_set']))
        self.assertGreater(prepare.old_claims_with_test('$1,024.87'),0)
        self.assertEqual(prepare.old_claims_with_test('$8,362.01'),0)

    def test_abstention_before_rendering(self):
        with patch.object(prepare,'Reference',side_effect=AssertionError):
            record=prepare.create(23, manual=[170,220])
        self.assertEqual(record['status'],'abstain at predicted layout')
        self.assertEqual(len(record['proposals']),16)
        self.assertEqual(record['reference_renders'],0)


class RealLayoutTests(TestCase):
    def test_median_has_no_test_catalogue(self):
        with patch.object(prepare, "old_data", side_effect=AssertionError):
            c=prepare.create(23)
        self.assertEqual(c["target"],[120,571.1])
        self.assertEqual(c["amount"],"$3,260.55")
        _,x,_=g.training_data()
        self.assertFalse(np.any(np.all(x[23]==c["target"],axis=1)))
        self.assertEqual(c["status"],"ready")
        self.assertEqual(c['expected_alpha_sha256'],g.load(EX/'typical.json')['expected_alpha_sha256'])

    def test_typical_ambiguity(self):
        a,_=ambiguity.compare(typical=True)
        self.assertEqual(a["equal_coordinates"],17)
        self.assertEqual(a["different_pixels"],360)
        self.assertEqual(a["output_sha256"][0],g.load(EX/'typical.json')["expected_alpha_sha256"])

    def test_typical_runner(self):
        runner=EX/'typical_invoice_test.py'
        self.assertEqual(runner.read_text(),export(g.load(EX/'typical.json')))
        for variant,code,count in [('draft',1,70),('revision',0,0)]:
            p=subprocess.run([sys.executable,str(runner),variant],capture_output=True,text=True,timeout=60)
            self.assertEqual(p.returncode,code,p.stderr)
            self.assertIn(f"{count} changed alpha pixels",p.stdout)

    def test_saved_requests_reproduce(self):
        for key,h in (('serif',23),('noto',12)):
            c=prepare.create(h,request=0)
            frozen=g.load(EX/(key+'.json'))
            self.assertEqual(c['amount'],frozen['amount'])
            self.assertEqual(c["expected_alpha_sha256"],frozen["expected_alpha_sha256"])
            self.assertEqual(c['reference_renders'],1)
            self.assertEqual(c['accepted_prior_cases'],0)
            self.assertEqual(c['status'],'ready')
            self.assertEqual(c['observed'],frozen['observed'])

    def test_request_off_archive_and_repeat(self):
        case=prepare.create(23,manual=[119,550])
        self.assertEqual(case['status'],'ready')
        self.assertIsNone(case['request_id'])
        self.assertTrue(g.hit(case['observed'],[119,550]))
        next_case=prepare.create(23,request=0,after=['$8,362.01'])
        self.assertNotEqual(g.bag(next_case['amount']),g.bag('$8,362.01'))

    def test_failed_reference_is_ineligible(self):
        c=prepare.create(12,7,4)
        self.assertEqual(c['status'],'abstain at reference layout')
        self.assertEqual(c['reference_renders'],1)
        self.assertNotIn('expected_zlib_base64',c)
        with patch.object(verify,'build',side_effect=AssertionError),self.assertRaises(ValueError):
            verify.check(c,'revision')

    def test_frozen_mask_bound_to_scope(self):
        env=Reference()
        c=g.load(EX/'serif.json')
        verify.frozen_mask(c,env)
        self.assertEqual(env.calls,0)
        for key,bad in [('cairo','other'), ('profile_id',12), ('amount','$9,999.99'),
                        ('font_sha256',''),('expected_alpha_sha256','bad'),
                        ('target',[150,500]),('expected_zlib_base64','*')]:
            modified=copy.deepcopy(c)
            modified[key]=bad
            with self.assertRaises(ValueError):
                verify.frozen_mask(modified,env)

    def test_draft_and_revision(self):
        for key in ('serif','noto'):
            c=g.load(EX/(key+'.json'))
            env=Reference()
            for version in ('draft','revision'):
                observed,_=verify.check(c,version,env)
                saved=g.load(EX/(key+'_'+version+'.json'))
                for item in ['actual_alpha_sha256','expected_alpha_sha256','result','changed_pixels',
                             'first_changed_column','last_changed_column']:
                    self.assertEqual(observed[item],saved[item])
                self.assertEqual(observed['changed_pixels'],60 if (key,version)==('serif','draft') else 0)
            self.assertEqual(env.calls,0)

    def test_summary_collision(self):
        result, images=ambiguity.compare()
        self.assertEqual(result['different_pixels'],320)
        self.assertEqual(result['equal_coordinates'],17)
        self.assertFalse(np.array_equal(images[0],images[1]))
        self.assertEqual(result['output_sha256'][0],g.load(EX/'serif.json')['expected_alpha_sha256'])

    def test_unclipped_reference_reproduces_archive(self):
        m,x,y,_=g.old_data()
        totals=m['training_amounts']+g.load(g.INPUT/'audit_amounts.json')
        ref=Reference()
        for i in range(24):
            actual=np.array([measurements(ref.render(i,a)) for a in totals])
            np.testing.assert_array_equal(actual,np.vstack((x[i],y[i])))
        self.assertEqual(ref.calls,1152)

    def test_exported_runner(self):
        script=EX/'generated_invoice_test.py'
        self.assertEqual(script.read_text(),export(g.load(EX/'serif.json')))
        for variant,code,count in [('draft',1,60),('revision',0,0)]:
            p=subprocess.run([sys.executable,str(script),variant],capture_output=True,text=True,timeout=60)
            self.assertEqual(p.returncode,code,p.stderr)
            self.assertIn(f"{count} changed alpha pixels",p.stdout)

    def test_results_balance(self):
        data=g.load(RESULTS/'summary.json')
        with (RESULTS/'observations.csv').open(newline='') as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len(rows),14400)
        self.assertEqual(sum(int(row['rendered']) for row in rows),data['all_benchmark_reference_renders'])
        for label in ('archived','fresh'):
            for method in study.METHODS:
                sample=[r for r in rows if r['suite']==label and r['method']==method]
                self.assertEqual(len(sample),data[label][method]['tasks'])
                self.assertEqual(sum(int(r['hit']) for r in sample),data[label][method]['hits'])
                for r in sample:
                    if r['rendered']=='0':
                        self.assertEqual(r['hit'],'0')
                        continue
                    dx=abs(float(r['measured_edge'])-float(r['target_edge']))
                    da=abs(float(r['measured_ink'])-float(r['target_ink']))
                    self.assertEqual(int(r['hit']),int(dx<=1 and da<=.02*float(r['target_ink'])))


class IndependentAuditTests(TestCase):
    def test_blind_totals(self):
        folder = g.ROOT / "blind"
        summary = g.load(folder/"summary.json")
        with (folder/"audit.csv").open(newline="") as f:
            records = list(csv.DictReader(f))
        with (RESULTS/"extra_goals.csv").open(newline="") as f:
            amounts = list(csv.DictReader(f))
        ledger = {h: {g.bag(r['amount']) for r in amounts if int(r['profile'])==h} for h in range(24)}
        self.assertTrue(all(len(s)==24 for s in ledger.values()))
        self.assertEqual(len(records),2880)
        self.assertEqual(sum(int(r["planned"]) for r in records),summary["reference_renders"])
        for policy in study.METHODS:
            group=[row for row in records if row["method"]==policy]
            self.assertEqual(len(group),576)
            self.assertEqual(sum(int(r['novel_hit']) for r in group),
                             summary['policies'][policy]['novel_hit'])
            for row in group:
                same=g.bag(row["amount"]) in ledger[int(row["profile"])]
                self.assertEqual(int(row["same_composition"]),int(same))
                self.assertEqual(int(row["novel_hit"]),int(not same and row["layout_hit"]=="1"))

    def test_held_out_amounts_do_not_enter_proposal_inputs(self):
        from blind_check import anonymous_goals
        from tempfile import TemporaryDirectory
        source=RESULTS/'extra_goals.csv'
        with source.open(newline='') as f:
            data=list(csv.DictReader(f))
        for item in data:
            item['amount']='redacted'
        with TemporaryDirectory() as tmp:
            copied=Path(tmp)/"anonymous.csv"
            study.csv_out(copied,data)
            np.testing.assert_array_equal(anonymous_goals(copied),anonymous_goals(source))

    def test_typical_preflights(self):
        saved=g.load(EX/"typical_by_profile.json")
        self.assertEqual(len(saved),24)
        for profile,row in enumerate(saved):
            now=prepare.create(profile)
            self.assertEqual(now['amount'],row['amount'])
            self.assertEqual(now['status'],'ready')
            self.assertEqual(now['observed'],row['observed'])
            self.assertEqual(now['reference_renders'],1)
