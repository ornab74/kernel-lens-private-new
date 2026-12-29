#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-only
// Node 22+. Exercise direct gzip and whole-ZIP reads, including changed bytes.
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const {dataset}=require('../ask.js'),connect=require('../app/release.js');
const root=path.resolve(__dirname,'..');
const {data,library,embedded}=dataset(process.argv[2]||path.join(root,'Kernel-Lens-Systems.html'));
const lib=library();
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
async function check(){
  const raw=await fs.openAsBlob(path.join(root,lib.meta.file));
  assert.equal(raw.size,lib.meta.size);
  const direct=await connect(raw,lib,data.releaseHash);
  const sources=[direct];
  if(process.argv[3])sources.push(await connect(await fs.openAsBlob(process.argv[3]),lib,data.releaseHash));
  const entries=Object.entries(lib.files);
  const empty=entries.find(x=>x[1][1]===0)?.[0];
  const longest=entries.reduce((a,b)=>a[1][1]>=b[1][1]?a:b)[0];
  const crosses=entries.find(([,v])=>v[1]>lib.meta.block&&v[0]>3*lib.meta.block)[0];
  const names=new Set(['Makefile','init/main.c','drivers/base/core.c','arch/m68k/kernel/setup.c',
                        empty,longest,crosses,...entries.filter((_,i)=>i%1703===0).map(([n])=>n)]);
  names.delete(undefined);
  if(data.compact){
    const external=Object.entries(data.files).filter(([name,versions])=>Object.keys(versions).some(h=>!embedded(h)));
    assert(external.length>0);
    for(const [name,versions] of external){
      for(const h of Object.keys(versions))if(!embedded(h))assert.equal(lib.files[name][2],h);
    }
    for(const [name] of external.filter((row,i)=>i%Math.max(1,Math.floor(external.length/10))===0))names.add(name);
  }
  const syms=Object.keys(lib.links);
  for(const src of sources){
    for(const name of names){
      const {bytes,sha}=await src.read(name);
      assert.equal(sha,lib.files[name][2]);
      assert.equal(bytes.length,lib.files[name][1]);
      assert.equal(hash(bytes),sha);
    }
    for(const name of syms)assert.deepEqual(await src.read(name),{link:lib.links[name]});
    await assert.rejects(src.read('a-path-outside-the-release'));
  }
  await assert.rejects(connect(raw.slice(1),lib,data.releaseHash));
  await assert.rejects(connect(raw,lib,'different release'));
  const pos=lib.offsets[Math.floor(lib.files[crosses][0]/lib.meta.block)+1]+30;
  const byte=new Uint8Array(await raw.slice(pos,pos+1).arrayBuffer());
  byte[0]^=1;
  const edited=new Blob([raw.slice(0,pos),byte,raw.slice(pos+1)]);
  const test=await connect(edited,lib,data.releaseHash);
  await assert.rejects(test.read(crosses));
  assert.equal((await test.read('Makefile')).sha,lib.files.Makefile[2]);
  console.log(JSON.stringify({formats:sources.length,regular:names.size,links:syms.length,
      largest:longest,bytes:lib.files[longest][1],changed_bytes_rejected:true}));
}
check().catch(error=>{console.error(error);process.exitCode=1});
