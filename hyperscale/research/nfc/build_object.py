#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile only the affected NFC object in a private source/config branch."""
import hashlib,json,os,shutil,struct,subprocess as sp,tempfile,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
OUT=Path('/workspace/output/kernel-system/hyperscale/research/nfc/kernel-object')
ARCHIVE=Path('/workspace/scratch/kernel/linux-6.12.123.tar.xz')
CONFIG=Path('/workspace/scratch/kernel-system/throughput/builds/kernel.config')
ORIGINAL=Path('/workspace/scratch/kernel-system/linux-6.12.123/net/nfc/llcp_core.c')
EXPECTED='392e4f76ff9c70efabf4dc6d35ed340934b8b8c58e1c02fe8e19c53d842d37d5'
def check(ok,message):
 if not ok:raise AssertionError(message)
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,d):
 with p.open('x') as f:json.dump(d,f,indent=2,sort_keys=True);f.write('\n')
def code_sections(path):
 raw=path.read_bytes();check(raw[:6]==b'\x7fELF\x02\x01','ELF64 little endian object');offset=struct.unpack_from('<Q',raw,40)[0];size,count,index=struct.unpack_from('<HHH',raw,58);check(size==64 and count>0,'ELF section headers');sections=[struct.unpack_from('<IIQQQQIIQQ',raw,offset+i*size) for i in range(count)];strings=sections[index];names=raw[strings[4]:strings[4]+strings[5]];data=[];result=[]
 for s in sections:
  if s[1]==1 and s[2]&4 and s[5]:
   name=names[s[0]:].split(b'\0',1)[0].decode();content=raw[s[4]:s[4]+s[5]];data.append(name.encode()+b'\0'+content);result.append(dict(section=name,bytes=len(content),sha256=hashlib.sha256(content).hexdigest()))
 check(data,'executable object sections');return dict(sha256=hashlib.sha256(b''.join(data)).hexdigest(),sections=result)
def run():
 check(not OUT.exists(),'fresh object output required');gate=json.loads((OUT.parent/'RESULTS.json').read_text());check(gate['status']=='confirmed-local-contract-candidate' and gate['patch_sha256']==sha(HERE/'nfc-dm-min-length.patch'),'validated candidate/patch gate')
 check(sha(ARCHIVE)==EXPECTED,'verified official123 archive');check(shutil.disk_usage('/dev/shm').free>2300*1024**2,'need2.3GiB private shared-memory source headroom')
 maximum=Path('/sys/fs/cgroup/memory.max').read_text().strip();current=int(Path('/sys/fs/cgroup/memory.current').read_text());check(maximum=='max' or int(maximum)-current>2300*1024**2,'need2.3GiB cgroup memory headroom')
 OUT.mkdir(parents=True);shutil.copyfile(__file__,OUT/'program-used.py');original_sha=sha(ORIGINAL);config_sha=sha(CONFIG);check(original_sha==sha(HERE/'release-llcp_core.c'),'unchanged source branch base')
 work=Path(tempfile.mkdtemp(prefix='nfc-object-',dir='/dev/shm'));src=work/'linux-6.12.123';obj=work/'objects';obj.mkdir()
 save(OUT/'STARTED.json',dict(started_ns=time.time_ns(),private_work=str(work),program_sha256=sha(OUT/'program-used.py'),archive_sha256=EXPECTED,original_source_sha256=original_sha,accepted_config_sha256=config_sha,fixture_results_sha256=sha(OUT.parent/'RESULTS.json'),patch_sha256=sha(HERE/'nfc-dm-min-length.patch'),jobs=1,targets=['olddefconfig','net/nfc/llcp_core.o'],full_kernel_build=False,performance_profile=False,shm_free_bytes_before=shutil.disk_usage('/dev/shm').free,memory_current_before=current,memory_max=maximum))
 with (OUT/'extract.log').open('xb') as log:sp.run(['tar','-xJf',str(ARCHIVE),'--no-same-owner','-C',str(work)],stdout=log,stderr=sp.STDOUT,check=True)
 check(sha(src/'net/nfc/llcp_core.c')==original_sha,'archive member agrees with fixture source');shutil.copyfile(CONFIG,obj/'.config')
 env=dict(os.environ)
 for k in ['ARCH','CROSS_COMPILE','KCONFIG_CONFIG','KBUILD_OUTPUT','KBUILD_EXTMOD','KCFLAGS','KAFLAGS','O','LOCALVERSION','MAKEFLAGS']:env.pop(k,None)
 env.update(KBUILD_BUILD_USER='lab',KBUILD_BUILD_HOST='offline',KBUILD_BUILD_VERSION='1',KBUILD_BUILD_TIMESTAMP='2026-12-24 00:00:00 UTC',LC_ALL='C')
 sp.run([str(src/'scripts/config'),'--file',str(obj/'.config'),'-e','NFC'],env=env,check=True)
 flags='-fdebug-prefix-map='+str(work)+'=/kernel-lens/nfc-research';make=['make','-C',str(src),'O='+str(obj),'ARCH=x86_64','KCFLAGS='+flags,'KAFLAGS='+flags,'-j1']
 with (OUT/'config.log').open('xb') as log:sp.run(make+['olddefconfig'],env=env,stdout=log,stderr=sp.STDOUT,check=True)
 lines=(obj/'.config').read_text().splitlines();check('CONFIG_NFC=y' in lines or 'CONFIG_NFC=m' in lines,'NFC enabled');shutil.copyfile(obj/'.config',OUT/'kernel.config');nfcconfig=sha(obj/'.config');check(nfcconfig!=config_sha,'separate NFC configuration')
 records={}
 for key in ['before','fixed']:
  if key=='fixed':
   with (OUT/'patch.log').open('xb') as log:sp.run(['patch','-d',str(src),'--batch','--forward','--no-backup-if-mismatch','--fuzz=0','-p1','-i',str(HERE/'nfc-dm-min-length.patch')],stdout=log,stderr=sp.STDOUT,check=True)
   check(sha(src/'net/nfc/llcp_core.c')==sha(HERE/'fixed-llcp_core.c'),'compiled fixed source equals validated fixture source')
  start=time.monotonic()
  with (OUT/(key+'.make.log')).open('xb') as log:sp.run(make+['net/nfc/llcp_core.o'],env=env,stdout=log,stderr=sp.STDOUT,check=True)
  target=OUT/(key+'.o');shutil.copyfile(obj/'net/nfc/llcp_core.o',target);check(sha(obj/'.config')==nfcconfig,'isolated object configuration unchanged')
  symbols=sp.check_output(['nm','--defined-only','--print-size',str(target)],text=True);(OUT/(key+'.nm')).write_text(symbols)
  with (OUT/(key+'.disassembly.txt')).open('w') as f:sp.run(['objdump','-dr',str(target)],stdout=f,stderr=sp.STDOUT,check=True,text=True)
  shutil.copyfile(obj/'net/nfc/.llcp_core.o.cmd',OUT/(key+'.command'))
  records[key]=dict(source_sha256=sha(src/'net/nfc/llcp_core.c'),object_sha256=sha(target),object_bytes=target.stat().st_size,executable=code_sections(target),make_seconds=time.monotonic()-start,make_log_sha256=sha(OUT/(key+'.make.log')),compile_command_sha256=sha(OUT/(key+'.command')),symbol_sha256=sha(OUT/(key+'.nm')),disassembly_sha256=sha(OUT/(key+'.disassembly.txt')))
  print('NFC object built',key,records[key]['object_sha256'],flush=True)
 check(records['before']['object_sha256']!=records['fixed']['object_sha256'] and records['before']['executable']['sha256']!=records['fixed']['executable']['sha256'],'actual executable object change')
 check(sha(ORIGINAL)==original_sha and sha(CONFIG)==config_sha,'accepted source/performance configuration unchanged')
 save(OUT/'RESULTS.json',dict(status='passed',jobs=1,configuration_sha256=nfcconfig,nfc_enabled=next(l for l in lines if l.startswith('CONFIG_NFC=')),llcp_enabled_via='CONFIG_NFC aggregate includes llcp_core.o, llcp_commands.o and llcp_sock.o; no separate LLCP Kconfig switch.',archive_sha256=EXPECTED,patch_sha256=sha(HERE/'nfc-dm-min-length.patch'),compiler=sp.check_output(['gcc','--version'],text=True).splitlines()[0],compiler_sha256=sha(Path(shutil.which('gcc'))),stages=records,original_source_sha256=original_sha,accepted_config_sha256=config_sha,accepted_source_and_config_unchanged=True,full_kernel_build=False,kernel_execution=False,performance_comparison=False,scope='Target object compile on isolated officialLinux6.12.123 source/config branch. No linked kernel, NFC hardware, live frames, full-stack reachability proof or performance result.'))
 shutil.rmtree(work);save(OUT/'COMPLETE.json',dict(status='complete',results_sha256=sha(OUT/'RESULTS.json'),private_work_removed=True,completed_ns=time.time_ns()))
 print(json.dumps(dict(status='passed',output=str(OUT),results_sha256=sha(OUT/'RESULTS.json'),full_kernel_build=False,kernel_execution=False)),flush=True)
if __name__=='__main__':run()
