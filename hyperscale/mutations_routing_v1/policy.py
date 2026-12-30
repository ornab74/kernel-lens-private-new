# SPDX-License-Identifier: GPL-2.0-only
"""Posthoc evidence routing, never repair approval beyond the fixture domain."""
def proven_equivalent(candidate):
 op,arg=candidate.get('operator'),candidate.get('argument')
 return (op==3 and arg==256) or (op in [4,5,9,10] and arg==0) or (op==6 and isinstance(arg,int) and 61<=arg<=256) or (op,arg) in [(7,16),(8,64),(11,11),(12,145)]

def route(edge,fault,fault_label,target,target_label,canonical_sha,known_families):
 def answer(action,reason):return dict(action=action,reason=reason,production_approved=False,model_prediction_used=False)
 if fault.get('family') not in known_families:return answer('request_additional_oracle_evidence','unknown_family')
 if fault.get('source_sha256')!=fault_label.get('source_sha256'):return answer('request_additional_oracle_evidence','fault_source_binding_missing')
 if target is None:
  if edge.get('target_source_sha256')!=canonical_sha:return answer('request_additional_oracle_evidence','unknown_canonical_source')
  target_sha=canonical_sha;trusted_source=True
 else:
  if target.get('family')!=fault['family'] or target.get('source_sha256')!=target_label.get('source_sha256') or target.get('source_sha256')!=edge.get('target_source_sha256'):return answer('request_additional_oracle_evidence','target_source_binding_missing')
  target_sha=target['source_sha256'];trusted_source=proven_equivalent(target)
 if target_sha==fault['source_sha256']:return answer('reject_no_op','identical_source')
 if target_label.get('violations',1)>0 or target_label.get('legitimate_control_violations',1)>0:return answer('reject_oracle_violation','residual_property_or_control_failure')
 if fault_label.get('violations',0)<=0:
  if proven_equivalent(fault):return answer('reject_no_observed_fault','registered_bounded_equivalence')
  return answer('request_additional_oracle_evidence','original_survivor_is_not_equivalence_proof')
 if not trusted_source:return answer('request_additional_oracle_evidence','target_survival_is_not_equivalence_proof')
 return answer('trusted_within_registered_fixture_domain','all_checks_and_registered_source_equivalence')
