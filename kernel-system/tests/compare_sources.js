#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-only
// Compare all shared identities in the browser data with a separate DWARF census.
'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {gunzipSync}=require('node:zlib'),assert=require('node:assert/strict');
const {dataset}=require('../ask.js'),KernelLens=require('../app/engine.js');
const root=path.resolve(__dirname,'..');
const sha=bytes=>crypto.createHash('sha256').update(bytes).digest('hex');
const report=name=>gunzipSync(fs.readFileSync(path.join(root,'results',name)));
function check(app,readSource,isEmbedded){
  const index=JSON.parse(report('tree.json.gz')),csv=report('shared-source.csv.gz');
  assert.deepEqual(index.keys,app.data.ids);
  assert.equal(index.agreement.csv_sha256,sha(csv));
  const records=csv.toString('utf8').trimEnd().split('\n');
  assert.equal(records.shift(),'sha256,kind,parts,builds,union_paths,missing_context,unverified_version,shared_paths,shared_path_list_sha256');
  const seen=new Set(),repeated=new Set(),versions=new Set();
  for(const id of app.data.ids){
    const b=app.data.builds[id];
    const hashes=new Set([b.image,b.elf,...Object.values(b.modules).map(m=>m.sha256)]);
    for(const h of hashes){
      if(seen.has(h))repeated.add(h);
      seen.add(h);
    }
  }
  assert.equal(seen.size,index.agreement.unique_binary_hashes);
  assert.equal(repeated.size,index.agreement.repeated);
  let usable=0,total=0;
  const start=app.b.id;
  for(const row of records){
    // The parts column can contain commas. Read only the hash, build IDs,
    // counts and the final digest. None of these can contain CSV delimiters.
    const hash=row.slice(0,64);
    assert(repeated.delete(hash),'Unexpected repeated binary '+hash);
    const [ids,union,absent,missing,shared,expected]=row.split(',').slice(-6);
    const result=app.commonSources([hash]);
    assert.equal(result.status,'shared');
    assert.equal(result.candidates.join(' '),ids);
    assert.equal(result.files.length,Number(shared),hash);
    assert.equal(Number(union),Number(absent)+Number(missing)+Number(shared));
    const names=result.files.map(r=>r.sha256+'  '+r.path+'\n').join('');
    assert.equal(sha(names),expected,'Different shared path list for '+hash);
    if(result.files.length)usable++;
    total+=result.files.length;
    for(const file of result.files){
      assert.deepEqual(file.via,[hash]);
      if(!versions.has(file.sha256)){
        if(isEmbedded(file.sha256))assert.equal(sha(readSource(file.sha256)),file.sha256);
        else assert(app.data.compact&&app.releasePath(file.path));
        versions.add(file.sha256);
      }
    }
  }
  assert.equal(repeated.size,0);
  assert.equal(usable,index.agreement.usable);
  assert.equal(total,index.agreement.accepted);
  assert.equal(app.b.id,start);
  console.log('Exact agreement on',records.length,'shared identities,',usable,'with source,',total,'artifact/path pairs.');
}
module.exports=check;
if(require.main===module){
  const file=process.argv[2]||path.join(root,'Kernel-Lens-Systems.html');
  const {data,source,embedded}=dataset(file);
  check(KernelLens(data),source,embedded);
}
