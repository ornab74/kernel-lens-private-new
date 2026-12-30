#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Posthoc new-input evidence; no old oracle, label or model is rewritten."""
import argparse,gzip,hashlib,importlib.util,json,os,shutil,subprocess as sp,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
PARENT=Path('/workspace/output/kernel-system/hyperscale');BASE=PARENT/'mutations';ROUTER=PARENT/'mutations-routing-v1';OUT=PARENT/'mutations-refinement-v2'
OP_FILE=HERE.parent/'mutations/operators.py'
def check(v,message):
 if not v:raise AssertionError(message)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(p.read_text())
def rows(p):
 with gzip.open(p,'rt') as f:return [json.loads(s) for s in f]
def save(p,v):
 with p.open('x') as f:json.dump(v,f,indent=2,sort_keys=True);f.write('\n')
def inventory(p):return {f.relative_to(p).as_posix():sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
def code():return {f.name:sha(f) for f in HERE.iterdir() if f.is_file()}
def oracle(source):return hashlib.sha256('\n'.join(s for s in source.splitlines() if 'CHECK(' in s).encode()).hexdigest()
def canonical(p):return json.dumps(dict(family='tipc',parameters=p),sort_keys=True,separators=(',',':'))
def freeze():
 check(not OUT.exists(),'isolated new refinement root required');OUT.mkdir()
 original=rows(BASE/'scenarios.jsonl.gz');old={r['input_sha256']:r for r in original};tests=[];excluded=[]
 for m in [0,1,63,64,*range(65,94)]:
  required=16+4*m
  styles=[('exact',required,required)] if m<=64 else [('exact',required,required),('one_byte_short',required-1,required),('declared_mismatch',required,required-1),('oversize',required+1,required)]
  for style,available,declared in styles:
   p=dict(available_bytes=available,member_count=m,declared_bytes=declared);h=hashlib.sha256(canonical(p).encode()).hexdigest();prior=old.get(h)
   check(0<=available<=400 and 0<=m<=100 and 0<=declared<=500 and available<=512,'unchanged fixture domain cannot represent proposal')
   if m>64 and prior:excluded.append(dict(input_sha256=h,parameters=p,reason='already in v1'));continue
   if m<=64:check(prior is not None,'reused valid control must exist')
   tests.append(dict(id=len(tests),family='tipc',parameters=p,values=[available,m,declared,*([0]*7)],input_sha256=h,style=style,fresh=prior is None,legitimate_control=m<=64,modeled_required_payload_bytes=required,allocated_storage_bytes=512,prior_input_id=prior['id'] if prior else None))
 check(len({r['input_sha256'] for r in tests})==len(tests) and any(r['fresh'] and r['parameters']==dict(available_bytes=276,member_count=65,declared_bytes=276) for r in tests),'new distinguishing proposal available')
 with (OUT/'tests.jsonl').open('x') as f:
  for r in tests:f.write(json.dumps(r,sort_keys=True)+'\n')
 for name in ['canonical.c','meta.c']:shutil.copyfile(BASE/name,OUT/name)
 candidates=rows(BASE/'candidates.jsonl.gz');labels=rows(BASE/'full/labels.jsonl.gz')
 targets=[r for r in candidates if r['operator']==8 and 65<=r['argument']<=92]
 check(len(targets)==28 and all(labels[r['id']]['equivalence']=='survived_unproven' for r in targets if r['argument']<=91),'original27 survivor provenance')
 protocol=dict(version=2,posthoc=True,created_unix_ns=time.time_ns(),source_sha256=code(),operator_implementation_sha256=sha(OP_FILE),base_inventory=inventory(BASE),router_inventory=inventory(ROUTER),tests_sha256=sha(OUT/'tests.jsonl'),fresh_tests=sum(r['fresh'] for r in tests),reused_legitimate_controls=4,excluded_existing_boundary_vectors=excluded,target_source_sha256={str(r['argument']):r['source_sha256'] for r in targets},meta_thresholds=list(range(65,93)),literal_thresholds=[65,78,91,92],canonical_control=True,compiler_flags=load(BASE/'PROTOCOL.json')['compiler_flags'],sanitizer_environment=load(BASE/'PROTOCOL.json')['sanitizer_environment'],oracle_checks_sha256=oracle((OUT/'canonical.c').read_text()),generation='For members65..93 propose exact required length16+4m, one-byte-short availability, declared length minus1, and availability plus1. Exclude existing v1 vectors. Retain four explicitly reused valid controls0,1,63,64. No choices change after new outcomes.',unchanged_domain='Available0..400, members0..100, declared0..500;512 allocated zeroed local bytes. Existing valid_input, expected maximum64, monitored reads, guards and CHECKs unchanged.',old_model_metrics_sha256=sha(BASE/'model/RESULTS.json'),scope='Explicitly posthoc active local-state tests of generated TIPC threshold mutants, not network traffic, full member processing, CVEs, exploits, intent learning, model refitting or new heldout accuracy.')
 save(OUT/'PROTOCOL.json',protocol);(OUT/'PROTOCOL.sha256').write_text(sha(OUT/'PROTOCOL.json')+'\n');print(json.dumps(dict(protocol_sha256=sha(OUT/'PROTOCOL.json'),fresh=protocol['fresh_tests'],controls=4,tests=len(tests))),flush=True)
def verify():
 p=load(OUT/'PROTOCOL.json');check(sha(OUT/'PROTOCOL.json')==(OUT/'PROTOCOL.sha256').read_text().strip(),'proposal freeze')
 check(code()==p['source_sha256'] and sha(OP_FILE)==p['operator_implementation_sha256'],'code freeze')
 check(inventory(BASE)==p['base_inventory'] and inventory(ROUTER)==p['router_inventory'],'old artifacts changed')
 check(sha(OUT/'tests.jsonl')==p['tests_sha256'],'registered tests changed');return p
def executable(source,meta):
 if meta:source=source[:source.index('struct scenario_input {')]
 else:
  source=source[:source.index('int main(void)')];source=source.replace('static long params[10];','static long params[10];\nstatic unsigned mutation_operator;\nstatic unsigned long mutation_argument;')
 check(oracle(source)==load(OUT/'PROTOCOL.json')['oracle_checks_sha256'],'reviewed CHECKs changed')
 return source+(HERE/'driver.c.in').read_text()
def build(source,folder,p):
 folder.mkdir();(folder/'cases.c').write_text(source)
 with (folder/'compile.log').open('x') as f:sp.run([*p['compiler_flags'],str(folder/'cases.c'),'-o',str(folder/'cases')],stdout=f,stderr=sp.STDOUT,check=True)
 return dict(source_sha256=sha(folder/'cases.c'),binary_sha256=sha(folder/'cases'))
def execute_binary(folder,tests,commands,p):
 text=str(len(tests))+'\n'+''.join(' '.join(map(str,[r['id'],3,*r['values']]))+'\n' for r in tests)+''.join(f'{i} {op} {arg}\n' for i,op,arg in commands)
 (folder/'input.txt').write_text(text);start=time.perf_counter();result=sp.run([str(folder/'cases')],input=text,capture_output=True,text=True,env=dict(os.environ,**p['sanitizer_environment']))
 (folder/'stdout.txt').write_text(result.stdout);(folder/'stderr.txt').write_text(result.stderr)
 receipt=dict(input_sha256=sha(folder/'input.txt'),stdout_sha256=sha(folder/'stdout.txt'),stderr_sha256=sha(folder/'stderr.txt'),returncode=result.returncode,seconds=time.perf_counter()-start,commands=commands,binary_sha256=sha(folder/'cases'))
 save(folder/'execution.json',receipt);check(result.returncode==0 and not result.stderr,'runtime/domain/sanitizer failure; preserve evidence')
 masks={}
 for line,(expected,op,arg) in zip(result.stdout.splitlines(),commands,strict=True):
  ident,count,mask=line.split();check(int(ident)==expected and int(count)==len(tests) and len(mask)==2*((len(tests)+7)//8),'result identity');masks[expected]=bytes.fromhex(mask)
 return masks,receipt
def execute():
 p=verify();check(not (OUT/'RESULTS.json').exists(),'refinement executes once');start=time.perf_counter();tests=[json.loads(s) for s in (OUT/'tests.jsonl').read_text().splitlines()]
 spec=importlib.util.spec_from_file_location('frozen_mutation_operators',OP_FILE);operators=importlib.util.module_from_spec(spec);spec.loader.exec_module(operators)
 meta_identity=build(executable((OUT/'meta.c').read_text(),True),OUT/'meta',p)
 masks,meta_receipt=execute_binary(OUT/'meta',tests,[(0,0,0),*[(t,8,t) for t in p['meta_thresholds']]],p)
 canonical_identity=build(executable((OUT/'canonical.c').read_text(),False),OUT/'canonical',p);canonical_masks,canonical_receipt=execute_binary(OUT/'canonical',tests,[(0,0,0)],p)
 check(canonical_masks[0]==masks[0] and not any(masks[0]),'canonical oracle/control failure; no inference about mutants')
 literal=[]
 for threshold in p['literal_thresholds']:
  source=operators.materialize((OUT/'canonical.c').read_text(),8,threshold)
  check(hashlib.sha256(source.encode()).hexdigest()==p['target_source_sha256'][str(threshold)],'same concrete v1 source target')
  folder=OUT/('literal-%d'%threshold);identity=build(executable(source,False),folder,p);actual,receipt=execute_binary(folder,tests,[(threshold,0,0)],p)
  check(actual[threshold]==masks[threshold],'literal/meta target mismatch');literal.append(dict(threshold=threshold,identity=identity,execution=receipt,mask_sha256=hashlib.sha256(actual[threshold]).hexdigest()))
 old_candidates=rows(BASE/'candidates.jsonl.gz');old_labels=rows(BASE/'full/labels.jsonl.gz');old_edges=rows(BASE/'full/repair-assessments.jsonl.gz');byarg={r['argument']:r for r in old_candidates if r['operator']==8}
 receipts=[]
 for threshold in p['meta_thresholds']:
  candidate=byarg[threshold];mask=masks[threshold];failed=[r['id'] for r in tests if mask[r['id']//8]&(1<<(r['id']%8))]
  receipts.append(dict(threshold=threshold,candidate_id=candidate['id'],source_sha256=candidate['source_sha256'],old_violations=old_labels[candidate['id']]['violations'],old_equivalence=old_labels[candidate['id']]['equivalence'],new_test_violations=len(failed),fresh_violations=sum(tests[i]['fresh'] for i in failed),reused_legitimate_control_violations=sum(tests[i]['legitimate_control'] for i in failed),failed_test_ids=failed,new_mask_hex=mask.hex(),production_approved=False))
 with (OUT/'evidence-receipts.jsonl').open('x') as f:
  for r in receipts:f.write(json.dumps(r,sort_keys=True)+'\n')
 before=byarg[92];after=byarg[91];edge=next(e for e in old_edges if e['fault_id']==before['id'] and e['target_id']==after['id'] and e['role']=='neighbor_literal')
 check(edge['accepted_in_fixture'],'old apparent repair provenance');target=next(r for r in receipts if r['threshold']==91)
 result=dict(posthoc=True,tests=len(tests),fresh_tests=sum(r['fresh'] for r in tests),reused_legitimate_controls=4,canonical_violations=0,previous_unproven_survivors=27,previous_survivors_exposed=sum(r['threshold']<=91 and r['fresh_violations']>0 for r in receipts),survivors_still_unresolved=[r['threshold'] for r in receipts if r['threshold']<=91 and r['fresh_violations']==0],literal_meta_samples_matched=len(literal),new_meta_evaluations=len(tests)*29,new_canonical_evaluations=len(tests),new_literal_evaluations=len(tests)*len(literal),seconds_including_compile_and_execution=time.perf_counter()-start,falsepass_repair92_to91=dict(original_accepted_in_fixture=True,old_target_violations=old_labels[after['id']]['violations'],new_target_violations=target['new_test_violations'],additional_oracle_violation_found=target['fresh_violations']>0,production_approved=False),meta_identity=meta_identity,meta_execution=meta_receipt,canonical_identity=canonical_identity,canonical_execution=canonical_receipt,literal_results=literal,model_refits=0,old_model_scores_unchanged=True,oracle_checks_unchanged=True,scope=p['scope'])
 save(OUT/'RESULTS.json',result);verify()
 old_model=load(BASE/'model/RESULTS.json');save(OUT/'UNCHANGED-MODEL-SCORES.json',dict(old_model_results_sha256=sha(BASE/'model/RESULTS.json'),aggregate_by_regime=old_model['aggregate_by_regime'],not_rescored_or_refit=True))
 (OUT/'REPORT.md').write_text('# Posthoc boundary refinement v2\n\n'+p['scope']+'\n\n'+str(result['fresh_tests'])+' new parameter states plus4 explicitly reused valid controls were frozen before labels. Under the unchanged oracle, '+str(result['previous_survivors_exposed'])+' of27 previous unproven survivors are exposed by new evidence; the canonical control has0 violations. TIPC neighbor92→91 retains its old accepted-in-fixture result, but now has '+str(target['new_test_violations'])+' violations on the refinement inputs. Four separately compiled literal targets match meta-dispatch exactly.\n\nExisting validators and512-byte allocated storage represent the required276..388-byte states without changing intent. This executes extracted guard logic, not complete member processing or network paths. All v1/router artifacts and classifier scores remain unchanged. No new CVE, model accuracy win or production repair approval follows.\n')
 with (OUT/'SHA256SUMS').open('x') as f:
  for name,h in inventory(OUT).items():
   if name!='SHA256SUMS':f.write(h+'  '+name+'\n')
 save(OUT/'COMPLETE.json',dict(protocol_sha256=sha(OUT/'PROTOCOL.json'),results_sha256=sha(OUT/'RESULTS.json'),receipts_sha256=sha(OUT/'evidence-receipts.jsonl'),manifest_sha256=sha(OUT/'SHA256SUMS'),old_v1_and_router_artifacts_unchanged=True,posthoc=True));print(json.dumps({k:v for k,v in result.items() if k not in ['meta_execution','literal_results','canonical_execution']},indent=2),flush=True)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('action',choices=['freeze','execute']);args=parser.parse_args();globals()[args.action]()
