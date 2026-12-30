#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Screen4096source specializations, then validate one experimental kernel patch."""
import argparse,csv,difflib,hashlib,json,os,random,re,runpy,shutil,statistics
import subprocess as sp,tempfile,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
LAB=HERE.parents[1]
PARENT=LAB.parent
OUT=Path('/workspace/output/kernel-system/hyperscale/optimization')
SCRATCH=Path('/workspace/scratch/kernel-system/hyperscale/optimization')
PATHS=['fs/proc/task_mmu.c','fs/seq_file.c','net/ipv4/proc.c']
PREFIX='void seq_put_decimal_ull_width('
FLAGS=['-std=gnu11','-O2','-Wall','-Werror','-fno-strict-aliasing','-fno-tree-vectorize','-fno-ipa-icf','-fno-toplevel-reorder','-no-pie','-fno-pie']
FEATURES=[f'pair_bit_{i}' for i in range(10)]+[f'digit_bit_{i}' for i in range(10)]+['bytes','instructions','branches','calls']
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def hashed(b):return hashlib.sha256(b).hexdigest()
def put(path,value):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);raw=json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n'
 if path.exists():assert path.read_text()==raw,'immutable record differs: '+str(path)
 else:path.write_text(raw)
def load(p):return json.loads(Path(p).read_text())
def body(s,prefix):
 start=s.index('\n'+prefix)+1;return s[start:s.index('\n}',start)+2]+'\n'
def masks():
 rng=random.Random(20261231);values={0,1023}
 while len(values)<64:values.add(rng.randrange(1024))
 v=sorted(values);return [(a,b) for a in v for b in v]
def source_material():
 files={p:(OUT/'inputs'/p).read_text() for p in [*PATHS,'lib/vsprintf.c']}
 checks=runpy.run_path(str(PARENT/'tests/decimal_cases.py'))
 fs=files['fs/seq_file.c'];vs=files['lib/vsprintf.c'];base=body(fs,PREFIX)
 assert body((PARENT/'notes/counter-samples/fs/seq_file.c').read_text(),PREFIX)==base,'release routine changed'
 common=checks['HEADER']+vs[vs.index('static const u16 decpair'):vs.index('#elif BITS_PER_LONG == 32',vs.index('static const u16 decpair'))]+'#endif\n'
 common+='__attribute__((noinline,noclone))\n'+body(vs,'int num_to_str(')
 for sig in ['static void seq_set_overflow(','int seq_write(','void seq_putc(','void __seq_puts(']:common+=body(fs,sig)
 common+='#define seq_puts __seq_puts\n'
 common+='typedef void (*printer)(struct seq_file *, const char *, unsigned long long, unsigned int);\n'
 with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
  root=Path(tmp)
  for p in PATHS:
   q=root/p;q.parent.mkdir(parents=True,exist_ok=True);q.write_text(files[p])
  for name in ['fieldmix','mib','smaps']:
   sp.run(['patch','--batch','--forward','--fuzz=0','-s','-p1','-i',PARENT/'patches'/(name+'.patch')],cwd=root,check=True)
  proposed={p:(root/p).read_text() for p in PATHS}
 optimized=body(proposed['fs/seq_file.c'],PREFIX)
 assert fs.replace(base,optimized)==proposed['fs/seq_file.c']
 return files,proposed,base,optimized,common
def specialized(template,a,b):
 s=template.replace('width <= 1 && num < 10',f'width <= 1 && num < 10 && (({a}U >> (unsigned int)num) & 1U)')
 s=s.replace('if (num < 10) {',f'if (num < 10 && (({b}U >> (unsigned int)num) & 1U)) {{')
 assert s!=template;return s
def c_program(base,template,common,order,meta=False):
 def define(code,name):return '__attribute__((noinline,noclone,aligned(64)))\n'+code.replace('seq_put_decimal_ull_width',name,1)
 if meta:
  code=specialized(template,1234567,7654321).replace('1234567U','pair_mask').replace('7654321U','digit_mask')
  functions=[define(base,'original'),define(base,'control'),define(template,'canonical'),define(code,'meta')];table=['meta']*4096
 else:
  functions=[define(base,'original'),define(base,'control'),define(template,'canonical')]+[define(specialized(template,a,b),f'candidate_{i}') for i,(a,b) in enumerate(masks())]
  if order=='reverse':functions=functions[::-1]
  table=[f'candidate_{i}' for i in range(4096)]
 harness=(HERE/'harness.c.in').read_text().replace('@LAYOUT@','1' if order=='reverse' else '0').replace('@FUNCTIONS@','\n'.join(functions)).replace('@TABLE@',','.join(table)).replace('@MASKS@',','.join('{%d,%d}'%x for x in masks()))
 return common+harness
def pack(rows):
 import struct
 return b''.join(struct.pack('<QI36s',int(n),int(w),d.encode()) for n,w,d in rows)
def case_split(name):
 return 'train' if name.startswith('base/') and '/network/' not in name and not name.endswith('/netstat') else 'heldout'
def freeze():
 OUT.mkdir(parents=True,exist_ok=True);SCRATCH.mkdir(parents=True,exist_ok=True)
 cases=load(OUT/'counter-inputs.json');train={k:v for k,v in cases.items() if case_split(k)=='train'};held={k:v for k,v in cases.items() if case_split(k)=='heldout'}
 assert train and held
 import platform,numpy,sklearn
 snapshots=OUT/'source-used';snapshots.mkdir(exist_ok=True)
 for source in [HERE/'search.py',HERE/'harness.c.in']:
  target=snapshots/source.name
  if target.exists():assert sha(target)==sha(source)
  else:shutil.copyfile(source,target)
 p=dict(recipe_version=2,seed=20261231,candidate_count=4096,parameter_pairs=masks(),
  semantics='Source candidates, not CVEs, independent behaviors or accepted kernel improvements.',
  source={p:sha(OUT/'inputs'/p) for p in [*PATHS,'lib/vsprintf.c']},patches={n:sha(PARENT/'patches'/(n+'.patch')) for n in ['fieldmix','mib','smaps']},
  code={p.name:sha(p) for p in [HERE/'search.py',HERE/'harness.c.in']},input_sha256=sha(OUT/'counter-inputs.json'),train_cases=sorted(train),heldout_cases=sorted(held),
  compiler=sp.check_output(['gcc','--version'],text=True).splitlines()[0],compiler_sha256=sha(shutil.which('gcc')),flags=FLAGS,
  numpy=numpy.__version__,sklearn=sklearn.__version__,platform=platform.platform(),machine=platform.machine(),benchmark_cpu=min(os.sched_getaffinity(0)),clock='CLOCK_THREAD_CPUTIME_ID',
  train_groups=3,train_calls=100000,train_layouts=['forward','reverse'],train_order='(candidate_id+group+layout_index)parity gives3original-first and3candidate-first per candidate across two layouts.',selection='Minimum pooled median training percentage cost; no kernel outcome used.',
  canonical='Separately compiled exact unmasked template. Masked candidate4095 remains a distinct implementation; winner export always matches its literal body. Fallback id-1 exports the exact canonical body.',
  validation_groups=8,validation_calls=200000,validation='Two complete Williams cycles per layout. Winner: aggregate median <-1%, no case >5% versus original or canonical. Else choose exact canonical id-1 experimentally; canonical eligibility separately requires aggregate <-1%, no case >5% versus original. Preserve all failures.',
  cost_model=dict(kind='DecisionTreeRegressor',max_depth=8,min_samples_leaf=8,random_state=20261231,features=FEATURES,
   split='SHA256(native-cost-holdout-v1:a:b) first8hex modulo4==0 is test. Other masks train. Same-family extracted-helper CPU cost, not whole-kernel cost.',comparators=['zero','training_mean']),
  source_oracle='All buffer bytes/count versus unchanged source; snprintf verifies successful states. Literal configurations plus sanitized runtime-mask dispatcher.',
  kernel_gate='Fresh matched kernel pairs, source identities, KUnit and output checks required before performance claim.')
 put(OUT/'PROTOCOL.json',p);print('FROZEN',sha(OUT/'PROTOCOL.json'),flush=True)
 return cases,train,held
def compile_all():
 material=source_material();files,proposed,base,template,common=material;builds={}
 for order in ['forward','reverse','meta']:
  folder=OUT/order;folder.mkdir(exist_ok=True);code=c_program(base,template,common,order,order=='meta');src=folder/'program.c';src.write_text(code);flags=list(FLAGS)
  if order=='meta':flags+=['-fsanitize=address,undefined','-fno-sanitize-recover=all','-fno-omit-frame-pointer']
  with (folder/'build.log').open('x') as log:sp.run(['gcc',*flags,'program.c','-o','measure'],cwd=folder,stdout=log,stderr=sp.STDOUT,check=True)
  with (folder/'check.json').open('x') as log:sp.run([folder/'measure','check'],stdout=log,env=dict(os.environ,ASAN_OPTIONS='detect_leaks=1:halt_on_error=1',UBSAN_OPTIONS='halt_on_error=1'),check=True)
  proof=load(folder/'check.json');assert proof['passed'] and proof['evaluations']==16781312 and proof['canonical_reference']==1
  builds[order]=dict(source=sha(src),binary=sha(folder/'measure'),checks=proof,flags=flags)
  print('COMPILED_AND_CHECKED',order,flush=True)
 put(OUT/'BUILDS.json',builds);return material
def binary_features():
 text=sp.check_output(['objdump','-d','--no-show-raw-insn',OUT/'forward/measure'],text=True)
 funcs={};current=None
 for line in text.splitlines():
  h=re.match(r'^([0-9a-f]+) <([^>]+)>:',line)
  if h:current=h.group(2);funcs[current]=[];continue
  row=re.match(r'^\s*[0-9a-f]+:\s+(.+)',line)
  if row and current:
   op=row.group(1).split('#')[0].strip()
   op=re.sub(r'\b[0-9a-f]+ <([^>]+)>',lambda m:'<'+re.sub(r'^candidate_\d+','self',m.group(1)) +'>',op)
   funcs[current].append(op)
 sizes={}
 for line in sp.check_output(['nm','-S',OUT/'forward/measure'],text=True).splitlines():
  v=line.split()
  if len(v)==4:sizes[v[3]]=int(v[1],16)
 rows=[]
 for i,(a,b) in enumerate(masks()):
  ops=funcs['candidate_'+str(i)];fingerprint=hashed('\n'.join(ops).encode())
  f=[(a>>k)&1 for k in range(10)]+[(b>>k)&1 for k in range(10)]+[sizes['candidate_'+str(i)],len(ops),sum(x.startswith('j') for x in ops),sum(x.startswith('call') for x in ops)]
  rows.append(dict(id=i,pair_mask=a,digit_mask=b,source_features=f,normalized_disassembly=fingerprint))
 put(OUT/'BINARY-FEATURES.json',dict(feature_names=FEATURES,rows=rows,unique_normalized_function_bodies=len({r['normalized_disassembly'] for r in rows}),
  scope='Addresses, local names and resolved targets normalized; immediates/mnemonics retained. Parameter uniqueness is not behavioral uniqueness.'))
 return rows
def train_timings(train):
 os.sched_setaffinity(0,{load(OUT/'PROTOCOL.json')['benchmark_cpu']})
 rows=sum([v for _,v in sorted(train.items())],[]);assert len(rows)<=8192
 actual={i:[] for i in range(4096)}
 for order in ['forward','reverse']:
  with (OUT/order/'train.csv').open('xb') as log:sp.run([OUT/order/'measure','train','100000','3'],input=pack(rows),stdout=log,check=True)
  parsed=list(csv.reader((OUT/order/'train.csv').open()));assert len(parsed)==4096*3
  assert {(int(v[0]),int(v[1])) for v in parsed}=={(i,g) for i in range(4096) for g in range(3)}
  for i,g,a,b,n,sa,sb,first in parsed:
   assert int(first)==((int(i)+int(g)+(order=='reverse'))&1)
   actual[int(i)].append(100*(int(b)/int(a)-1))
  print('TRAIN_TIMINGS',order,flush=True)
 scores=[dict(id=i,median_pct=statistics.median(v),blocks=v) for i,v in actual.items()]
 put(OUT/'TRAIN-SCORES.json',scores)
 best=min(scores,key=lambda r:(r['median_pct'],r['id']))
 put(OUT/'WINNER-BEFORE-HOLDOUT.json',dict(id=best['id'],masks=masks()[best['id']],median_training_pct=best['median_pct'],source='Fixed rule; reserved timings not executed yet',protocol_sha256=sha(OUT/'PROTOCOL.json')))
 return best['id'],scores
def validate(held,best):
 data={};records=[]
 for order in ['forward','reverse']:
  folder=OUT/order/'heldout';folder.mkdir()
  for name,rows in sorted(held.items()):
   target=folder/(name.replace('/','__')+'.csv')
   with target.open('xb') as log:sp.run([OUT/order/'measure','holdout','200000','8',str(best)],input=pack(rows),stdout=log,check=True)
   parsed=list(csv.reader(target.open()));assert len(parsed)==32
   groups={g:{} for g in range(8)}
   for g,i,ns,calls,switched in parsed:groups[int(g)][int(i)]=int(ns)
   assert all(set(v)=={0,1,2,3} for v in groups.values())
   for g,v in groups.items():records.append(dict(layout=order,case=name,group=g,control=100*(v[1]/v[0]-1),canonical=100*(v[2]/v[0]-1),winner=100*(v[3]/v[0]-1),winner_vs_canonical=100*(v[3]/v[2]-1)))
 for name in held:
  sample=[r for r in records if r['case']==name];data[name]={k:statistics.median(r[k] for r in sample) for k in ['control','canonical','winner','winner_vs_canonical']}
 aggregate={k:statistics.median(v[k] for v in data.values()) for k in ['control','canonical','winner','winner_vs_canonical']}
 regressions=[n for n,v in data.items() if v['winner']>5 or v['winner_vs_canonical']>5]
 eligible=aggregate['winner'] < -1 and not regressions
 canonical_eligible=aggregate['canonical'] < -1 and all(v['canonical']<=5 for v in data.values())
 chosen=best if eligible else -1;selected_eligible=eligible if chosen!=-1 else canonical_eligible
 put(OUT/'NATIVE-HOLDOUT.json',dict(per_case=data,aggregate_median_pct=aggregate,matched_blocks=records,winner=best,winner_eligible=eligible,canonical_eligible=canonical_eligible,selected_native_screen_pass=selected_eligible,review_cases=regressions,chosen_for_kernel=chosen,scope='Host CPU timing of extracted source and recorded counter mixes, not native kernel throughput. Canonical fallback remains experimental.'))
 return chosen,selected_eligible
def cost_model(features,scores):
 import numpy as np
 from sklearn.tree import DecisionTreeRegressor
 x=np.asarray([r['source_features'] for r in features],dtype=np.float32);y=np.asarray([r['median_pct'] for r in scores])
 test=np.asarray([int(hashed(('native-cost-holdout-v1:%d:%d'%(a,b)).encode())[:8],16)%4==0 for a,b in masks()]);assert test.any() and (~test).any()
 model=DecisionTreeRegressor(max_depth=8,min_samples_leaf=8,random_state=20261231).fit(x[~test],y[~test]);pred=model.predict(x[test]);tree=model.tree_
 serialized=dict(features=FEATURES,left=tree.children_left.tolist(),right=tree.children_right.tolist(),feature=tree.feature.tolist(),threshold=tree.threshold.tolist(),value=tree.value[:,0,0].tolist())
 put(OUT/'cost-model.json',serialized)
 def infer(row):
  node=0
  while serialized['left'][node]!=-1:node=serialized['left' if row[serialized['feature'][node]]<=serialized['threshold'][node] else 'right'][node]
  return serialized['value'][node]
 replay=np.asarray([infer(row) for row in x[test]]);assert np.array_equal(replay,pred)
 rows=[dict(id=int(i),actual=float(y[i]),prediction=float(p),zero=0.) for i,p in zip(np.flatnonzero(test),pred,strict=True)]
 put(OUT/'COST-MODEL-RESULTS.json',dict(train=int((~test).sum()),heldout=int(test.sum()),mae_pp=float(np.abs(pred-y[test]).mean()),zero_mae_pp=float(np.abs(y[test]).mean()),training_mean_mae_pp=float(np.abs(y[~test].mean()-y[test]).mean()),model_sha256=sha(OUT/'cost-model.json'),serialized_predictions_identical=True,predictions=rows,scope='Mask-holdout interpolation for extracted formatter CPU cost. Hyperparameters fixed before timing; not whole-kernel or unknown-transformation prediction.'))
def export_patch(files,proposed,base,template,chosen,eligible):
 selected=template if chosen==-1 else specialized(template,*masks()[chosen])
 proposed=dict(proposed);proposed['fs/seq_file.c']=files['fs/seq_file.c'].replace(base,selected);pieces=[]
 for p in PATHS:pieces.extend(difflib.unified_diff(files[p].splitlines(True),proposed[p].splitlines(True),fromfile='a/'+p,tofile='b/'+p))
 patch=OUT/'selected.patch';patch.write_text(''.join(pieces))
 for p in PATHS:
  target=OUT/'selected-source'/p;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(proposed[p])
 put(OUT/'SELECTION.json',dict(patch_sha256=sha(patch),source_paths=PATHS,selected_id=chosen,masks=[1023,1023] if chosen==-1 else masks()[chosen],implementation='exact_unmasked_canonical' if chosen==-1 else 'exact_literal_candidate',native_screen_pass=eligible,source={p:hashed(proposed[p].encode()) for p in PATHS},baseline_source={p:hashed(files[p].encode()) for p in PATHS},protocol_sha256=sha(OUT/'PROTOCOL.json'),scope='One experimental optimization stack, not4096 accepted improvements; kernel promotion requires independent gates.'))
def run():
 cases,train,held=freeze();material=compile_all();features=binary_features();best,scores=train_timings(train)
 print('WAITING_NATIVE_HOLDOUT_WINDOW',flush=True)
 while not (OUT/'ALLOW-HOLDOUT.json').exists():time.sleep(5)
 chosen,eligible=validate(held,best);cost_model(features,scores);export_patch(*material[:4],chosen,eligible)
 put(OUT/'COMPLETE.json',dict(protocol=sha(OUT/'PROTOCOL.json'),selection=sha(OUT/'SELECTION.json'),holdout=sha(OUT/'NATIVE-HOLDOUT.json'),cost_model=sha(OUT/'COST-MODEL-RESULTS.json')))
 print('COMPLETE',chosen,flush=True)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['run','freeze']);a=parser.parse_args()
 if a.phase=='freeze':freeze()
 else:run()
