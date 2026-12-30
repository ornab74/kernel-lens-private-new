#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Frozen bounded mutation experiment; never a vulnerability or repair verdict."""
import argparse,collections,gzip,hashlib,json,os,platform,re,shutil,subprocess as sp,tempfile,time
from pathlib import Path
from operators import FAMILIES,SPECS,specifications,locations,materialize,meta_source,equivalent,features,sha_text
HERE=Path(__file__).resolve().parent
D=Path('/workspace/output/kernel-system');OLD=D/'throughput';OUT=D/'hyperscale/mutations'
BASE=OLD/'scenarios/v2/configuration-63/run/cases.c'
FLAGS=['gcc','-std=gnu11','-O2','-fsanitize=address,undefined','-fno-sanitize-recover=all','-fno-omit-frame-pointer','-no-pie','-Wall','-Werror','-Wno-unused-function','-Wno-unused-variable','-Wno-unused-but-set-variable','-Wno-unused-label','-Wno-clobbered']
ENV={'ASAN_OPTIONS':'detect_leaks=1:halt_on_error=1:quarantine_size_mb=16','UBSAN_OPTIONS':'halt_on_error=1'}
LIMIT=100*1024*1024
def check(x,message):
 if not x:raise AssertionError(message)
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(Path(p).read_text())
def rows(p):
 if str(p).endswith('.gz'):
  with gzip.open(p,'rt') as f:return [json.loads(line) for line in f]
 return [json.loads(line) for line in Path(p).read_text().splitlines()]
def save(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('x') as f:json.dump(v,f,indent=2,sort_keys=True);f.write('\n')
def write_rows(p,data):
 with Path(p).open('xb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0) as zipped:
  for r in data:zipped.write((json.dumps(r,sort_keys=True,separators=(',',':'))+'\n').encode())
def inventory(root):return {p.relative_to(root).as_posix():sha(p) for p in sorted(root.rglob('*')) if p.is_file()}
def code_inventory():return {p.name:sha(p) for p in sorted(HERE.iterdir()) if p.is_file()}
def oracle_hash(source):return sha_text('\n'.join(line for line in source.splitlines() if 'CHECK(' in line))
def budget():
 n=sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file());check(n<LIMIT,'new output budget exceeded');return n
def check_protocol():
 p=load(OUT/'PROTOCOL.json');check(sha(OUT/'PROTOCOL.json')==(OUT/'PROTOCOL.sha256').read_text().strip(),'protocol freeze')
 check(code_inventory()==p['source_code_sha256'],'code changed after freeze')
 for path,h in p['retained_inputs_sha256'].items():check(sha(Path(path))==h,'retained input changed '+path)
 for name,h in p['frozen_outputs_sha256'].items():check(sha(OUT/name)==h,'registered generated input changed '+name)
 return p
def executable_source(source,meta=False):
 if meta:source=meta_source(source)
 else:source=source.replace('static long params[10];','static long params[10];\nstatic unsigned mutation_operator;\nstatic unsigned long mutation_argument;')
 check(oracle_hash(source)==oracle_hash(BASE.read_text()),'reviewed CHECK statements changed')
 return source[:source.index('int main(void)')]+(HERE/'driver.c.in').read_text()
def compile_source(source,folder):
 folder.mkdir(parents=True,exist_ok=True);c=folder/'cases.c';c.write_text(source);start=time.perf_counter()
 with (folder/'compile.log').open('x') as log:sp.run([*FLAGS,str(c),'-o',str(folder/'cases')],stdout=log,stderr=sp.STDOUT,check=True)
 return dict(c_sha256=sha(c),binary_sha256=sha(folder/'cases'),compile_seconds=time.perf_counter()-start,compiler=sp.check_output(['gcc','--version'],text=True).splitlines()[0])
def joined_cases():
 result=[]
 for version in ['v2','v3']:
  inputs=rows(OLD/'scenarios'/version/'inputs.jsonl');observed={r['id']:r for r in rows(OLD/'scenarios'/version/'scenario-features.jsonl')}
  for r in inputs:
   label=observed[r['id']];check(r['input_sha256']==label['input_sha256'] and label['observed_fixed']==0,'reviewed input/label binding')
   result.append(dict(id=len(result),cohort=version,prior_id=r['id'],family=r['family'],parameters=r['parameters'],values=r['values'],input_sha256=r['input_sha256'],legitimate_control=r['kind']=='legitimate',prior_affected_property=label['observed_before']))
 check(len(result)==len({r['input_sha256'] for r in result})==24576,'canonical input union')
 return result
def freeze():
 check(not OUT.exists(),'isolated new output required');OUT.mkdir(parents=True)
 source=BASE.read_text();identity=load(BASE.parent.parent/'identity.json');check(sha(BASE)==identity['harness_sha256'],'reviewed exact source identity')
 candidates=[]
 for spec in specifications():
  index=spec['id'];f=spec['family']
  for arg in range(spec['minimum'],spec['maximum']+1):
   changed=materialize(source,index,arg);check(changed!=source and oracle_hash(changed)==oracle_hash(source),'real source change with frozen oracles')
   spans=[dict(start=a,end=b,before=old,after=__import__('operators').expression(index,arg)) for a,b,old in locations(source,index)]
   candidates.append(dict(id=len(candidates),family=f,operator=index,operator_name=spec['name'],argument=arg,source_sha256=sha_text(changed),base_source_sha256=sha(BASE),spans=spans,proven_bounded_equivalence=equivalent(index,arg),features=features('\n'.join(s['before'] for s in spans),'\n'.join(s['after'] for s in spans))))
 check(len(candidates)==len({r['source_sha256'] for r in candidates})==3072,'distinct materialized source candidates')
 cases=joined_cases();write_rows(OUT/'candidates.jsonl.gz',candidates);write_rows(OUT/'scenarios.jsonl.gz',cases)
 (OUT/'canonical.c').write_text(source);meta=executable_source(source,True);(OUT/'meta.c').write_text(meta)
 folds=[]
 for f in FAMILIES:folds.append(dict(name='family-'+f,regime='family',test_ids=[r['id'] for r in candidates if r['family']==f]))
 for spec in specifications():folds.append(dict(name='operator-%02d'%spec['id'],regime='operator',test_ids=[r['id'] for r in candidates if r['operator']==spec['id']]))
 folds.append(dict(name='source-digest',regime='digest',test_ids=[r['id'] for r in candidates if int(hashlib.sha256(('mutations-digest-20261231:'+r['source_sha256']).encode()).hexdigest()[:16],16)%5==0]))
 save(OUT/'SPLITS.json',folds)
 inputs=[BASE,BASE.parent/'cases',BASE.parent.parent/'identity.json',OLD/'scenarios/v2/inputs.jsonl',OLD/'scenarios/v3/inputs.jsonl',OLD/'scenarios/v2/scenario-features.jsonl',OLD/'scenarios/v3/scenario-features.jsonl']
 protocol=dict(version=1,created_unix_ns=time.time_ns(),source_code_sha256=code_inventory(),retained_inputs_sha256={str(p):sha(p) for p in inputs},frozen_outputs_sha256={n:sha(OUT/n) for n in ['candidates.jsonl.gz','scenarios.jsonl.gz','canonical.c','meta.c','SPLITS.json']},canonical_source_sha256=sha(BASE),reviewed_oracle_checks_sha256=oracle_hash(source),operators=specifications(),candidate_count=3072,scenarios_per_family=4096,fixture_scenarios=24576,compiler_flags=FLAGS,sanitizer_environment=ENV,pilot='Exactly operator minimum and maximum:24 configurations, each compared to a separately compiled literal source over4096 own-family states.',full='All3072 actual expression mutations through a compiled meta-mutant. Concrete source SHA and replacement spans retained; this is not3072 independently compiled kernels or binaries.',features='Ten static source-text/diff numbers only. IDs, family/operator/argument metadata, provenance, equivalence proofs and outcomes are excluded from classifier features.',model=dict(parameters=dict(max_depth=6,min_samples_leaf=8,class_weight='balanced',random_state=20261231),label='Any reviewed oracle violation on the4096 retained own-family states.',folds='Six leave-family-out,12 leave-operator-out, and a fixed source-digest holdout; no tuning after outcomes.',baselines=['always no change / survivor','training-only majority class'],prediction_role='Unverified research hypothesis; every repair requires compiled oracle execution.'),repair_rule='For each mutant compare no-change, exact known canonical reversal, and one neighboring literal (argument-1, or+1 at minimum), reusing identical source outcomes. Reject no text change, no observed fault, residual violations or legitimate-control failures. Passing is only scoped oracle acceptance; never a new discovered repair.',equivalence='Only listed algebraic/domain equivalences are proven. Zero violations without such proof is survival, not equivalence. Distinct source hashes need not imply independent behaviors.',budget_bytes=LIMIT,scope='Generated candidates in six authored allocated-state exact-source fixtures, not CVEs, zero-days, exploit packets, full-kernel endpoint execution, cryptographic work or production fixes. MPT zero-length fragment reachability remains unestablished.')
 save(OUT/'PROTOCOL.json',protocol);(OUT/'PROTOCOL.sha256').write_text(sha(OUT/'PROTOCOL.json')+'\n');print(json.dumps(dict(protocol_sha256=sha(OUT/'PROTOCOL.json'),candidates=len(candidates),cases=len(cases),bytes=budget())),flush=True)
def command_input(cases,commands,path):
 with path.open('x') as f:
  f.write(str(len(cases))+'\n')
  for r in cases:f.write(' '.join(map(str,[r['id'],FAMILIES.index(r['family']),*r['values']]))+'\n')
  for ident,family,op,arg in commands:f.write(f'{ident} {family} {op} {arg}\n')
def execute(binary,cases,commands,folder):
 folder.mkdir(parents=True,exist_ok=True);input_file=folder/'input.txt';command_input(cases,commands,input_file);start=time.perf_counter();observed={}
 with input_file.open() as stdin,(folder/'stderr.txt').open('x') as err,(folder/'stdout.txt.gz').open('xb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0) as output:
  process=sp.Popen([str(binary)],stdin=stdin,stdout=sp.PIPE,stderr=err,text=True,env=dict(os.environ,**ENV))
  for line,expected in zip(process.stdout,commands,strict=True):
   output.write(line.encode());ident,family,n,mask=line.split();ident,family,n=map(int,[ident,family,n]);check((ident,family)==expected[:2] and n==4096 and len(mask)==1024,'meta output identity')
   observed[ident]=bytes.fromhex(mask)
   if len(observed)%256==0:print('Observed',len(observed),'configurations',flush=True)
  check(process.wait()==0,'sanitizer/runtime failure; preserve diagnostics')
 elapsed=time.perf_counter()-start;check(not (folder/'stderr.txt').read_bytes(),'sanitizer diagnostics')
 input_hash=sha(input_file);input_file.unlink() # Exact stdin is reproducible from pinned cases/command records.
 meta=dict(commands=commands,scenario_evaluations=len(commands)*4096,seconds=elapsed,input_sha256=input_hash,binary_sha256=sha(binary),stdout_sha256=sha(folder/'stdout.txt.gz'),stderr_sha256=sha(folder/'stderr.txt'))
 save(folder/'execution.json',meta);return observed,meta
def pilot():
 p=check_protocol();check(not (OUT/'pilot').exists(),'pilot run once');folder=OUT/'pilot';folder.mkdir()
 meta=compile_source((OUT/'meta.c').read_text(),OUT/'compiled');save(OUT/'compiled/identity.json',meta)
 candidates=rows(OUT/'candidates.jsonl.gz');cases=rows(OUT/'scenarios.jsonl.gz')
 chosen=[r for r in candidates if r['argument'] in [specifications()[r['operator']-1]['minimum'],specifications()[r['operator']-1]['maximum']]];check(len(chosen)==24,'24 edge-value pilot')
 baseline,base_meta=execute(OUT/'compiled/cases',cases,[(10000+i,i,0,0) for i in range(6)],folder/'baseline')
 check(not any(any(mask) for mask in baseline.values()),'canonical baseline violates reviewed oracles')
 original_input=''.join(' '.join(map(str,[r['id'],FAMILIES.index(r['family']),*r['values']]))+'\n' for r in cases)
 original=sp.run([str(BASE.parent/'cases')],input=original_input,capture_output=True,text=True,env=dict(os.environ,**ENV),check=True)
 check(not original.stderr and len(original.stdout.splitlines())==24576,'retained original canonical execution')
 for line,r in zip(original.stdout.splitlines(),cases,strict=True):check(tuple(map(int,line.split()))==(r['id'],FAMILIES.index(r['family']),0),'original canonical baseline mismatch')
 with (folder/'original-canonical.stdout.gz').open('xb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0) as zipped:zipped.write(original.stdout.encode())
 commands=[(r['id'],FAMILIES.index(r['family']),r['operator'],r['argument']) for r in chosen]
 observed,run_meta=execute(OUT/'compiled/cases',cases,commands,folder/'meta')
 literal=[]
 for r in chosen:
  with tempfile.TemporaryDirectory(prefix='mutation-literal-',dir=OUT) as tmp:
   tmp=Path(tmp);source=materialize((OUT/'canonical.c').read_text(),r['operator'],r['argument']);check(sha_text(source)==r['source_sha256'],'materialized candidate identity')
   built=compile_source(executable_source(source),tmp/'build');got,execution=execute(tmp/'build/cases',cases,[(r['id'],FAMILIES.index(r['family']),0,0)],tmp/'run')
   check(got[r['id']]==observed[r['id']],'literal/meta semantic mismatch')
   literal.append(dict(candidate=r['id'],operator=r['operator'],argument=r['argument'],candidate_source_sha256=r['source_sha256'],**built,execution=execution,mask_sha256=hashlib.sha256(got[r['id']]).hexdigest()))
   print('Literal pilot matched',r['operator'],r['argument'],flush=True)
 save(folder/'PROOF.json',dict(passed=True,mutants=24,literal_compilations=len(literal),literal_results=literal,canonical_baseline=base_meta,original_canonical_binary_sha256=sha(BASE.parent/'cases'),original_canonical_evaluations=24576,original_canonical_all_passed=True,meta_execution=run_meta,all_literal_masks_equal_meta=True,oracle_checks_unchanged=True,code_sha256=code_inventory(),protocol_sha256=sha(OUT/'PROTOCOL.json')));check_protocol();print('PILOT PASSED',budget(),flush=True)
def failure_indices(mask):return [i for i in range(4096) if mask[i//8]&(1<<(i%8))]
def full():
 p=check_protocol();check(load(OUT/'pilot/PROOF.json')['passed'],'successful literal pilot required');check(not (OUT/'full').exists(),'full run once')
 folder=OUT/'full';folder.mkdir();candidates=rows(OUT/'candidates.jsonl.gz');cases=rows(OUT/'scenarios.jsonl.gz')
 observed,execution=execute(OUT/'compiled/cases',cases,[(r['id'],FAMILIES.index(r['family']),r['operator'],r['argument']) for r in candidates],folder/'execution')
 own_cases={f:[r for r in cases if r['family']==f] for f in FAMILIES};labels=[]
 for r in candidates:
  mask=observed[r['id']];failed=failure_indices(mask);own=own_cases[r['family']]
  check(not (r['proven_bounded_equivalence'] and failed),'claimed equivalence contradicted by oracle')
  labels.append(dict(id=r['id'],source_sha256=r['source_sha256'],family=r['family'],operator=r['operator'],oracle_killed=bool(failed),violations=len(failed),legitimate_control_violations=sum(own[i]['legitimate_control'] for i in failed),prior_affected_state_violations=sum(own[i]['prior_affected_property'] for i in failed),failure_mask_hex=mask.hex(),outcome_vector_sha256=hashlib.sha256(mask).hexdigest(),equivalence='proven_bounded' if r['proven_bounded_equivalence'] else ('not_equivalent_on_tested_state' if failed else 'survived_unproven')))
 write_rows(folder/'labels.jsonl.gz',labels)
 lookup={(r['operator'],r['argument']):r for r in candidates};byid={r['id']:r for r in labels};repairs=[]
 canonical_sha=sha(OUT/'canonical.c')
 for fault in candidates:
  f=byid[fault['id']];spec=specifications()[fault['operator']-1];arg=fault['argument']-1 if fault['argument']>spec['minimum'] else fault['argument']+1;neighbor=lookup[fault['operator'],arg]
  for role,target in [('no_change',fault),('known_canonical_reversal',None),('neighbor_literal',neighbor)]:
   target_label=byid[target['id']] if target else dict(violations=0,legitimate_control_violations=0)
   changed=not target or target['source_sha256']!=fault['source_sha256']
   reason='accepted_scoped_oracles' if changed and f['violations'] and not target_label['violations'] else ('textual_no_op' if not changed else ('no_observed_fault' if not f['violations'] else 'residual_oracle_violation'))
   repairs.append(dict(fault_id=fault['id'],role=role,target_id=target['id'] if target else None,target_source_sha256=target['source_sha256'] if target else canonical_sha,source_changed=changed,original_violations=f['violations'],remaining_violations=target_label['violations'],remaining_legitimate_control_violations=target_label['legitimate_control_violations'],accepted_in_fixture=reason=='accepted_scoped_oracles',reason=reason,outcomes_reused_by_exact_source_identity=True,production_approved=False))
 write_rows(folder/'repair-assessments.jsonl.gz',repairs)
 groups={}
 for f in FAMILIES:
  own=[r for r in labels if r['family']==f];groups[f]=dict(candidates=len(own),killed=sum(r['oracle_killed'] for r in own),proven_bounded_equivalent=sum(r['equivalence']=='proven_bounded' for r in own),survived_unproven=sum(r['equivalence']=='survived_unproven' for r in own),distinct_observed_outcome_vectors=len({r['outcome_vector_sha256'] for r in own}),legitimate_control_violations=sum(r['legitimate_control_violations'] for r in own))
 result=dict(unique_materialized_source_candidates=len(candidates),unique_candidate_source_hashes=len({r['source_sha256'] for r in candidates}),canonical_reference_sources=1,compiled_meta_binaries=1,pilot_literal_binaries_executed=24,pilot_literal_binaries_retained=0,mutants_killed=sum(r['oracle_killed'] for r in labels),mutants_proven_bounded_equivalent=sum(r['equivalence']=='proven_bounded' for r in labels),mutants_survived_unproven=sum(r['equivalence']=='survived_unproven' for r in labels),distinct_family_outcome_vectors=sum(r['distinct_observed_outcome_vectors'] for r in groups.values()),per_family=groups,actual_full_scenario_evaluations=3072*4096,full_execution_seconds=execution['seconds'],full_scenario_evaluations_per_second=3072*4096/execution['seconds'],repair_applications=len(repairs),repair_applications_by_role={role:dict(applications=sum(r['role']==role for r in repairs),accepted=sum(r['role']==role and r['accepted_in_fixture'] for r in repairs),oracle_passed=sum(r['role']==role and not r['remaining_violations'] for r in repairs)) for role in ['no_change','known_canonical_reversal','neighbor_literal']},unique_target_source_hashes=len({r['target_source_sha256'] for r in repairs}),unique_scoped_accepted_target_sources=len({r['target_source_sha256'] for r in repairs if r['accepted_in_fixture']}),fresh_repair_executions=0,repair_reuse='Repair edges reuse exact-source outcomes, not additional executions or independently discovered repairs.',zero_change_semantics='No-change repair edges preserve each mutant source. The classifier no-change baseline separately predicts no oracle-visible change for every mutant.',scope=p['scope'])
 save(folder/'RESULTS.json',result);check_protocol();print(json.dumps(result,indent=2),flush=True)
def fit():
 check_protocol();check((OUT/'full/RESULTS.json').exists(),'full labels required');check(not (OUT/'model').exists(),'model fit once')
 from model import run
 run(OUT)
def finish():
 p=check_protocol();check((OUT/'model/RESULTS.json').exists(),'serialized model evaluation required')
 used=OUT/'source-used';used.mkdir()
 for f in HERE.iterdir():
  if f.is_file():shutil.copyfile(f,used/f.name)
 result=load(OUT/'full/RESULTS.json');model=load(OUT/'model/RESULTS.json')
 text=['# Bounded source mutation experiment','',p['scope'],'',f"{result['unique_materialized_source_candidates']:,} distinct concrete source candidates were tested through one compiled meta-mutant against4,096 reviewed local states per family. Twenty-four separate edge-value literal compilations matched the meta-mutant bit-for-bit. They are candidate source mutations, not new CVEs, zero-days or kernel builds.",'',f"Killed: {result['mutants_killed']}; proven equivalent within the stated input domain: {result['mutants_proven_bounded_equivalent']}; surviving without an equivalence proof: {result['mutants_survived_unproven']}. Distinct observed family/outcome vectors: {result['distinct_family_outcome_vectors']}. Different source literals can have the same behavior on this finite test set.",'',f"Full meta execution performed {result['actual_full_scenario_evaluations']:,} evaluations in {result['full_execution_seconds']:.6f}s ({result['full_scenario_evaluations_per_second']:,.1f}/s), excluding compilation, pilot, model fitting and serialization. This measures native allocated-state fixtures, not kernel or application throughput.",'',f"The {result['repair_applications']:,} repair edges reuse outcomes for identical source identities; they are not additional executions. Exact canonical reversal reuses the known reviewed fix. No-change edges are rejected as textual no-ops, and residual violations or lack of an observed fault prevent acceptance. Passing is limited to these oracle states, not source correctness or production approval.",'','All classifier fold scores, including transfer failures and training-majority comparisons, are retained in model/RESULTS.json. Static features come only from changed kernel expressions, excluding oracle code and provenance/labels. Candidate operators and the model were frozen before the24-case pilot; no choices were changed after pilot or full outcomes. The pilot is not fresh held-out accuracy evidence.','',json.dumps(model['aggregate_by_regime'],indent=2),'','Survival is not proof of safety. Canonical-equivalence proofs are bounded by the unchanged fixture input domain. MPT fragments and ownership/error simulations do not establish full-kernel reachability or endpoint failure reproduction.']
 (OUT/'REPORT.md').write_text('\n'.join(text)+'\n')
 with (OUT/'SHA256SUMS').open('x') as f:
  for name,h in inventory(OUT).items():
   if name!='SHA256SUMS':f.write(h+'  '+name+'\n')
 save(OUT/'COMPLETE.json',dict(protocol_sha256=sha(OUT/'PROTOCOL.json'),full_result_sha256=sha(OUT/'full/RESULTS.json'),model_result_sha256=sha(OUT/'model/RESULTS.json'),manifest_sha256=sha(OUT/'SHA256SUMS'),bytes_before_complete=budget(),budget_bytes=LIMIT,pinned_retained_inputs_unchanged=True));print('COMPLETE',budget(),flush=True)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('action',choices=['freeze','pilot','full','fit','finish']);args=parser.parse_args();globals()[args.action]()
