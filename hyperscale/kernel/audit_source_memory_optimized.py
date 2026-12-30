#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Independent arithmetic replay of the separately produced two-build source memory."""
import argparse,collections,gzip,hashlib,json,re
from pathlib import Path
ROOT=Path('/workspace/output/kernel-system/hyperscale')
SEED=Path('/workspace/output/kernel-system/throughput/batch/source-learning/model.json.gz')
SEED_SHA='efe1977faea9e5fcf9a9bd52e6f59d1f9130f4c8be024c5e98500efb0dfb5c25'
def need(v,message):
 if not v:raise AssertionError(message)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(p.read_text())
def decoded(p):return json.loads(gzip.decompress(p.read_bytes()))
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest()
def run(evidence,builds,out):
 evidence,builds,out=Path(evidence),Path(builds),Path(out);folder=evidence/'source-learning'
 need((folder/'summary.json').is_file() and (folder/'model.json.gz').is_file(),'wait for atomically completed source-memory producer')
 receipt=load(evidence/'source-learning-inputs.json');series=load(evidence/'source-inputs/series.json')
 need(sha(SEED)==sha(folder/'initial-seed.json.gz')==receipt['seed_sha256']==SEED_SHA,'retained seed identity')
 need(series==[dict(key='optimized',commit=None,patch_sha256=sha(evidence/'selected.patch'))],'two-stage source input role')
 need(sha(evidence/'source-inputs/series.json')==receipt['inputs_sha256'],'producer series receipt')
 need(sha(evidence/'programs/report/source_learning.py')==receipt['program_sha256'],'executed producer snapshot')
 seed=decoded(folder/'initial-seed.json.gz');ids={key:load(builds/key/'identity.json') for key in ['base','optimized']};config=sha(builds/'kernel.config')
 need(seed['image']==ids['base']['image']==receipt['seed_image'] and seed['config']==config,'seed refers to exact baseline')
 memory={(n,b):place for n,b,place in seed['locations']};need(len(memory)==len(seed['locations'])==71304,'unambiguous71304-entry seed')
 history=load(folder/'summary.json');need([r['build'] for r in history]==['base','optimized'],'two-stage order')
 stages=[]
 for order,checkpoint in enumerate(history):
  key=checkpoint['build'];identity=ids[key];table=builds/key/'symbols.json.gz'
  need(identity['key']==key and identity['order']==order and identity['commit'] is None,'build identity role')
  need(identity['image']==sha(builds/key/'bzImage') and identity['config']==config,'exact image/config binding')
  need(sha(table)==identity['symbol_table'],'compiler table identity')
  rows=decoded(table);need(all(isinstance(r,list) and len(r)==4 and isinstance(r[0],str) and type(r[1]) is int and r[1]>0 and r[2] in ['T','t'] and isinstance(r[3],str) for r in rows),'symbol record schema')
  counts=collections.Counter((r[0],r[2]) for r in rows);features=[r[:3] for r in rows if counts[r[0],r[2]]==1]
  forecast={n+'|'+binding:memory.get((n,binding)) for n,size,binding in features};need(len(forecast)==len(features),'unambiguous prediction keys')
  forecast_digest=digest(forecast)
  # Current labels are joined only after this prior-memory forecast is frozen.
  labels={}
  for n,size,binding,place in rows:
   place=place.split(' (discriminator',1)[0];m=re.fullmatch(r'(.+):([0-9]+)',place)
   if counts[n,binding]==1 and m and m[1]!='??' and int(m[2])>0:labels[n,binding]=place
  pairs=[(memory[k],v) for k,v in labels.items() if k in memory];delta=[[*k,v] for k,v in sorted(labels.items()) if memory.get(k)!=v]
  delta_file=folder/(key+'-update.json.gz');expected=dict(build=key,image=identity['image'],features=len(features),labelled=len(labels),offers=sum(v is not None for v in forecast.values()),tested=len(pairs),exact_line=sum(a==b for a,b in pairs),exact_file=sum(a.rsplit(':',1)[0]==b.rsplit(':',1)[0] for a,b in pairs),updated=len(delta),initial_model=SEED_SHA,prediction_digest=forecast_digest,input_symbol_table=identity['symbol_table'],update_digest=sha(delta_file),method='Last verified location for a unique function name and binding',evaluation='Retrospective replay with target locations masked during prediction')
  need(checkpoint==expected==load(folder/(key+'.json')),'retrospective scores/predictions '+key)
  need(decoded(delta_file)==dict(build=key,image=identity['image'],changes=delta),'compiler delta content '+key)
  memory.update(labels);stages.append(dict(build=key,features=len(features),current_labels=len(labels),returning_observations=len(pairs),wrong_line_predictions=len(pairs)-expected['exact_line'],updates=len(delta),prediction_sha256=forecast_digest,input_table_sha256=sha(table),image=identity['image']))
 state=decoded(folder/'model.json.gz')
 need(state==dict(schema=1,image=ids['optimized']['image'],config=config,arch='x86_64',rule='unique function name and binding',locations=[[*k,v] for k,v in sorted(memory.items())],verified_current_entries=len(labels),historical_entry_count=len(set(memory)-set(labels))),'final current/historical checkpoint')
 summary=dict(initial_mappings=len(seed['locations']),stored_mappings=len(memory),current_verified=len(labels),historical_entries=len(set(memory)-set(labels)),baseline_updates=stages[0]['updates'],optimization_updates=stages[1]['updates'],returning_observations=stages[1]['returning_observations'],wrong_line_predictions=stages[1]['wrong_line_predictions'],model_sha256=sha(folder/'model.json.gz'))
 compared=False
 if (evidence/'COMPLETE.json').is_file():
  report=load(evidence/'audit.json')['source_learning'];need(all(report[k]==v for k,v in summary.items()),'completed report source summary');compared=True
 proof=dict(status='passed',**summary,stages=stages,seed_sha256=SEED_SHA,producer_snapshot_sha256=receipt['program_sha256'],source_inputs_receipt_sha256=sha(evidence/'source-learning-inputs.json'),summary_sha256=sha(folder/'summary.json'),current_targets_masked_for_all_forecasts=True,all_forecast_update_and_model_content_recomputed=True,completed_report_summary_checked=compared,audit_program_sha256=sha(Path(__file__)),kernel_execution=False,elf_decoded=False,model_refit=False,producer_artifacts_modified=False,scope='Retrospective last-location memory from compiler labels for two exact known images. Counts are mappings and repeated observations, not recovered source, learned intent, security confidence or performance gains. Exact-image lookup is a separate source-bound consumer.')
 out.parent.mkdir(parents=True,exist_ok=True)
 if out.exists():need(load(out)==proof,'existing independent proof differs')
 else:
  with out.open('x') as f:json.dump(proof,f,indent=2,sort_keys=True);f.write('\n')
 print(json.dumps(proof,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,default=ROOT/'kernel');p.add_argument('--builds',type=Path,default=Path('/workspace/scratch/kernel-system/hyperscale/builds'));p.add_argument('--out',type=Path,default=ROOT/'independent-audit/kernel-source-memory.json');a=p.parse_args();run(a.evidence,a.builds,a.out)
