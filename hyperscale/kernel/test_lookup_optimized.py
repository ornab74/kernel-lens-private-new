# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic records only; no ELF, compiler, workload or kernel execution."""
import difflib,gzip,importlib.util,json,tempfile,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('isolated_optimized_lookup',HERE/'lookup_optimized.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
lookup,sha,TARGETS=module.lookup,module.sha,module.TARGETS
def save(p,v):p.write_text(json.dumps(v,sort_keys=True))
class LookupTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.builds=self.root/'builds';self.opt=self.root/'optimization';self.evidence=self.root/'evidence'
  for p in [self.builds,self.opt,self.evidence]:p.mkdir()
  (self.builds/'kernel.config').write_text('synthetic config\n');source={};patch=[]
  for folder,text in [('inputs','/* base */\nvoid seq_put_decimal_ull_width(void) {}\n'),('selected-source','/* optimized */\n/* changed */\nvoid seq_put_decimal_ull_width(void) {}\n')]:
   source[folder]={}
   for name in TARGETS:
    p=self.opt/folder/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);source[folder][name]=sha(p)
    snapshot=self.evidence/'source'/('base' if folder=='inputs' else 'optimized')/name;snapshot.parent.mkdir(parents=True,exist_ok=True);snapshot.write_text(text)
  for name in TARGETS:patch.extend(difflib.unified_diff((self.opt/'inputs'/name).read_text().splitlines(True),(self.opt/'selected-source'/name).read_text().splitlines(True),fromfile='a/'+name,tofile='b/'+name))
  (self.opt/'selected.patch').write_text(''.join(patch));save(self.opt/'PROTOCOL.json',dict(source=source['inputs']))
  selection=dict(source_paths=TARGETS,source=source['selected-source'],baseline_source=source['inputs'],protocol_sha256=sha(self.opt/'PROTOCOL.json'),patch_sha256=sha(self.opt/'selected.patch'));save(self.opt/'SELECTION.json',selection)
  for name in ['SELECTION.json','selected.patch']:(self.evidence/name).write_bytes((self.opt/name).read_bytes())
  save(self.evidence/'selection-binding.json',dict(source_paths=TARGETS,before_source_sha256=source['inputs'],selection_sha256=sha(self.opt/'SELECTION.json'),patch_sha256=sha(self.opt/'selected.patch')))
  for order,key in enumerate(['base','optimized']):
   folder=self.builds/key;folder.mkdir();(folder/'bzImage').write_bytes(('synthetic '+key).encode())
   table=[['seq_put_decimal_ull_width',20,'T','/kernel-lens/linux-6.12.122/fs/seq_file.c:'+str(2+order)],['duplicate',2,'t','/kernel-lens/linux-6.12.122/fs/seq_file.c:1'],['duplicate',3,'t','/kernel-lens/linux-6.12.122/net/ipv4/proc.c:1'],['unsupported',4,'T','/kernel-lens/linux-6.12.122/fs/smb/client/smb2pdu.c:1']]
   symbols=folder/'symbols.json.gz';symbols.write_bytes(gzip.compress(json.dumps(table).encode(),mtime=0))
   hashes={f'old/{i}.c':'0'*64 for i in range(16)};hashes.update(source['inputs' if key=='base' else 'selected-source'])
   save(folder/'identity.json',dict(key=key,order=order,commit=None,image=sha(folder/'bzImage'),config=sha(self.builds/'kernel.config'),source=hashes,symbol_table=sha(symbols),optimization_patch_sha256=sha(self.opt/'selected.patch') if order else None,build_id=str(order+1)*40,elf=str(order+1)*64))
 def call(self,key='optimized',symbol='seq_put_decimal_ull_width'):return lookup(self.builds/key/'bzImage',symbol,self.builds,self.opt,self.evidence)
 def test_both_image_source_bindings(self):
  for key,line in [('base',2),('optimized',3)]:
   found=self.call(key);self.assertEqual((found['build'],found['path'],found['line']),(key,'fs/seq_file.c',line));self.assertTrue(found['kernel_selection_snapshot_verified'])
 def test_unknown_image(self):
  p=self.root/'unknown';p.write_bytes(b'unknown')
  with self.assertRaisesRegex(ValueError,'exactly one recorded image'):lookup(p,'seq_put_decimal_ull_width',self.builds,self.opt,self.evidence)
 def test_missing_and_ambiguous_symbols(self):
  for name in ['missing','duplicate']:
   with self.assertRaisesRegex(ValueError,'absent or ambiguous'):self.call(symbol=name)
 def test_unsupported_paths(self):
  with self.assertRaisesRegex(ValueError,'unsupported source path'):self.call(symbol='unsupported')
  for name in ['', '.', '../fs/seq_file.c','/fs/seq_file.c','fs//seq_file.c','lib/vsprintf.c']:
   with self.assertRaisesRegex(ValueError,'unsupported source path'):module.source_path(name)
 def test_changed_table(self):
  (self.builds/'optimized/symbols.json.gz').write_bytes(b'changed')
  with self.assertRaisesRegex(ValueError,'symbol table digest mismatch'):self.call()
 def test_changed_other_selected_source(self):
  (self.opt/'selected-source/net/ipv4/proc.c').write_text('changed')
  with self.assertRaisesRegex(ValueError,'source digest mismatch'):self.call()
 def test_changed_config(self):
  (self.builds/'kernel.config').write_text('changed')
  with self.assertRaisesRegex(ValueError,'configuration digest mismatch'):self.call()
 def test_changed_selection_patch(self):
  (self.opt/'selected.patch').write_text('changed')
  with self.assertRaisesRegex(ValueError,'selection patch digest mismatch'):self.call()
 def test_changed_kernel_snapshot(self):
  (self.evidence/'source/optimized/fs/seq_file.c').write_text('changed')
  with self.assertRaisesRegex(ValueError,'kernel source snapshot changed'):self.call()
 def test_extra_changed_source_scope(self):
  p=self.builds/'optimized/identity.json';m=json.loads(p.read_text());m['source']['old/0.c']='1'*64;save(p,m)
  with self.assertRaisesRegex(ValueError,'changed source scope'):self.call()
if __name__=='__main__':unittest.main()
