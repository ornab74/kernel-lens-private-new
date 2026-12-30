#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exact-image compiler-labelled lookup limited to three emitted source files."""
import argparse,collections,gzip,hashlib,json,os,re,shutil,tempfile
from pathlib import Path,PurePosixPath
TARGETS=['fs/proc/task_mmu.c','fs/seq_file.c','net/ipv4/proc.c']
DEFAULT_BUILDS=Path('/workspace/scratch/kernel-system/hyperscale/builds')
DEFAULT_OPT=Path('/workspace/output/kernel-system/hyperscale/optimization')
DEFAULT_EVIDENCE=Path('/workspace/output/kernel-system/hyperscale/kernel')
DEFAULT_OUT=Path('/workspace/output/kernel-system/hyperscale/kernel-source-lookup')
def checked(value,message):
 if not value:raise ValueError(message)
def sha(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(raw):return hashlib.sha256(raw).hexdigest()
def load(path):
 path=Path(path);checked(path.is_file(),'required completed evidence is absent: '+str(path));return json.loads(path.read_text())
def source_path(name):
 checked(isinstance(name,str) and bool(name) and name in TARGETS,'unsupported source path')
 p=PurePosixPath(name);checked(not p.is_absolute() and name==p.as_posix() and all(v not in ['.','..'] for v in p.parts),'unsupported source path');return name
def selection_sources(builds,optimization,evidence=None):
 builds,optimization=Path(builds),Path(optimization);ids={key:load(builds/key/'identity.json') for key in ['base','optimized']}
 for order,key in enumerate(['base','optimized']):
  m=ids[key];checked(m['key']==key and m['order']==order and m['commit'] is None,'build role mismatch')
  checked(m['config']==sha(builds/'kernel.config'),'configuration digest mismatch')
  checked(m['image']==sha(builds/key/'bzImage'),'recorded image digest mismatch')
 checked(ids['base']['config']==ids['optimized']['config'],'configuration differs between stages')
 checked(set(ids['base']['source'])==set(ids['optimized']['source']) and set(TARGETS)<=set(ids['base']['source']),'build source scope mismatch')
 checked(sorted(p for p,h in ids['base']['source'].items() if h!=ids['optimized']['source'][p])==TARGETS,'changed source scope differs from three selected files')
 selection=load(optimization/'SELECTION.json');protocol=load(optimization/'PROTOCOL.json')
 checked(sorted(selection['source_paths'])==TARGETS and sorted(selection['source'])==TARGETS and sorted(selection['baseline_source'])==TARGETS,'selection source scope mismatch')
 checked(selection['protocol_sha256']==sha(optimization/'PROTOCOL.json'),'selection protocol digest mismatch')
 patch=optimization/'selected.patch';checked(sha(patch)==selection['patch_sha256']==ids['optimized']['optimization_patch_sha256'],'selection patch digest mismatch')
 checked(ids['base']['optimization_patch_sha256'] is None,'baseline unexpectedly has an optimization patch')
 checked(sorted(re.findall(r'^\+\+\+ b/(\S+)',patch.read_text(),re.M))==TARGETS,'unsupported patch source scope')
 content={}
 for key,folder,field in [('base','inputs','baseline_source'),('optimized','selected-source','source')]:
  content[key]={}
  for name in TARGETS:
   source_path(name);raw=(optimization/folder/name).read_bytes();h=digest(raw)
   checked(h==selection[field][name]==ids[key]['source'][name],'source digest mismatch: '+key+'/'+name)
   if key=='base':checked(h==protocol['source'][name],'baseline protocol source digest mismatch')
   content[key][name]=raw
 if evidence is not None:
  evidence=Path(evidence);checked(sha(evidence/'SELECTION.json')==sha(optimization/'SELECTION.json'),'kernel selection copy changed')
  checked(sha(evidence/'selected.patch')==selection['patch_sha256'],'kernel patch copy changed');binding=load(evidence/'selection-binding.json')
  checked(binding['selection_sha256']==sha(evidence/'SELECTION.json') and binding['patch_sha256']==selection['patch_sha256'] and binding['source_paths']==TARGETS and binding['before_source_sha256']==selection['baseline_source'],'kernel selection binding mismatch')
  for key in ['base','optimized']:
   for name in TARGETS:checked(sha(evidence/'source'/key/name)==digest(content[key][name]),'kernel source snapshot changed')
 return ids,selection,content
def lookup(image,symbol,builds=DEFAULT_BUILDS,optimization=DEFAULT_OPT,evidence=None,radius=2):
 image,builds,optimization=Path(image),Path(builds),Path(optimization)
 checked(type(radius) is int and 0<=radius<=10,'unsupported context radius');checked(isinstance(symbol,str) and bool(symbol),'symbol is absent or ambiguous')
 image_hash=sha(image);matches=[]
 for key in ['base','optimized']:
  p=builds/key/'identity.json'
  if p.is_file() and load(p)['image']==image_hash:matches.append(key)
 checked(len(matches)==1,'binary must match exactly one recorded image')
 ids,selection,content=selection_sources(builds,optimization,evidence);key=matches[0];meta=ids[key]
 compressed=(builds/key/'symbols.json.gz').read_bytes();checked(digest(compressed)==meta['symbol_table'],'symbol table digest mismatch')
 table=json.loads(gzip.decompress(compressed));checked(all(isinstance(r,list) and len(r)==4 and isinstance(r[0],str) and type(r[1]) is int and r[1]>0 and r[2] in ['T','t'] and isinstance(r[3],str) for r in table),'invalid compiler symbol table')
 records=[r for r in table if r[0]==symbol];checked(len(records)==1,'symbol is absent or ambiguous')
 location=records[0][3].split(' (discriminator',1)[0];match=re.fullmatch(r'/kernel-lens/linux-6\.12\.122/(.+):([0-9]+)',location)
 checked(match is not None and int(match[2])>0,'no verified compiler source location');name=source_path(match[1]);line=int(match[2])
 raw=content[key][name];lines=raw.decode(errors='replace').splitlines();checked(line<=len(lines),'compiler line outside source')
 return dict(build=key,image=image_hash,build_id=meta['build_id'],recorded_elf_sha256=meta['elf'],config=meta['config'],symbol_table_sha256=meta['symbol_table'],selection_sha256=sha(optimization/'SELECTION.json'),patch_sha256=selection['patch_sha256'],selection_id=selection.get('selected_id'),selection_implementation=selection.get('implementation'),native_screen_pass=selection.get('native_screen_pass'),lookup_does_not_approve_optimization=True,symbol=symbol,path=name,line=line,source_sha256=digest(raw),supported_source_paths=TARGETS,kernel_selection_snapshot_verified=evidence is not None,verified_by='Exact recorded image/configuration, compiler-labelled symbol table, selection and emitted source hashes',context=[dict(line=i+1,text=lines[i]) for i in range(max(0,line-1-radius),min(len(lines),line+radius))],scope='Compiler-labelled lookup for these three known source files only. No decompilation or learned-memory proof; recorded ELF identity is not redecoded by this consumer.')
def checks(builds=DEFAULT_BUILDS,optimization=DEFAULT_OPT,evidence=DEFAULT_EVIDENCE,out=DEFAULT_OUT):
 builds,optimization,out=Path(builds),Path(optimization),Path(out);checked(not out.exists(),'new separate lookup output required')
 before={str(p):sha(p) for p in [builds/'kernel.config',optimization/'SELECTION.json',optimization/'selected.patch',optimization/'PROTOCOL.json',*[builds/key/name for key in ['base','optimized'] for name in ['identity.json','symbols.json.gz','bzImage']],*[optimization/folder/name for folder in ['inputs','selected-source'] for name in TARGETS]]}
 positives={key:lookup(builds/key/'bzImage','seq_put_decimal_ull_width',builds,optimization,evidence) for key in ['base','optimized']}
 checked(all(r['path']=='fs/seq_file.c' for r in positives.values()),'wrong requested compiler source');negative=[]
 def rejects(name,callback,reason):
  try:callback()
  except ValueError as e:checked(reason in str(e),'wrong rejection reason for '+name);negative.append(dict(name=name,reason=str(e)))
  else:raise AssertionError('accepted '+name)
 with tempfile.TemporaryDirectory(prefix='optimized-lookup-controls-') as tmp:
  root=Path(tmp);unknown=root/'unknown.bin';unknown.write_bytes(b'unrecorded image');image=builds/'optimized/bzImage'
  rejects('unknown image',lambda:lookup(unknown,'seq_put_decimal_ull_width',builds,optimization,evidence),'exactly one recorded image')
  rejects('missing symbol',lambda:lookup(image,'kernel_lens_missing_symbol_986214',builds,optimization,evidence),'absent or ambiguous')
  table=json.loads(gzip.decompress((builds/'optimized/symbols.json.gz').read_bytes()));counts=collections.Counter(r[0] for r in table);ambiguous=min(n for n,c in counts.items() if c>1)
  rejects('ambiguous symbol',lambda:lookup(image,ambiguous,builds,optimization,evidence),'absent or ambiguous')
  rejects('unsupported compiler source path',lambda:lookup(image,'smb2_reconnect_server',builds,optimization,evidence),'unsupported source path')
  changed=root/'builds';changed.mkdir();shutil.copyfile(builds/'kernel.config',changed/'kernel.config')
  for key in ['base','optimized']:
   folder=changed/key;folder.mkdir();shutil.copyfile(builds/key/'identity.json',folder/'identity.json')
   try:os.link(builds/key/'bzImage',folder/'bzImage')
   except OSError:shutil.copyfile(builds/key/'bzImage',folder/'bzImage')
  (changed/'optimized/symbols.json.gz').write_bytes(b'altered compiler table')
  rejects('changed symbol table',lambda:lookup(image,'seq_put_decimal_ull_width',changed,optimization,evidence),'symbol table digest mismatch')
  changed_opt=root/'optimization';changed_opt.mkdir()
  for name in ['SELECTION.json','PROTOCOL.json','selected.patch']:shutil.copyfile(optimization/name,changed_opt/name)
  for folder in ['inputs','selected-source']:
   for name in TARGETS:
    path=changed_opt/folder/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(optimization/folder/name,path)
  with (changed_opt/'selected-source/fs/seq_file.c').open('ab') as f:f.write(b'\n/* changed */\n')
  rejects('changed emitted source',lambda:lookup(image,'seq_put_decimal_ull_width',builds,changed_opt,evidence),'source digest mismatch')
 checked({p:sha(Path(p)) for p in before}==before,'original lookup inputs changed');out.mkdir()
 (out/'lookup.json').write_text(json.dumps(positives['optimized'],indent=2,sort_keys=True)+'\n')
 proof=dict(passed=True,positive_lookups=positives,negative_controls=negative,total_checks=8,source_program_sha256=sha(Path(__file__)),input_sha256=before,original_inputs_unchanged=True,kernel_execution=False,elf_decoded=False,source_memory_used=False,scope=positives['optimized']['scope'])
 (out/'checks.json').write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n')
 (out/'COMPLETE.json').write_text(json.dumps(dict(lookup_sha256=sha(out/'lookup.json'),checks_sha256=sha(out/'checks.json'),program_sha256=sha(Path(__file__))),indent=2,sort_keys=True)+'\n');print(json.dumps(proof,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
 q=sub.add_parser('lookup');q.add_argument('image',type=Path);q.add_argument('symbol');q.add_argument('--radius',type=int,default=2)
 q=sub.add_parser('checks');q.add_argument('--out',type=Path,default=DEFAULT_OUT)
 for q in sub.choices.values():
  q.add_argument('--builds',type=Path,default=DEFAULT_BUILDS);q.add_argument('--optimization',type=Path,default=DEFAULT_OPT);q.add_argument('--evidence',type=Path,default=DEFAULT_EVIDENCE)
 a=p.parse_args()
 if a.mode=='lookup':print(json.dumps(lookup(a.image,a.symbol,a.builds,a.optimization,a.evidence,a.radius),indent=2))
 else:checks(a.builds,a.optimization,a.evidence,a.out)
