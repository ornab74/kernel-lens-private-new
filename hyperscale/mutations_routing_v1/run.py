#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Separate posthoc routing proof; frozen mutation outcomes are never rewritten."""
import collections,gzip,hashlib,json,subprocess as sp,sys
from pathlib import Path
from policy import route,proven_equivalent
HERE=Path(__file__).resolve().parent
BASE=Path('/workspace/output/kernel-system/hyperscale/mutations')
OUT=BASE.parent/'mutations-routing-v1'
def check(ok,message):
 if not ok:raise AssertionError(message)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(p.read_text())
def rows(p):
 with gzip.open(p,'rt') as f:return [json.loads(s) for s in f]
def save(p,v):
 with p.open('x') as f:json.dump(v,f,indent=2,sort_keys=True);f.write('\n')
def inventory(p):return {f.relative_to(p).as_posix():sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
def run():
 check(not OUT.exists(),'new separate routing output required');OUT.mkdir()
 original=inventory(BASE);source={p.name:sha(p) for p in HERE.iterdir() if p.is_file()}
 data=rows(BASE/'candidates.jsonl.gz');labels=rows(BASE/'full/labels.jsonl.gz');edges=rows(BASE/'full/repair-assessments.jsonl.gz');model=load(BASE/'model/RESULTS.json')
 canonical=sha(BASE/'canonical.c');families=['devlink','segment','fou','tipc','rpl','mpt']
 check(len(data)==len(labels)==3072 and len(edges)==9216,'frozen dimensions')
 for c,l in zip(data,labels,strict=True):
  check(c['source_sha256']==l['source_sha256'] and c['family']==l['family'],'source label binding')
  mask=bytes.fromhex(l['failure_mask_hex']);check(sum(v.bit_count() for v in mask)==l['violations'],'complete mask count')
  check(proven_equivalent(c)==bool(c['proven_bounded_equivalence']),'independent bounded-equivalence allowlist')
 policy=dict(version=1,chronology='Posthoc policy after frozen mutation outcomes exposed the TIPC92->91 survivor gap. Not a new heldout model accuracy/calibration result.',base_complete_sha256=sha(BASE/'COMPLETE.json'),base_inventory_sha256=original,source_sha256=source,trust_rule='Source-bound canonical or registered bounded-equivalent target; changed source; observed original violation; zero retained property and legitimate-control failures. Trust only within registered fixture domain.',unproven_action='request_additional_oracle_evidence',no_op_action='reject_no_op',production_approved=False,model_predictions_used=False,retained_family_balanced_accuracy=model['aggregate_by_regime']['family']['model']['balanced_accuracy'],retained_operator_balanced_accuracy=model['aggregate_by_regime']['operator']['model']['balanced_accuracy'])
 save(OUT/'POLICY.json',policy)
 with (OUT/'tests.log').open('x') as log:sp.run([sys.executable,'-B','-m','unittest','-v','test_policy'],cwd=HERE,stdout=log,stderr=sp.STDOUT,check=True)
 decisions=[];special=[]
 for n,e in enumerate(edges):
  fault=data[e['fault_id']];fl=labels[e['fault_id']]
  target=data[e['target_id']] if e['target_id'] is not None else None
  tl=labels[e['target_id']] if target else dict(violations=0,legitimate_control_violations=0)
  check(e['target_source_sha256']==(target['source_sha256'] if target else canonical) and e['remaining_violations']==tl['violations'] and e['remaining_legitimate_control_violations']==tl['legitimate_control_violations'],'original repair matrix binding')
  decision=route(e,fault,fl,target,tl,canonical,families)
  row=dict(edge=n,fault_id=e['fault_id'],target_id=e['target_id'],role=e['role'],original_accepted_in_fixture=e['accepted_in_fixture'],original_reason=e['reason'],**decision)
  decisions.append(row)
  if fault['operator']==8 and fault['argument']==92 and target and target['argument']==91:
   check(e['accepted_in_fixture'] and row['action']=='request_additional_oracle_evidence','92->91 must retain old pass and route');special.append(row)
 check(len(special)==1,'unique92->91 neighbor edge')
 for e,r in zip(edges,decisions,strict=True):
  if r['action']=='trusted_within_registered_fixture_domain':
   check(e['accepted_in_fixture'],'router must not add a new acceptance')
   target=data[e['target_id']] if e['target_id'] is not None else None
   check(target is None or proven_equivalent(target),'no unresolved survivor trusted')
 check(sum(e['accepted_in_fixture'] for e in edges)==2848 and sum(r['action']=='trusted_within_registered_fixture_domain' for r in decisions)==2847,'retain2848 old passes, trust2847 domain-bound proofs')
 with (OUT/'routing.jsonl.gz').open('xb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0) as zipped:
  for r in decisions:zipped.write((json.dumps(r,sort_keys=True)+'\n').encode())
 summary=dict(version=1,posthoc=True,policy_sha256=sha(OUT/'POLICY.json'),original_accepted_in_fixture=2848,original_accepted_neighbor_repairs=8,routes=dict(collections.Counter(r['action'] for r in decisions)),trusted_neighbor_repairs=sum(r['role']=='neighbor_literal' and r['action']=='trusted_within_registered_fixture_domain' for r in decisions),special92_to91=special[0],all_original_acceptance_flags_retained=True,unresolved_survivors_never_trusted=True,family_balanced_accuracy_unchanged=policy['retained_family_balanced_accuracy'],operator_balanced_accuracy_unchanged=policy['retained_operator_balanced_accuracy'],new_accuracy_win=False,native_oracle_executions=0,model_fits=0,production_approvals=0,tests=10,tests_sha256=sha(OUT/'tests.log'),routing_sha256=sha(OUT/'routing.jsonl.gz'),scope='Posthoc fail-closed routing of existing finite-state evidence, not security certification or a new performance/model result.')
 save(OUT/'SUMMARY.json',summary)
 (OUT/'README.md').write_text('This explicitly posthoc wrapper preserves all frozen mutation v1 outcomes and model scores. Of2848 original scoped passes,2847 have canonical or registered bounded-equivalent targets; neighbor TIPC92→91 is routed for additional oracle evidence. All production approvals remain false. Family and operator transfer balanced accuracy remain '+str(summary['family_balanced_accuracy_unchanged'])+' and '+str(summary['operator_balanced_accuracy_unchanged'])+'. Ten policy controls passed; no native execution or fitting occurred. See POLICY.json, SUMMARY.json and routing.jsonl.gz.\n')
 check(inventory(BASE)==original,'frozen mutation v1 artifacts changed')
 check({p.name:sha(p) for p in HERE.iterdir() if p.is_file()}==source,'routing code changed after policy freeze')
 with (OUT/'SHA256SUMS').open('x') as f:
  for name,h in inventory(OUT).items():
   if name!='SHA256SUMS':f.write(h+'  '+name+'\n')
 save(OUT/'COMPLETE.json',dict(summary_sha256=sha(OUT/'SUMMARY.json'),manifest_sha256=sha(OUT/'SHA256SUMS'),base_artifacts_unchanged=True,posthoc=True))
 check(sum(p.stat().st_size for root in [BASE,OUT] for p in root.rglob('*') if p.is_file())<100*1024*1024,'combined output budget')
 print(json.dumps(summary,indent=2))
if __name__=='__main__':run()
