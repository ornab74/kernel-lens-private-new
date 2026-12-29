#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-only
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs'), path=require('node:path'), z=require('node:zlib');
const KernelLens=require('../app/engine.js');

function cases(app){
  const data=app.data;
  const started=app.b.id;
  const lines=app.answer('Line history for seq_put_decimal_ull_width in vmlinux');
  assert.equal(lines.kind,'timeline');
  assert.equal(lines.unit,'line');
  assert.equal(lines.rows.length,data.ids.length);
  assert(lines.counts.correct>0);
  for(const r of lines.rows){
    if(!r.actual){
      assert(r.source==null);
      continue;
    }
    assert.equal(r.actual,r.source[1]+':'+r.source[2]);
    if(r.state==='correct')assert.equal(r.prediction,r.actual);
    if(r.state==='wrong')assert.notEqual(r.prediction,r.actual);
    assert.equal(r.forecast,data.lineTransfer.builds[r.build].forecast);
  }
  assert.equal(app.answer('Show entry line history for start_kernel').rows.length,data.ids.length);
  assert.equal(app.answer('Show line transfer').kind,'lines');
  assert.equal(app.answer('Line history for not_a_real_symbol__').kind,'unknown');
  assert.equal(started,app.b.id);
  assert.equal(app.answer('Path history for start_kernel').unit,undefined);
}

function all(app,readExamples=true){
  const data=app.data, d=data.lineTransfer, ids=data.ids;
  const f=['last','nearest','learned'];
  function blank(){return {exact:0,wrong_file:0,wrong_line:0}}
  const scores=Object.fromEntries(ids.map(k=>[k,{last:blank(),nearest:blank(),learned:blank()}]));
  const audit={};
  for(const k of ids){
    audit[k]=new Map();
    if(!readExamples)continue;
    const file=path.join(__dirname,'..','analysis','line-transfer',k+'.json.gz');
    const rows=JSON.parse(z.gunzipSync(fs.readFileSync(file))).examples;
    for(const r of rows)audit[k].set(r[0]+'\0'+r[1],r);
  }
  let returned=0,examples=0;
  const fmt=p=>p&&p[0]+':'+p[1];
  function inspect(symbols){
    const history=[];
    const id=symbols[0][5]+'\0'+symbols[0][0];
    for(const key of ids){
      let r;
      for(const s of symbols){
        if(!app.includesBuild(s[6],data.builds[key].bit))continue;
        if(r){r=undefined;break}
        r=s;
      }
      if(!r||!r[1]||!r[2]||r[1].startsWith('@build/'))continue;
      const v=app.lineChoice(key,r[3],r[4],history);
      const truth=r[1]+':'+r[2];
      if(v){
        returned++;
        for(const m of f){
          const loc=m==='learned'?v.prediction:v[m];
          scores[key][m][loc===truth?'exact':loc.slice(0,loc.lastIndexOf(':'))===r[1]?'wrong_line':'wrong_file']++;
        }
      }
      const known=audit[key].get(id);
      if(known){
        assert.equal(fmt(known[9]),truth);
        assert.equal(fmt(known[6]),v?.last??null);
        assert.equal(fmt(known[7]),v?.nearest??null);
        assert.equal(fmt(known[8]),v?.prediction??null);
        assert.equal(known[5],v?.options.length||0);
        audit[key].delete(id);
        examples++;
      }
      history.push({key,path:r[1],line:r[2],size:r[3],bind:r[4]});
    }
  }
  // Group by module in each consecutive name, keeping duplicates visible.
  const symbols=data.symbols;
  for(let i=0;i<symbols.length;){
    const name=symbols[i][0],groups=new Map();
    while(i<symbols.length&&symbols[i][0]===name){
      const r=symbols[i++];
      if(!groups.has(r[5]))groups.set(r[5],[]);
      groups.get(r[5]).push(r);
    }
    for(const group of groups.values())inspect(group);
  }
  for(const k of ids){
    assert.equal(audit[k].size,0,k+' has unchecked examples');
    for(const m of f)assert.deepEqual(scores[k][m],d.builds[k].scored[m],k+' · '+m);
  }
  console.log('Verified all '+returned+' returning compiler labels, three methods, '+examples+' individual examples and '+ids.length+' trained states');
}

if(require.main===module){
  const {data}=require('../ask.js').dataset(process.argv[2]);
  if(process.argv[3]){
    data.lineTransfer=JSON.parse(fs.readFileSync(process.argv[3]));
    data.ids=data.ids.filter(k=>data.lineTransfer.builds[k]);
  }
  const app=KernelLens(data);
  cases(app);
  all(app);
}
module.exports={cases,all};
