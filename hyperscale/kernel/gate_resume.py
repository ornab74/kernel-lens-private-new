#!/usr/bin/env python3
"""Resume the held evaluator only after exact-source sanitizer and image binding."""
import signal,traceback
from common import *

def run():
 snapshot('gate',['gate_resume.py']);held=load(OUT/'gates/evaluator-held.json');gate=OPTIMIZATION/'selected-validation'
 while not (gate/'COMPLETE.json').exists() or not (OUT/'build-complete.json').exists():
  if (gate/'FAILURE.json').exists():raise RuntimeError('selected-source sanitizer rejected the candidate; evaluator remains held')
  log=WORK/'build.log'
  if log.exists() and 'Traceback (most recent call last)' in log.read_text():raise RuntimeError('kernel build failed; evaluator remains held')
  time.sleep(5)
 complete=load(gate/'COMPLETE.json');result=load(gate/'RESULTS.json');selection=load(OUT/'SELECTION.json')
 check(complete['status']=='complete' and result['status']=='passed' and complete['results_sha256']==sha(gate/'RESULTS.json'),'sanitizer gate incomplete')
 check(result['states']==5675670 and result['complete']+result['overflow']==result['states'] and result['no_sanitizer_diagnostics'] and result['all_frozen_inputs_unchanged'] and result['all_three_source_hashes_verified'] and result['patch_replay_fuzz0_matches_selected'],'selected-state coverage/binding gate')
 check(result['patch_sha256']==sha(OUT/'selected.patch')==selection['patch_sha256'] and result['selection_sha256']==sha(OUT/'SELECTION.json')==sha(OPTIMIZATION/'SELECTION.json'),'selected artifact differs from validated source')
 for key,field in [('base','baseline_source_sha256'),('optimized','selected_source_sha256')]:
  meta=load(BUILDS/key/'identity.json');check({p:meta['source'][p] for p in TARGETS}==result[field],'native gate source does not match compiled kernel: '+key)
  for p in TARGETS:check(sha(OUT/'source'/key/p)==result[field][p],'source snapshot differs from native gate')
 check(sha(gate/'SHA256SUMS')==complete['manifest_sha256'],'sanitizer manifest changed')
 for line in (gate/'SHA256SUMS').read_text().splitlines():
  h,name=line.split('  ',1);check(sha(gate/name)==h,'sanitizer evidence changed: '+name)
 for path in gate.rglob('*'):
  if path.is_file():copy(path,OUT/'gates/selected-validation'/path.relative_to(gate))
 process=Path('/proc')/str(held['pid']);check((process/'stat').read_text().split()[21]==held['process_start_ticks'],'held evaluator process identity changed')
 args=(process/'cmdline').read_bytes().split(b'\0');check(str(HERE/'evaluate_pair.py').encode() in args,'held process is not the evaluator')
 check(not (OUT/'kunit').exists() and not (OUT/'measurements').exists(),'VM work began before exact-source gate')
 save(OUT/'gates/resume-authorized.json',dict(evaluator_pid=held['pid'],process_start_ticks=held['process_start_ticks'],sanitizer_results_sha256=sha(gate/'RESULTS.json'),sanitizer_complete_sha256=sha(gate/'COMPLETE.json'),states=5675670,patch_sha256=result['patch_sha256'],before_source=result['baseline_source_sha256'],selected_source=result['selected_source_sha256'],before_any_guest=True,unix_ns=time.time_ns()))
 os.kill(held['pid'],signal.SIGCONT);print('RESUMED evaluator after exact selected-source sanitizer and kernel-source gate',flush=True)
if __name__=='__main__':
 try:run()
 except BaseException:
  (WORK/'gate-failure.txt').write_text(traceback.format_exc());raise
