import unittest
from policy import route
class PolicyTests(unittest.TestCase):
 def setUp(self):
  self.fault=dict(family='tipc',operator=8,argument=92,source_sha256='fault')
  self.flabel=dict(source_sha256='fault',violations=1,legitimate_control_violations=0)
  self.target=dict(family='tipc',operator=8,argument=91,source_sha256='target')
  self.tlabel=dict(source_sha256='target',violations=0,legitimate_control_violations=0)
  self.edge=dict(target_source_sha256='target')
 def call(self):return route(self.edge,self.fault,self.flabel,self.target,self.tlabel,'canonical',['tipc'])
 def test_unproven_neighbor_is_routed(self):self.assertEqual(self.call()['action'],'request_additional_oracle_evidence')
 def test_known_canonical_requires_all_checks(self):
  self.assertEqual(route(dict(target_source_sha256='canonical'),self.fault,self.flabel,None,self.tlabel,'canonical',['tipc'])['action'],'trusted_within_registered_fixture_domain')
 def test_registered_equivalent_target_is_scoped(self):
  self.target['argument']=64;r=self.call();self.assertEqual(r['action'],'trusted_within_registered_fixture_domain');self.assertFalse(r['production_approved'])
 def test_no_op_rejected(self):
  self.target['source_sha256']=self.tlabel['source_sha256']=self.edge['target_source_sha256']='fault';self.assertEqual(self.call()['action'],'reject_no_op')
 def test_residual_property_failure_rejected(self):
  self.tlabel['violations']=1;self.assertEqual(self.call()['action'],'reject_oracle_violation')
 def test_legitimate_control_failure_rejected(self):
  self.target['argument']=64;self.tlabel['legitimate_control_violations']=1;self.assertEqual(self.call()['action'],'reject_oracle_violation')
 def test_unknown_family_is_routed(self):
  self.fault['family']='unseen';self.assertEqual(self.call()['action'],'request_additional_oracle_evidence')
 def test_forged_equivalence_claim_does_not_bypass(self):
  self.target['proven_bounded_equivalence']='a forged claim';self.assertEqual(self.call()['action'],'request_additional_oracle_evidence')
 def test_changed_target_binding_is_routed(self):
  self.target['argument']=64;self.tlabel['source_sha256']='changed';self.assertEqual(self.call()['action'],'request_additional_oracle_evidence')
 def test_original_unproven_survival_is_routed(self):
  self.flabel['violations']=0;self.target['argument']=64;self.assertEqual(self.call()['action'],'request_additional_oracle_evidence')
if __name__=='__main__':unittest.main()
