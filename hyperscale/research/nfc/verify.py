#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local exact-source NFC DM candidate validation; no live traffic or kernel runs."""
import argparse,difflib,hashlib,json,os,re,shutil,subprocess as sp,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
OUT=Path('/workspace/output/kernel-system/hyperscale/research/nfc')
ROOT=Path('/workspace/scratch/kernel-system/linux-6.12.123')
FLAGS=['gcc','-std=gnu11','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all','-fno-omit-frame-pointer','-no-pie','-Wall','-Werror','-Wno-unused-function','-Wno-unused-but-set-variable','-Wno-misleading-indentation']
ENV=dict(os.environ,ASAN_OPTIONS='detect_leaks=1:halt_on_error=1:abort_on_error=0',UBSAN_OPTIONS='halt_on_error=1')
BEHAVIOR=['lookups','connecting_lookups','normal_lookups','unlinks','puts','callbacks','state','error']
COMMIT='f69035c81d74357401522b7e4275fa6d7f482a85'
def check(ok,why):
 if not ok:raise AssertionError(why)
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rawsha(s):return hashlib.sha256(s.encode()).hexdigest()
def save(p,d):
 p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('x') as f:json.dump(d,f,indent=2,sort_keys=True);f.write('\n')
def function(text,name):
 # Skip forward declarations, retaining the complete original function body.
 marker=name+'(';start=0
 while True:
  pos=text.index(marker,start);line=text.rfind('\n',0,pos)+1;opening=text.index('{',pos);semi=text.find(';',pos)
  if semi<0 or opening<semi:return text[line:text.index('\n}',opening)+2]
  start=pos+len(marker)
def patch(text):
 old=function(text,'nfc_llcp_recv_dm');new=old.replace('const struct sk_buff *skb','struct sk_buff *skb',1);anchor='\tbool connecting = false;\n'
 check(new.count(anchor)==1 and new!=old,'DM signature/guard anchor')
 new=new.replace(anchor,anchor+'\n\tif (!pskb_may_pull(skb, LLCP_HEADER_SIZE + sizeof(reason)))\n\t\treturn;\n',1)
 return text.replace(old,new,1)
def render(text,header):
 core=(ROOT/'net/nfc/core.c').read_text();code=(HERE/'probes.c.in').read_text();definitions=[]
 for line in header.splitlines():
  if re.match(r'^#define LLCP_(HEADER_SIZE|SEQUENCE_SIZE|AGF_PDU_HEADER_SIZE|PDU_\w+|DM_\w+)\b',line):definitions.append(line)
 enum=header[header.index('enum llcp_state {'):header.index('\n};',header.index('enum llcp_state {'))+3]
 parts={'definitions':enum+'\n'+'\n'.join(definitions),'allocator':function(core,'nfc_alloc_recv_skb')}
 for key,name in [('dsap','nfc_llcp_dsap'),('ptype','nfc_llcp_ptype'),('ssap','nfc_llcp_ssap'),('dm','nfc_llcp_recv_dm'),('agf','nfc_llcp_recv_agf'),('dispatch','nfc_llcp_rx_skb'),('entry','__nfc_llcp_recv')]:parts[key]=function(text,name)
 check('switch (ptype)' in parts['dispatch'],'dispatcher definition, not prototype')
 for key,value in parts.items():
  token='/* @'+key+'@ */';check(code.count(token)==1,'template anchor '+key);code=code.replace(token,value)
 check('/* @' not in code,'all exact slices rendered')
 return code,{k:rawsha(v) for k,v in parts.items()}
def cases():
 result=[]
 def add(name,kind,form,length,linear=-1,padded=0,tail=0,present=1,hashed=1,reason=2,declared=-1):result.append(dict(name=name,kind=kind,args=[form,length,linear,padded,tail,present,hashed,reason,declared]))
 for form in range(2):
  for reason in range(4):
   for present in range(2):
    for hashed in range(2):add(f'valid-{form}-{reason}-{present}-{hashed}','legitimate',form,3,present=present,hashed=hashed,reason=reason)
 for n in [0,1]:add('short-direct-'+str(n),'rejected_control',0,n)
 for n in [0,1]:add('short-agf-inner-'+str(n),'rejected_control',1,n)
 add('oversize-agf-inner','rejected_control',1,2,declared=3)
 for form in range(2):add('strict-short-dm-'+str(form),'strict_logical_fault',form,2)
 for reason in range(4):add('strict-nonlinear-'+str(reason),'strict_logical_fault',0,3,linear=2,reason=reason)
 for form in range(2):
  for tail in [0,2]:add('padded-short-'+str(form)+'-'+str(tail),'padding_dependence_fault',form,2,padded=1,tail=tail)
 return result

def expected(case):
 form,length,linear,padded,tail,present,hashed,reason,declared=case['args'];initial=2 if reason in [2,3] else 1
 if case['kind'] in ['rejected_control','padding_dependence_fault'] or (case['kind']=='strict_logical_fault' and length<3):return dict(lookups=0,connecting_lookups=0,normal_lookups=0,unlinks=0,puts=0,callbacks=0,state=initial,error=0)
 connecting=reason in [2,3]
 return dict(lookups=1,connecting_lookups=int(connecting),normal_lookups=int(not connecting),unlinks=int(bool(present and hashed and connecting)),puts=int(bool(present)),callbacks=int(bool(present and hashed)),state=3 if present and hashed else initial,error=6 if present and hashed else 0)
def run():
 OUT.mkdir(parents=True,exist_ok=True);check(not (OUT/'PROTOCOL.json').exists(),'new run only')
 release=(HERE/'release-llcp_core.c').read_text();upstream=(HERE/'upstream/net/nfc/llcp_core.c').read_text();header=(HERE/'release-llcp.h').read_text();upheader=(HERE/'upstream/net/nfc/llcp.h').read_text()
 check((HERE/'upstream/COMMIT').read_text().strip()==COMMIT,'pinned upstream commit');check(sha(ROOT/'net/nfc/llcp_core.c')==sha(HERE/'release-llcp_core.c') and sha(ROOT/'net/nfc/llcp.h')==sha(HERE/'release-llcp.h'),'original release source identity')
 check(function(release,'nfc_llcp_recv_dm')==function(upstream,'nfc_llcp_recv_dm'),'same candidate function in release/current upstream')
 selected=['net/nfc/llcp_core.c','net/nfc/llcp.h','net/nfc/core.c','net/nfc/Makefile','net/nfc/Kconfig'];guard={n:sha(ROOT/n) for n in selected}
 scenarios=cases();protocol=dict(created_ns=time.time_ns(),upstream_commit=COMMIT,upstream_commit_url='https://github.com/torvalds/linux/commit/'+COMMIT,upstream_source_sha256=sha(HERE/'upstream/net/nfc/llcp_core.c'),release_source_sha256=sha(HERE/'release-llcp_core.c'),original_source_guard=guard,source_sha256={p.name:sha(p) for p in HERE.iterdir() if p.is_file()},compiler=sp.check_output(['gcc','--version'],text=True).splitlines()[0],flags=FLAGS,sanitizers={k:ENV[k] for k in ['ASAN_OPTIONS','UBSAN_OPTIONS']},cases=scenarios,status='Newly identified static-audit candidate, not an assigned CVE or proven zero-day.',scope='Exact caller/DM/allocator slices with modeled skb storage, socket lookup, locks and references. Strict storage detects logical payload/headroom overreads; actual skb allocation padding may turn this into uninitialized tailroom consumption rather than a slab allocation OOB. No live NFC traffic, hardware, races or kernel execution.')
 save(OUT/'PROTOCOL.json',protocol)
 fixed=patch(release);upfixed=patch(upstream);(HERE/'fixed-llcp_core.c').write_text(fixed);(HERE/'fixed-upstream-llcp_core.c').write_text(upfixed)
 delta=''.join(difflib.unified_diff(release.splitlines(True),fixed.splitlines(True),fromfile='a/net/nfc/llcp_core.c',tofile='b/net/nfc/llcp_core.c'))
 (HERE/'nfc-dm-min-length.patch').write_text(delta);shutil.copyfile(HERE/'nfc-dm-min-length.patch',OUT/'nfc-dm-min-length.patch')
 builds={};observed={}
 for name,text,hdr in [('release-before',release,header),('release-fixed',fixed,header),('upstream-before',upstream,upheader),('upstream-fixed',upfixed,upheader)]:
  folder=OUT/name;folder.mkdir();code,slices=render(text,hdr);(folder/'cases.c').write_text(code)
  command=FLAGS+[str(folder/'cases.c'),'-o',str(folder/'cases')]
  with (folder/'compile.log').open('xb') as log:sp.run(command,stdout=log,stderr=sp.STDOUT,check=True)
  builds[name]=dict(source_sha256=rawsha(text),harness_sha256=sha(folder/'cases.c'),binary_sha256=sha(folder/'cases'),slice_sha256=slices,command=command);own=[]
  for case in scenarios:
   r=sp.run([str(folder/'cases'),*map(str,case['args'])],capture_output=True,text=True,env=ENV)
   item=dict(name=case['name'],kind=case['kind'],returncode=r.returncode,stdout=r.stdout,stderr=r.stderr)
   if r.returncode==0:
    value=json.loads(r.stdout);item['observed']=value;item['property_pass']=all(value[k]==v for k,v in expected(case).items());check(not r.stderr,'unexpected sanitizer stderr')
   else:item['property_pass']=False;check('ERROR: AddressSanitizer: heap-buffer-overflow' in r.stderr and 'nfc_llcp_recv_dm' in r.stderr,'expected source location in strict fault')
   own.append(item)
  observed[name]=own
  with (folder/'observations.jsonl').open('x') as f:
   for item in own:f.write(json.dumps(item,sort_keys=True)+'\n')
  save(folder/'identity.json',builds[name])
 for family in ['release','upstream']:
  before=observed[family+'-before'];after=observed[family+'-fixed']
  check(all(r['returncode']==0 and r['property_pass'] for r in after),'fixed cases all pass '+family)
  for case,a,b in zip(scenarios,before,after,strict=True):
   if case['kind'] in ['legitimate','rejected_control']:
    check(a['returncode']==0 and a['property_pass'] and all(a['observed'][k]==b['observed'][k] for k in BEHAVIOR),'preserved control '+case['name'])
   elif case['kind']=='strict_logical_fault':check(a['returncode']!=0 and 'heap-buffer-overflow' in a['stderr'],'original strict payload/head fault')
   else:check(a['returncode']==0 and not a['property_pass'],'original padding consumption')
  for form in range(2):
   a=next(r for r in before if r['name']==f'padded-short-{form}-0')['observed'];b=next(r for r in before if r['name']==f'padded-short-{form}-2')['observed'];check(a['connecting_lookups']!=b['connecting_lookups'] and a['normal_lookups']!=b['normal_lookups'],'identical logical payload depends on padding bytes')
 check({n:sha(ROOT/n) for n in selected}==guard,'original source unchanged')
 summary=dict(status='confirmed-local-contract-candidate',cve=None,zero_day_claim=False,upstream_commit=COMMIT,cases_per_stage=len(scenarios),stages=len(builds),total_fixture_subprocesses=len(scenarios)*len(builds),case_kinds=dict(__import__('collections').Counter(c['kind'] for c in scenarios)),before_strict_sanitizer_failures_per_source=sum(c['kind']=='strict_logical_fault' for c in scenarios),before_padding_dependent_cases_per_source=sum(c['kind']=='padding_dependence_fault' for c in scenarios),fixed_passed_per_source=len(scenarios),preserved_controls_per_source=sum(c['kind'] in ['legitimate','rejected_control'] for c in scenarios),patch_sha256=sha(HERE/'nfc-dm-min-length.patch'),patch_scope=['net/nfc/llcp_core.c'],protocol_sha256=sha(OUT/'PROTOCOL.json'),source_guard_unchanged=True,builds=builds,limitations=[protocol['scope'],'Source-fixture sanitizer failures do not establish physical skb slab OOB, exploitability or privilege impact.','Valid nonlinear DM source state is modeled; no hardware or networking stack execution occurred.','No tests demonstrate an independent new vulnerability class, assigned CVE or undisclosed novelty.'])
 save(OUT/'RESULTS.json',summary);save(OUT/'COMPLETE.json',dict(status='complete',results_sha256=sha(OUT/'RESULTS.json'),protocol_sha256=sha(OUT/'PROTOCOL.json'),completed_ns=time.time_ns()))
 print(json.dumps({k:v for k,v in summary.items() if k!='builds'},indent=2),flush=True)
if __name__=='__main__':run()
