#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Restore the exact fourteen-fix baseline, then compile one frozen optimization."""
import fcntl,gzip,json,os,re,shutil,subprocess as sp,time
from common import *

def export(src,obj,canonical,key,old,selection,log):
 folder=BUILDS/(key+'.partial');check(not folder.exists(),'partial export retained; review before retry');folder.mkdir(parents=True)
 full=obj/'vmlinux';image=obj/'arch/x86/boot/bzImage';build_id=re.search(r'Build ID: (\w+)',sp.check_output(['readelf','-n',full],text=True)).group(1)
 if key=='base':
  check(sha(full)==old['elf'] and sha(image)==old['image'] and sha(obj/'.config')==old['config'],'restored fourteen-fix baseline is not byte-identical')
  for name in ['bzImage','vmlinux.zst','symbols.json.gz']:copy(PRIOR_BUILDS/'cifs_release'/name,folder/name,True)
  check(sha(folder/'symbols.json.gz')==old['symbol_table'],'prior compiler table changed')
 else:
  copy(image,folder/'bzImage');sp.run(['zstd','-q','-3','-T1',full,'-o',folder/'vmlinux.zst'],check=True)
  symbols=[]
  for line in sp.check_output(['nm','--defined-only','--print-size',full],text=True).splitlines():
   fields=line.split()
   if len(fields)==4 and fields[2] in ('T','t') and not fields[3].startswith('__pfx_') and int(fields[1],16):symbols.append([fields[3],int(fields[1],16),fields[2],fields[0]])
  symbols.sort(key=lambda r:r[-1]);labels=sp.run(['addr2line','-e',full],input=''.join(r[-1]+'\n' for r in symbols),text=True,capture_output=True,check=True).stdout.splitlines()
  with (folder/'symbols.json.gz').open('xb') as raw,gzip.GzipFile(mode='wb',fileobj=raw,filename='symbols.json',mtime=0) as z:z.write(json.dumps([r[:3]+[s.replace(str(canonical),'/kernel-lens')] for r,s in zip(symbols,labels,strict=True)],separators=(',',':')).encode())
 payload=canonical/'audit-payload';text=canonical/'audit-text'
 with payload.open('wb') as f:sp.run(['bash',src/'scripts/extract-vmlinux',image],stdout=f,check=True)
 check('Build ID: '+build_id in sp.check_output(['readelf','-n',payload],text=True),'boot payload build ID')
 sp.run(['objcopy','-O','binary','--only-section=.text',full,text],check=True);text_sha=sha(text)
 sp.run(['objcopy','-O','binary','--only-section=.text',payload,text],check=True);check(sha(text)==text_sha,'payload executable text differs')
 files=sorted(set(old['source'])|set(TARGETS));objects={}
 for name in sorted(set(old['objects'])|set(TARGET_OBJECTS)):
  objects[name]=sha(obj/name);copy(obj/name,folder/name)
 modules={p.relative_to(obj).as_posix():sha(p) for p in obj.rglob('*.ko')}
 check(modules==old['modules'],'unrequested module change')
 for name in modules:copy(obj/name,folder/'modules'/name)
 copy(log,folder/'make.log')
 meta=dict(key=key,order=0 if key=='base' else 1,commit=None,image=sha(image),elf=sha(full),build_id=build_id,payload=sha(payload),text=text_sha,config=sha(obj/'.config'),source={p:sha(src/p) for p in files},objects=objects,modules=modules,symbol_table=sha(folder/'symbols.json.gz'),log=sha(folder/'make.log'),parent_identity_sha256=sha(PRIOR_BUILDS/'cifs_release/identity.json'),optimization_patch_sha256=selection)
 for name in TARGETS:copy(src/name,OUT/'source'/key/name)
 contract=source_contract_binding(src,meta);save(folder/'security-contract-binding.json',contract);save(folder/'identity.json',meta)
 folder.rename(BUILDS/key);print('EXPORTED',key,meta['image'],flush=True);return meta

def run():
 WORK.mkdir(parents=True,exist_ok=True);OUT.mkdir(parents=True,exist_ok=True);BUILDS.mkdir(parents=True,exist_ok=True)
 lock=(WORK/'build.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);snapshot('build',['build_kernels.py'])
 rows=prior.inputs();old=load(PRIOR_BUILDS/'cifs_release/identity.json');cache=load(CACHE_DIR/'cache.json')
 check(old['image']=='51e141fe014b14f808d7817b0ec100f9898ae995a413012a736a6101e3afc7b8','wrong fourteen-fix starting point')
 check(sha(SOURCE_ARCHIVE)==cache['source_archive']==prior.previous.BASE,'source archive changed')
 check(sha(CACHE_DIR/'objects.tar.zst')==cache['cache_sha256'],'compiler cache changed')
 check(sha(Path(shutil.which('gcc')))==cache['compiler_sha256'] and sha(Path(shutil.which('ld')))==cache['linker_sha256'],'toolchain changed')
 pool=load(PRIOR_OUTPUT/'artifact-pool.json')
 for name in ['bzImage','vmlinux.zst']:
  row=next(r for r in pool['artifacts'] if r['build']=='cifs_release' and r['file']==name);check(sha(PRIOR_BUILDS/'cifs_release'/name)==row['sha256'],'accepted baseline artifact changed')
 canonical=Path(cache['canonical_work']);check(str(canonical).startswith('/dev/shm/'),'build must remain memory-backed');canonical.mkdir();src=canonical/'linux-6.12.122';obj=canonical/'objects';obj.mkdir()
 sp.run(['tar','-xJf',SOURCE_ARCHIVE,'--no-same-owner','-C',canonical],check=True)
 with (WORK/'prefix.log').open('xb') as log:
  for row in prior.previous.PREFIX+prior.previous.SERIES:prior.previous.apply(src,row,log)
  for row in rows:sp.run(['patch','-d',src,'--batch','--forward','--no-backup-if-mismatch','--fuzz=0','-p1','-i',prior.CANDIDATES/(row['key']+'.patch')],stdout=log,stderr=sp.STDOUT,check=True)
 check(all(sha(src/name)==h for name,h in old['source'].items()),'fourteen-fix source differs')
 source_contract_binding(src);sp.run(['tar','--zstd','-xf',CACHE_DIR/'objects.tar.zst','--no-same-owner','-C',obj],check=True);check(sha(obj/'.config')==old['config'],'restored config differs')
 env=dict(os.environ)
 for key in ('ARCH','CROSS_COMPILE','KCONFIG_CONFIG','KBUILD_OUTPUT','KBUILD_EXTMOD','KCFLAGS','KAFLAGS','O','LOCALVERSION','MAKEFLAGS'):env.pop(key,None)
 env.update(KBUILD_BUILD_USER='lab',KBUILD_BUILD_HOST='offline',KBUILD_BUILD_VERSION='1',KBUILD_BUILD_TIMESTAMP='2026-12-24 00:00:00 UTC',LC_ALL='C')
 flags=f'-fdebug-prefix-map={canonical}=/kernel-lens';command=['make','-C',str(src),'O='+str(obj),'ARCH=x86_64','KCFLAGS='+flags,'KAFLAGS='+flags,'-j4','bzImage','modules']
 started=time.monotonic()
 with (WORK/'base.make.log').open('xb') as log:sp.run(command,env=env,stdout=log,stderr=sp.STDOUT,check=True)
 base=export(src,obj,canonical,'base',old,None,WORK/'base.make.log');copy(obj/'.config',BUILDS/'kernel.config');save(BUILDS/'base/timing.json',dict(make_and_export_seconds=round(time.monotonic()-started,3),scope='Make and export after source/cache extraction and fourteen-patch application; not full end-to-end build time'))
 print('WAITING selected.patch and SELECTION.json',flush=True);selection=wait_json(OPTIMIZATION/'SELECTION.json')
 while not (OPTIMIZATION/'selected.patch').exists():time.sleep(5)
 patch=OPTIMIZATION/'selected.patch';check(sha(patch)==selection['patch_sha256'],'selected patch digest mismatch')
 changed=sorted(set(re.findall(r'^\+\+\+ b/(\S+)',patch.read_text(),re.M)));check(changed==TARGETS==sorted(selection['source_paths']),'optimization source scope differs')
 check(not (set(changed)&set(old['source'])),'optimization touches a retained vulnerability source')
 copy(patch,OUT/'selected.patch');copy(OPTIMIZATION/'SELECTION.json',OUT/'SELECTION.json');save(OUT/'selection-binding.json',dict(patch_sha256=sha(patch),selection_sha256=sha(OUT/'SELECTION.json'),source_paths=changed,before_source_sha256={p:sha(src/p) for p in changed}))
 started=time.monotonic()
 with (WORK/'optimized.make.log').open('xb') as log:
  sp.run(['patch','-d',src,'--batch','--forward','--no-backup-if-mismatch','--fuzz=0','-p1','-i',OUT/'selected.patch'],stdout=log,stderr=sp.STDOUT,check=True)
  source_contract_binding(src);check(all(sha(src/name)==h for name,h in old['source'].items()),'old repair source altered')
  sp.run(command,env=env,stdout=log,stderr=sp.STDOUT,check=True)
 optimized=export(src,obj,canonical,'optimized',old,sha(patch),WORK/'optimized.make.log')
 check(optimized['config']==base['config'] and optimized['text']!=base['text'],'configuration or executable identity')
 check(sorted(p for p,h in optimized['source'].items() if base['source'][p]!=h)==TARGETS,'unexpected source change')
 save(BUILDS/'optimized/timing.json',dict(patch_make_export_seconds=round(time.monotonic()-started,3)))
 save(OUT/'build-complete.json',dict(base=sha(BUILDS/'base/identity.json'),optimized=sha(BUILDS/'optimized/identity.json'),old_fourteen_source_preserved=True,contracts_retained=40,optimization_patch_sha256=sha(OUT/'selected.patch'),no_pgo_or_crypto_changes=True))
 print('COMPLETE source-bound base and optimized kernels',flush=True)
if __name__=='__main__':run()
