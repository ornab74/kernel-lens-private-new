#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reaudit both native artifacts, all fresh pairs, source retention and learning."""
import csv,gzip,importlib.util,statistics,subprocess as sp,tempfile
from common import *
from evaluate_pair import response,differences

def source_learning():
 seed=PRIOR_OUTPUT/'source-learning/model.json.gz';initial=load(PRIOR_BUILDS/'cifs_release/identity.json')
 state=json.loads(gzip.decompress(seed.read_bytes()));check(state['image']==initial['image'] and state['config']==initial['config'],'wrong source-memory seed')
 save(OUT/'source-inputs/series.json',[dict(key='optimized',commit=None,patch_sha256=sha(OUT/'selected.patch'))])
 copy(PREVIOUS/'source_learning.py',OUT/'programs/report/source_learning.py')
 save(OUT/'source-learning-inputs.json',dict(seed_sha256=sha(seed),seed_image=state['image'],program_sha256=sha(PREVIOUS/'source_learning.py'),inputs_sha256=sha(OUT/'source-inputs/series.json')))
 folder=OUT/'source-learning'
 if not folder.exists():
  attempt=OUT/'source-learning.partial';check(not attempt.exists(),'partial source-memory update retained; review before rerun')
  with (WORK/'source-learning.log').open('a') as log:sp.run([sys.executable,PREVIOUS/'source_learning.py',BUILDS,attempt,'--seed',seed,'--inputs',OUT/'source-inputs'],stdout=log,stderr=sp.STDOUT,check=True)
  attempt.rename(folder)
 history=load(folder/'summary.json');check([r['build'] for r in history]==['base','optimized'],'source-memory order')
 final=json.loads(gzip.decompress((folder/'model.json.gz').read_bytes()))
 check(final['image']==load(BUILDS/'optimized/identity.json')['image'],'source-memory final image')
 return dict(initial_mappings=len(state['locations']),stored_mappings=len(final['locations']),current_verified=final['verified_current_entries'],historical_entries=final['historical_entry_count'],baseline_updates=history[0]['updated'],optimization_updates=history[1]['updated'],returning_observations=history[1]['tested'],wrong_line_predictions=history[1]['tested']-history[1]['exact_line'],model_sha256=sha(folder/'model.json.gz'),scope='Retrospective compiler-labelled location memory; not unseen-binary decompilation or security confidence')

def run():
 check((OUT/'execution-summary.json').exists(),'performance study not complete');snapshot('report',['report_pair.py'])
 for owner in ['build','evaluate','finish','gate']:
  for name,row in load(OUT/(owner+'-programs.json')).items():check(sha(Path(row['source']))==row['sha256']==sha(OUT/'programs'/owner/name),'executing program changed: '+name)
 protocol=load(OUT/'protocol.json');check(protocol==load(HERE/'protocol.json'),'protocol changed')
 jobs=[r['id'] for r in guest.cases() if r['id']!='noop'];check(len(jobs)==35 and sha(OUT/'cases.tsv')==sha(LAB/'guest/cases.tsv'),'panel changed')
 old=load(PRIOR_BUILDS/'cifs_release/identity.json');meta={k:load(BUILDS/k/'identity.json') for k in ['base','optimized']};pool=[]
 gate=OUT/'gates/selected-validation';gate_result=load(gate/'RESULTS.json');resume=load(OUT/'gates/resume-authorized.json');selection=load(OUT/'SELECTION.json')
 check(gate_result['status']=='passed' and gate_result['states']==5675670 and gate_result['no_sanitizer_diagnostics'] and resume['before_any_guest'] and resume['sanitizer_results_sha256']==sha(gate/'RESULTS.json'),'selected-source safety gate')
 gate_complete=load(gate/'COMPLETE.json');check(sha(gate/'COMPLETE.json')==resume['sanitizer_complete_sha256'] and sha(gate/'SHA256SUMS')==gate_complete['manifest_sha256'],'selected-source gate manifest identity')
 for line in (gate/'SHA256SUMS').read_text().splitlines():
  h,name=line.split('  ',1);check(sha(gate/name)==h,'selected-source gate raw evidence changed: '+name)
 check(gate_result['patch_sha256']==sha(OUT/'selected.patch') and gate_result['selection_sha256']==sha(OUT/'SELECTION.json'),'selected-source gate artifact binding')
 for key,field in [('base','baseline_source_sha256'),('optimized','selected_source_sha256')]:check({p:meta[key]['source'][p] for p in TARGETS}==gate_result[field],'selected-source gate kernel binding')
 check(meta['base']['image']==old['image'] and meta['base']['elf']==old['elf'] and meta['base']['config']==old['config'],'baseline differs from accepted fourteen-fix kernel')
 check(meta['base']['config']==meta['optimized']['config']==sha(BUILDS/'kernel.config'),'config differs')
 check(meta['optimized']['optimization_patch_sha256']==sha(OUT/'selected.patch') and meta['optimized']['text']!=meta['base']['text'],'optimization executable identity')
 check(sorted(p for p,h in meta['optimized']['source'].items() if meta['base']['source'][p]!=h)==TARGETS,'changed source scope')
 runtime=load(OUT/'runtime-before.json');check(runtime==load(RUNTIME/'runtime.json'),'runtime manifest differs')
 for name,h in runtime.items():check(sha(RUNTIME/name)==h,'retained runtime changed')
 for key,m in meta.items():
  check(sha(BUILDS/key/'bzImage')==m['image'] and sha(BUILDS/key/'symbols.json.gz')==m['symbol_table'] and sha(BUILDS/key/'make.log')==m['log'],'image/table/log differs')
  check(all(m['source'].get(p)==h for p,h in old['source'].items()),'retained security source changed')
  check(m['modules']==old['modules'],'module set differs')
  for p,h in m['modules'].items():check(sha(BUILDS/key/'modules'/p)==h,'module binary differs')
  for p,h in m['objects'].items():check(sha(BUILDS/key/p)==h,'object differs')
  for p in TARGETS:check(sha(OUT/'source'/key/p)==m['source'][p],'optimization source snapshot differs')
  with tempfile.TemporaryDirectory(prefix='kernel-opt-elf-',dir='/dev/shm') as t:
   root=Path(t);elf=root/'vmlinux';payload=root/'payload';text=root/'text'
   with elf.open('wb') as f:sp.run(['zstd','-q','-d','-c',BUILDS/key/'vmlinux.zst'],stdout=f,check=True)
   check(sha(elf)==m['elf'] and 'Build ID: '+m['build_id'] in sp.check_output(['readelf','-n',elf],text=True),'full ELF identity')
   with payload.open('wb') as f:sp.run(['bash',EXPANDED/'inputs/extract-vmlinux',BUILDS/key/'bzImage'],stdout=f,check=True)
   check(sha(payload)==m['payload'] and 'Build ID: '+m['build_id'] in sp.check_output(['readelf','-n',payload],text=True),'payload identity')
   for binary in [elf,payload]:sp.run(['objcopy','-O','binary','--only-section=.text',binary,text],check=True);check(sha(text)==m['text'],'executable text differs')
  contract=load(OUT/'security-contracts'/(key+'.json'));binding=load(BUILDS/key/'security-contract-binding.json')
  check(contract['passed']==40 and contract['masks']==[0,0,0,0] and contract['harness']==sha(OUT/'security-contracts/cases.c') and contract['binding_sha256']==sha(BUILDS/key/'security-contract-binding.json'),'retained contracts')
  check(all(m['source'].get(p)==h for p,h in binding['source'].items()),'retained source contract binding')
  for name in ['bzImage','vmlinux.zst']:pool.append(dict(build=key,file=name,path=str((BUILDS/key/name).resolve()),sha256=sha(BUILDS/key/name),bytes=(BUILDS/key/name).stat().st_size))
 units={key:trial(OUT/'kunit'/key,m['image'],'kunit',jobs) for key,m in meta.items()}
 for key,u in units.items():check(u.get('clock')=='instruction-driven, shift=1,align=off,sleep=off' and len(u['passed'])-len(u['suites'])==176 and len(u['suites'])==24 and len(u['skipped'])==1,'strict KUnit inventory')
 before=[trial(OUT/'measurements'/('p%02d-before'%n),meta['base']['image'],'measure',jobs) for n in range(1,8)];after=[trial(OUT/'measurements'/('p%02d-after'%n),meta['optimized']['image'],'measure',jobs) for n in range(1,8)]
 context={k:before[0][k] for k in ['qemu','qemu_sha256','firmware','runtime']}
 for b,a in zip(before,after,strict=True):
  check(b['checks']==a['checks'],'legitimate output changed')
  for row in [b,a]:check(all(row[k]==v for k,v in context.items()),'guest environment differs')
 for u in units.values():check(all(u[k]==context[k] for k in ['qemu','qemu_sha256','firmware']),'KUnit environment differs')
 check(sha(Path(shutil.which('qemu-system-x86_64')))==context['qemu_sha256'] and sha(Path(os.environ['QEMU_DATA'])/'qboot.rom')==context['firmware'],'retained emulator/firmware differs')
 results=load(OUT/'results.json');check(results['before']==meta['base']['image'] and results['after']==meta['optimized']['image'] and results['protocol']==sha(OUT/'protocol.json') and results['patch']==sha(OUT/'selected.patch'),'results scope')
 for j in jobs:
  for metric in ['kernel','total']:check(results['jobs'][j][metric]==response(differences(before,after,[j],metric)),'job arithmetic differs')
 for metric in ['kernel','total']:
  check(results['totals'][metric]==response(differences(before,after,jobs,metric)),'aggregate arithmetic differs')
  check(results['reporting'][metric]==response(differences(before,after,protocol['reporting_jobs'],metric)),'reporting subgroup differs')
 reviews=[j for j in jobs if any(results['jobs'][j][m]['median_pct']>2 for m in ['kernel','total'])];check(reviews==results['review_jobs'],'review list differs')
 prediction=load(OUT/'prediction.json');check(all(prediction[m]=={j:0.0 for j in jobs} for m in ['kernel','total']) and prediction['before']==meta['base']['image'] and prediction['after']==meta['optimized']['image'],'frozen control forecast differs')
 mae=statistics.mean(abs(results['jobs'][j]['kernel']['mean_pct']) for j in jobs);check(mae==results['zero_forecast_mae_mean7_pp'],'forecast score differs')
 learned=load(OUT/'learning.json');check(learned['hash']==digest({k:v for k,v in learned.items() if k!='hash'}) and learned['results_sha256']==sha(OUT/'results.json') and learned['forecast_sha256']==sha(OUT/'prediction.json') and learned['model']=={j:results['jobs'][j]['kernel'] for j in jobs},'response learning differs')
 summary=load(OUT/'execution-summary.json');check(summary['successful_performance_boots']==14 and summary['kunit_boots']==2 and not summary['reference_reused'],'fresh execution budget')
 source=source_learning();roots=[BUILDS,*[OUT/name for name in ['measurements','kunit','source','source-learning','security-contracts','programs','gates']]];logical=sum(p.stat().st_size for r in roots for p in r.rglob('*') if p.is_file());check(logical<200_000_000,'core experiment artifacts exceed200MB output budget')
 audit=dict(base_image=meta['base']['image'],optimized_image=meta['optimized']['image'],source_paths=TARGETS,patch_sha256=sha(OUT/'selected.patch'),config_sha256=meta['base']['config'],selected_native_id=selection['selected_id'],selection_implementation=selection['implementation'],native_screen_pass=selection['native_screen_pass'],experimental_fallback=not selection['native_screen_pass'],exact_selected_formatter_sanitizer_states=5675670,selected_native_sources_match_kernels=True,source_security_contracts=40,unchanged_documented_repair_source_files=len(old['source']),fresh_performance_boots=14,fresh_pairs=7,kunit_images=2,kunit_individual_cases_each=176,kunit_summaries_each=24,kunit_skips_each=1,all_output_checks_match=True,review_jobs=reviews,totals=results['totals'],reporting=results['reporting'],source_learning=source,measured_response_updates=1,null_forecast_mae_mean7_pp=mae,logical_core_artifact_bytes=logical,no_host_install=True,scope='Measured instruction costs on one known configuration and35 jobs; not native latency, unseen-workload generalization or production certification')
 save(OUT/'artifact-pool.json',dict(artifacts=pool));save(OUT/'audit.json',audit)
 with (OUT/'performance.csv').open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['job','kernel_median_pct','kernel_mean_pct','total_median_pct','kernel_lower_pairs','review'])
  for j in jobs:w.writerow([j,results['jobs'][j]['kernel']['median_pct'],results['jobs'][j]['kernel']['mean_pct'],results['jobs'][j]['total']['median_pct'],results['jobs'][j]['kernel']['lower_pairs'],j in reviews])
 selection_text=('The selected source cleared the separately frozen native eligibility screen.' if selection['native_screen_pass'] else 'The native screen did not clear its per-case eligibility rule. This kernel tests the exact unmasked canonical experimental fallback, not a successful winner from4096 candidates. A functional sanitizer pass is separate from a cost-eligibility pass.')
 paragraphs=['The exact fourteen-repair Linux6.12.122 baseline was reproduced byte for byte before applying one selected experimental optimization. Only fs/seq_file.c, net/ipv4/proc.c and fs/proc/task_mmu.c changed. Configuration and all recorded modules remain unchanged; all earlier documented repair source files retain their hashes. No host kernel was installed.',selection_text,
 'Before any new guest ran, the exact emitted formatter passed5,675,670 exhaustive ASAN/UBSAN states; all three validated source hashes match the compiled kernels. This gate covers finite formatter states, not MIB/smaps behavior. Both kernels passed176 configured KUnit individual cases with24 summaries and1 expected skip each. The same40 authored exact-source local-state security contracts pass for each image. These do not establish full failure-path, hardware or production coverage.',
 'Seven fresh concurrent matched guest pairs ran all35 normal jobs:14 performance boots, with no old workload samples reused. Every legitimate output check matched. The primary weighted aggregate kernel instruction median change is '+format(results['totals']['kernel']['median_pct'],'+.6f')+'%, with '+str(results['totals']['kernel']['lower_pairs'])+'/7 pairs lower. Kernel plus userspace changed '+format(results['totals']['total']['median_pct'],'+.6f')+'%. Ranges and all per-job values are retained in results.json and performance.csv.',
 'The predeclared14 reporting jobs changed '+format(results['reporting']['kernel']['median_pct'],'+.6f')+'% in kernel instructions and '+format(results['reporting']['total']['median_pct'],'+.6f')+'% in total. Jobs whose median kernel or total increase exceeded2%: '+(', '.join(reviews) or 'none')+'. QEMU instruction work is not native wall time, throughput or power; historical selection evidence is separate from this confirmation.',
 'The separately frozen native scalar candidate screen selected one patch; its candidate count is not a count of kernel builds, vulnerability fixes or verified whole-kernel improvements. A zero-change whole-kernel forecast was recorded only as a null control. Its mean-of-seven kernel response MAE is '+format(mae,'.9f')+' percentage points. One measured posterior update was saved after the experiment, without claiming causal generalization from a single optimization.',
 'Compiler-labelled source memory starts from '+str(source['initial_mappings'])+' stored mappings and records '+str(source['optimization_updates'])+' optimization updates, including '+str(source['wrong_line_predictions'])+' wrong line predictions before correction. Final stored/current/historical counts are '+str(source['stored_mappings'])+'/'+str(source['current_verified'])+'/'+str(source['historical_entries'])+'. This is retrospective location memory, not decompilation or security confidence. Exact executing programs, selection, raw records and full ELF/payload/text identities were checked.']
 (OUT/'REPORT.md').write_text('\n\n'.join(paragraphs)+'\n');save(OUT/'COMPLETE.json',dict(report=sha(OUT/'REPORT.md'),audit=sha(OUT/'audit.json'),performance=sha(OUT/'performance.csv'),results=sha(OUT/'results.json'),learning=sha(OUT/'learning.json')))
 print('COMPLETE full native-artifact/raw/model/source audit',json.dumps(audit,indent=2),flush=True)
if __name__=='__main__':run()
