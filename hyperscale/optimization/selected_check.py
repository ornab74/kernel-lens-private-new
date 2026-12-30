#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Sanitize the exact emitted decimal formatter; never re-create its selection."""
import argparse,ast,hashlib,json,os,platform,shutil,subprocess as sp,time,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent
PARENT=HERE.parents[2]
DEFAULT_ROOT=Path('/workspace/output/kernel-system/hyperscale/optimization')
PATHS=['fs/proc/task_mmu.c','fs/seq_file.c','net/ipv4/proc.c']
PREFIX='void seq_put_decimal_ull_width('
EXPECTED_STATES=5675670

def check(ok,why):
 if not ok:raise AssertionError(why)
def sha(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def textsha(text):return hashlib.sha256(text.encode()).hexdigest()
def load(path):return json.loads(Path(path).read_text())
def save(path,data):
 with Path(path).open('x') as f:json.dump(data,f,indent=2,sort_keys=True,allow_nan=False);f.write('\n')
def body(text,prefix):
 anchor='\n'+prefix;check(text.count(anchor)==1,'unique exact function anchor '+prefix);start=text.index(anchor)+1
 return text[start:text.index('\n}',start)+2]+'\n'
def decimal_literals(path):
 found={}
 for node in ast.parse(path.read_text()).body:
  if isinstance(node,ast.Assign):
   for target in node.targets:
    if isinstance(target,ast.Name) and target.id in ['HEADER','MAIN']:found[target.id]=ast.literal_eval(node.value)
 check(set(found)=={'HEADER','MAIN'} and all(isinstance(v,str) for v in found.values()),'existing decimal oracle literals')
 return found

def run(root,wait=False):
 selection_file=root/'SELECTION.json'
 if wait and not selection_file.exists():
  print('WAITING_FOR_SELECTION',str(selection_file),flush=True)
  while not selection_file.exists():time.sleep(5)
 check(selection_file.is_file(),'SELECTION.json is required; use --wait to arm the gate')
 # Selection is written after all selected files; wait for a complete stable JSON record.
 for attempt in range(5):
  try:selection=load(selection_file);break
  except json.JSONDecodeError:
   if not wait or attempt==4:raise
   time.sleep(1)
 out=root/'selected-validation';check(not out.exists(),'run once in a fresh selected-validation directory');out.mkdir()
 shutil.copyfile(__file__,out/'script-used.py');script_hash=sha(out/'script-used.py');success=False
 try:
  check(platform.machine()=='x86_64','reviewed amd64 exact-source oracle')
  selection_hash=sha(selection_file);protocol=load(root/'PROTOCOL.json');protocol_hash=sha(root/'PROTOCOL.json')
  check(selection['protocol_sha256']==protocol_hash,'selected protocol identity')
  check(set(selection['source'])==set(PATHS) and set(selection['baseline_source'])==set(PATHS),'complete three-source selection scope')
  selected={p:sha(root/'selected-source'/p) for p in PATHS};baseline={p:sha(root/'inputs'/p) for p in PATHS}
  check(selected==selection['source'] and baseline==selection['baseline_source'],'all three selected/baseline source digests')
  check(all(protocol['source'][p]==baseline[p] for p in PATHS),'baseline release source digests')
  patch_hash=sha(root/'selected.patch');check(patch_hash==selection['patch_sha256'],'emitted patch digest')
  sourcefile=root/'inputs/lib/vsprintf.c';check(sha(sourcefile)==protocol['source']['lib/vsprintf.c'],'decimal helper source digest')
  tests=PARENT/'tests/decimal_cases.py';oracle=decimal_literals(tests);oracle_hash=sha(tests)
  fs=(root/'inputs/fs/seq_file.c').read_text();emitted=(root/'selected-source/fs/seq_file.c').read_text();before=body(fs,PREFIX);after=body(emitted,PREFIX)
  check(before!=after and fs.replace(before,after)==emitted,'emitted seq_file.c changes only the selected formatter body')
  vs=sourcefile.read_text();start=vs.index('static const u16 decpair');end=vs.index('#elif BITS_PER_LONG == 32',start)
  common=oracle['HEADER']+vs[start:end]+'#endif\n';common+='__attribute__((noinline,noclone))\n'+body(vs,'int num_to_str(')
  for prefix in ['static void seq_set_overflow(','int seq_write(','void seq_putc(','void __seq_puts(']:common+=body(fs,prefix)
  common+='#define seq_puts __seq_puts\n'
  code=common
  for name,part in [('before',before),('after',after)]:code+='__attribute__((noinline,noclone))\n'+part.replace('seq_put_decimal_ull_width',name,1)
  code+=oracle['MAIN'];generated=out/'cases.c';generated.write_text(code)
  flags=list(protocol['flags'])+['-g','-fsanitize=address,undefined','-fno-sanitize-recover=all','-fno-omit-frame-pointer']
  check(not any('NDEBUG' in flag for flag in flags),'oracle assertions enabled')
  command=['gcc',*flags,str(generated),'-o',str(out/'cases')]
  compiler_path=Path(shutil.which('gcc'));compiler_hash=sha(compiler_path);check(compiler_hash==protocol['compiler_sha256'],'frozen search compiler identity')
  environment=dict(os.environ,ASAN_OPTIONS='detect_leaks=1:halt_on_error=1',UBSAN_OPTIONS='halt_on_error=1')
  snapshots=out/'snapshots';snapshots.mkdir();shutil.copyfile(selection_file,snapshots/'SELECTION.json');shutil.copyfile(root/'selected.patch',snapshots/'selected.patch');shutil.copyfile(tests,snapshots/'decimal_cases.py')
  for rel in PATHS+['lib/vsprintf.c']:
   p=snapshots/'before'/rel;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/'inputs'/rel,p)
  for rel in PATHS:
   p=snapshots/'selected'/rel;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/'selected-source'/rel,p)
  # Independently bind every emitted source file to the emitted patch as well.
  replay=out/'patch-replay';replay.mkdir()
  for rel in PATHS:
   p=replay/rel;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/'inputs'/rel,p)
  patch_command=['patch','-d',str(replay),'--batch','--forward','--no-backup-if-mismatch','--fuzz=0','-p1','-i',str(root/'selected.patch')]
  with (out/'patch.stdout').open('xb') as stdout,(out/'patch.stderr').open('xb') as stderr:r=sp.run(patch_command,stdout=stdout,stderr=stderr)
  check(r.returncode==0,'emitted patch independent fuzz0 application');check({p:sha(replay/p) for p in PATHS}==selected,'patch replay equals all three emitted source hashes')
  metadata=dict(started_ns=time.time_ns(),selection_sha256=selection_hash,protocol_sha256=protocol_hash,selected_id=selection['selected_id'],implementation=selection.get('implementation'),patch_sha256=patch_hash,selected_source_sha256=selected,baseline_source_sha256=baseline,helper_sha256=sha(sourcefile),oracle_script_sha256=oracle_hash,oracle_main_sha256=textsha(oracle['MAIN']),oracle_header_sha256=textsha(oracle['HEADER']),before_body_sha256=textsha(before),selected_body_sha256=textsha(after),generated_c_sha256=sha(generated),script_sha256=script_hash,compiler=sp.check_output(['gcc','--version'],text=True).splitlines()[0],compiler_sha256=compiler_hash,command=command,patch_command=patch_command,sanitizer_environment={k:environment[k] for k in ['ASAN_OPTIONS','UBSAN_OPTIONS']},expected_states=EXPECTED_STATES,oracle='Unchanged existing decimal_cases.py exhaustive MAIN; every buffer byte/count versus original, snprintf for completed states.',scope='Finite extracted formatter states only. No timing, kernel build, kernel execution or validation of MIB/smaps behavior.')
  save(out/'INPUTS.json',metadata);save(out/'compile-command.json',dict(argv=command))
  with (out/'compile.stdout').open('xb') as stdout,(out/'compile.stderr').open('xb') as stderr:compiled=sp.run(command,stdout=stdout,stderr=stderr)
  check(compiled.returncode==0,'selected exact-source sanitizer compilation')
  binary_hash=sha(out/'cases');save(out/'BINARY.json',dict(binary_sha256=binary_hash,binary_bytes=(out/'cases').stat().st_size,generated_c_sha256=sha(generated),compiler_sha256=compiler_hash))
  with (out/'check.stdout').open('xb') as stdout,(out/'check.stderr').open('xb') as stderr:result=sp.run([str(out/'cases')],stdout=stdout,stderr=stderr,env=environment)
  check(result.returncode==0,'selected exhaustive sanitizer execution failed')
  check((out/'check.stderr').stat().st_size==0,'sanitizer or unexpected stderr diagnostics')
  counts=(out/'check.stdout').read_text().split();check(len(counts)==3,'unchanged exhaustive MAIN output schema');states,complete,overflow=map(int,counts)
  check(states==EXPECTED_STATES and complete>0 and overflow>0 and complete+overflow==states,'all exhaustive states accounted')
  check(sha(selection_file)==selection_hash and sha(root/'PROTOCOL.json')==protocol_hash and sha(root/'selected.patch')==patch_hash,'frozen selection/patch/protocol unchanged during validation')
  check({p:sha(root/'selected-source'/p) for p in PATHS}==selected and {p:sha(root/'inputs'/p) for p in PATHS}==baseline,'selected/baseline files unchanged during validation')
  check(sha(tests)==oracle_hash and sha(__file__)==script_hash and sha(sourcefile)==metadata['helper_sha256'],'oracle/script/helper unchanged during validation')
  record=dict(status='passed',selected_id=selection['selected_id'],implementation=selection.get('implementation'),states=states,complete=complete,overflow=overflow,selection_sha256=selection_hash,protocol_sha256=protocol_hash,patch_sha256=patch_hash,selected_source_sha256=selected,baseline_source_sha256=baseline,generated_c_sha256=sha(generated),binary_sha256=binary_hash,script_sha256=script_hash,compiler_sha256=compiler_hash,oracle_script_sha256=oracle_hash,oracle_main_sha256=textsha(oracle['MAIN']),all_three_source_hashes_verified=True,patch_replay_fuzz0_matches_selected=True,all_frozen_inputs_unchanged=True,compile_returncode=compiled.returncode,execution_returncode=result.returncode,stdout_sha256=sha(out/'check.stdout'),stderr_sha256=sha(out/'check.stderr'),no_sanitizer_diagnostics=True,no_timing=True,no_kernel_build=True,no_kernel_execution=True,scope=metadata['scope'])
  save(out/'RESULTS.json',record);success=True
  print(json.dumps(record,indent=2),flush=True)
 except BaseException as error:
  (out/'FAILURE.txt').write_text(traceback.format_exc());save(out/'FAILURE.json',dict(status='failed',error_type=type(error).__name__,error=str(error),script_sha256=script_hash,failure_ns=time.time_ns(),all_existing_logs_preserved=True));raise
 finally:
  with (out/'SHA256SUMS').open('x') as manifest:
   for path in sorted(out.rglob('*')):
    if path.is_file() and path.name!='SHA256SUMS':manifest.write(sha(path)+'  '+str(path.relative_to(out))+'\n')
  if success:save(out/'COMPLETE.json',dict(status='complete',results_sha256=sha(out/'RESULTS.json'),manifest_sha256=sha(out/'SHA256SUMS'),completed_ns=time.time_ns()))

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,default=DEFAULT_ROOT);parser.add_argument('--wait',action='store_true');args=parser.parse_args();run(args.root,args.wait)
