// SPDX-License-Identifier: GPL-2.0-only
// The same file must be mapped by the same supplied artifact across all builds.
'use strict';
const assert=require('node:assert/strict');
const KernelLens=require('../app/engine.js');
function scenario(n=3,duplicate=false) {
  const ids=Array.from({length:n},(_,i)=>'rev'+i),hash=x=>x.toString(16).padStart(64,'0');
  const bit=i=>1n<<BigInt(i),all=bit(n)-1n,last=bit(n-1),first=all^last;
  const mask=m=>n<=31?Number(m):String(m);
  const module=hash(77),boot=hash(78),other=hash(79),unknown=hash(99);
  const stable=hash(80),changed=hash(81);
  const builds=Object.fromEntries(ids.map((id,i)=>[id,{
    id,bit:mask(bit(i)),bootFile:'Image',image:boot,elf:hash(1000+i),
    modules:{'shared.ko':{sha256:module},'other.ko':{sha256:other},...(duplicate&&i===0?{'alias.ko':{sha256:module}}:{})}
  }]));
  const files={},symbols=[];
  function add(p,mod,bits=all,versions={[stable]:mask(all)}){
    files[p]=versions;
    symbols.push(['entry',p,20,44,'',mod,mask(bits)]);
  }
  add('same.c','shared.ko');
  add('other.c','other.ko');
  add('core.c','');
  add('split.c','shared.ko',first);
  add('split.c','other.ko',last);
  add('two.c','shared.ko',all,{[stable]:mask(first),[changed]:mask(last)});
  add('missing.c','shared.ko',all,{[stable]:mask(first)});
  add('inconsistent.c','shared.ko',all,{[stable]:mask(all),[changed]:mask(last)});
  add('multi.c','shared.ko',first);
  add('multi.c','shared.ko',last);
  if(duplicate)add('multi.c','alias.ko',bit(0));
  const app=KernelLens({ids,builds,files,symbols,jobs:[],inventory:[],available:[],default:ids.at(-1)});
  const list=(h,p)=>app.commonSources(h,p).files.map(x=>x.path);
  assert.deepEqual(list([module]),duplicate?['multi.c']:['multi.c','same.c']);
  assert.deepEqual(list([boot]),['core.c']);
  assert.deepEqual(list([other]),['other.c']);
  for(const path of ['split.c','two.c','missing.c','inconsistent.c','core.c','other.c','ghost.c'])
    assert.deepEqual(list([module],path),[]);
  assert(!list([module,other]).includes('split.c'));
  const proof=app.commonSources([module,module],'multi.c');
  assert.deepEqual(proof.candidates,ids);
  assert.deepEqual(proof.files,[{path:'multi.c',sha256:stable,via:[module]}]);
  assert.equal(proof.status,'shared');
  assert.equal(JSON.parse(JSON.stringify(proof)).files[0].sha256,stable);
  assert.deepEqual(list([module,builds[ids.at(-1)].elf],'two.c'),['two.c']);
  assert.throws(()=>app.commonSources([module,unknown]),/registered/);
  assert.throws(()=>app.commonSources([builds[ids[0]].elf,builds[ids.at(-1)].elf]),/registered/);
  assert.throws(()=>app.commonSources(['12345']),/SHA-256/);
  const pair=app.compareSources([module],[other]);
  assert(!pair.changed.length&&!pair.panels.length);
  assert(!pair.beforeOnly.includes('split.c')&&!pair.afterOnly.includes('split.c'));
  const test=app.compareSources([module,builds[ids[0]].elf],[module,builds[ids.at(-1)].elf]);
  if(!duplicate)assert(test.changed.some(f=>f.path==='two.c'&&f.before===stable&&f.after===changed));
  assert.throws(()=>app.compareSources([module],[unknown]),/registered/);
  assert.equal(app.b.id,ids.at(-1));
}
for (const n of [2,3,29,31,32,33,54,65,130])for(const d of [false,true])scenario(n,d);
console.log('Source agreement across aliases, versions, unrelated parts and 2–130 contexts passed.');
