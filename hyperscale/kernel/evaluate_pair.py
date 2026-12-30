#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fresh paired full-panel confirmation of the one frozen optimization."""
import concurrent.futures as cf,fcntl,json,statistics,subprocess as sp,tempfile
from common import *

def response(values):
 variance=max(statistics.variance(values)/len(values),.0001);posterior=1/(1/25+1/variance)
 return dict(pairs=values,mean_pct=statistics.mean(values),median_pct=statistics.median(values),range_pct=[min(values),max(values)],lower_pairs=sum(v<0 for v in values),posterior_mean_pct=posterior*statistics.mean(values)/variance,posterior_variance=posterior)
def differences(before,after,jobs,metric):
 def total(row):return sum(row['cases'][j]['kernel']+(row['cases'][j]['user'] if metric=='total' else 0) for j in jobs)
 return [100*(total(a)/total(b)-1) for b,a in zip(before,after,strict=True)]
def retained_contract(key):
 record=load(CONTRACTS/'cifs_release/probes.json');copy(CONTRACTS/'cifs_release/cases.c',OUT/'security-contracts/cases.c')
 with tempfile.TemporaryDirectory(prefix='fourteen-fix-contract-') as temporary:
  root=Path(temporary);copy(CONTRACTS/'cifs_release/cases.c',root/'cases.c');sp.run(record['command'],cwd=root,check=True,capture_output=True)
  check(sha(root/'cases')==record['binary'],'retained source fixture executable changed')
  result=sp.run([root/'cases'],text=True,capture_output=True,env=dict(os.environ,ASAN_OPTIONS='detect_leaks=1:halt_on_error=1',UBSAN_OPTIONS='halt_on_error=1'),check=True)
  check(not result.stderr and list(map(int,result.stdout.split()))==[0,0,0,0],'old security source contract failed')
 meta=load(BUILDS/key/'identity.json');binding=load(BUILDS/key/'security-contract-binding.json');check(all(meta['source'].get(n)==h for n,h in binding['source'].items()),'security source/image binding')
 save(OUT/'security-contracts'/(key+'.json'),dict(build=key,image=meta['image'],cases=40,passed=40,masks=[0,0,0,0],harness=record['harness'],binary=record['binary'],binding_sha256=sha(BUILDS/key/'security-contract-binding.json'),scope='Executed authored local-state properties from unchanged exact critical source'))
def unit(key,jobs):
 meta=load(BUILDS/key/'identity.json');folder=OUT/'kunit'/key
 if not (folder/'trial.json').exists():check(not folder.exists(),'partial KUnit evidence requires review');kunit_clock.boot(BUILDS/key/'bzImage',folder)
 data=trial(folder,meta['image'],'kunit',jobs);check(data.get('clock')=='instruction-driven, shift=1,align=off,sleep=off','KUnit clock')
 check(len(data['passed'])-len(data['suites'])==176 and len(data['suites'])==24 and len(data['skipped'])==1,'KUnit inventory changed')
 return data
def measure(item,jobs):
 block,role=item;key='base' if role=='before' else 'optimized';folder=OUT/'measurements'/('p%02d-%s'%(block,role));meta=load(BUILDS/key/'identity.json')
 if not (folder/'trial.json').exists():check(not folder.exists(),'partial measured evidence requires review');guest.boot(BUILDS/key/'bzImage',RUNTIME,folder,'measure',timeout=7200)
 data=trial(folder,meta['image'],'measure',jobs);check(data['runtime']==load(RUNTIME/'runtime.json'),'runtime manifest changed');return data
def run():
 OUT.mkdir(parents=True,exist_ok=True);lock=(OUT/'evaluate.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 snapshot('evaluate',['evaluate_pair.py','protocol.json','test_pipeline.py']);protocol=load(HERE/'protocol.json');save(OUT/'protocol.json',protocol)
 wait_json(OUT/'build-complete.json');meta={key:load(BUILDS/key/'identity.json') for key in ['base','optimized']}
 check(meta['base']['config']==meta['optimized']['config']==sha(BUILDS/'kernel.config'),'paired configuration differs')
 selection=load(OUT/'selection-binding.json');check(selection['patch_sha256']==sha(OUT/'selected.patch')==meta['optimized']['optimization_patch_sha256'] and selection['selection_sha256']==sha(OUT/'SELECTION.json'),'selection changed')
 jobs=[r['id'] for r in guest.cases() if r['id']!='noop'];check(len(jobs)==35,'fixed job panel changed')
 copy(LAB/'guest/cases.tsv',OUT/'cases.tsv');runtime=load(RUNTIME/'runtime.json')
 for name,h in runtime.items():check(sha(RUNTIME/name)==h,'runtime file changed')
 save(OUT/'runtime-before.json',runtime)
 save(OUT/'prediction.json',dict(protocol=sha(OUT/'protocol.json'),patch=sha(OUT/'selected.patch'),before=meta['base']['image'],after=meta['optimized']['image'],kernel={j:0.0 for j in jobs},total={j:0.0 for j in jobs},security_verdict=None,task='Frozen null control, not trained whole-kernel effect forecast'))
 for key in ['base','optimized']:retained_contract(key)
 with cf.ThreadPoolExecutor(2) as pool:list(pool.map(lambda key:unit(key,jobs),['base','optimized']))
 for start in range(1,8,2):
  tasks=[]
  for block in range(start,min(start+2,8)):
   for role in (['before','after'] if block%2 else ['after','before']):tasks.append((block,role))
  with cf.ThreadPoolExecutor(4) as pool:list(pool.map(lambda item:measure(item,jobs),tasks))
 before=[trial(OUT/'measurements'/('p%02d-before'%n),meta['base']['image'],'measure',jobs) for n in range(1,8)]
 after=[trial(OUT/'measurements'/('p%02d-after'%n),meta['optimized']['image'],'measure',jobs) for n in range(1,8)]
 for b,a in zip(before,after,strict=True):
  check(b['checks']==a['checks'],'legitimate output differs')
  check(all(b[k]==a[k] for k in ['qemu','qemu_sha256','firmware','runtime']),'execution environment differs')
 metrics={j:{m:response(differences(before,after,[j],m)) for m in ['kernel','total']} for j in jobs}
 totals={m:response(differences(before,after,jobs,m)) for m in ['kernel','total']};reporting={m:response(differences(before,after,protocol['reporting_jobs'],m)) for m in ['kernel','total']}
 reviews=[j for j in jobs if any(metrics[j][m]['median_pct']>2 for m in ['kernel','total'])]
 results=dict(before=meta['base']['image'],after=meta['optimized']['image'],protocol=sha(OUT/'protocol.json'),patch=sha(OUT/'selected.patch'),selection=sha(OUT/'SELECTION.json'),blocks=7,jobs=metrics,totals=totals,reporting=reporting,review_jobs=reviews,zero_forecast_mae_mean7_pp=statistics.mean(abs(metrics[j]['kernel']['mean_pct']) for j in jobs),scope='Seven fresh matched guest pairs; isolated35-job QEMU instruction counts, not native latency')
 save(OUT/'results.json',results)
 learned=dict(change=sha(OUT/'selected.patch'),results_sha256=sha(OUT/'results.json'),forecast_sha256=sha(OUT/'prediction.json'),model={j:metrics[j]['kernel'] for j in jobs},scope='One measured response history; no causal generalization or security-confidence claim')
 learned['hash']=digest(learned);save(OUT/'learning.json',learned)
 save(OUT/'execution-summary.json',dict(successful_performance_boots=14,fresh_pairs=7,kunit_boots=2,jobs_per_guest=35,reference_reused=False,source_security_contracts=40,measured_response_updates=1))
 print('COMPLETE fourteen performance boots, two fresh KUnit passes',totals,'reviews',reviews,flush=True)
if __name__=='__main__':run()
