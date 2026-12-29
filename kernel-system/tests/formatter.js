// SPDX-License-Identifier: GPL-2.0-only
'use strict';
const assert=require('node:assert/strict');
const KernelLens=require('../app/engine.js');

function check(data) {
  const app=KernelLens(data);
  const examples=data.counters;
  const ask=q=>app.answer(q);
  const initial=app.b.id;
  assert.equal(ask('Show native counters').kind,'formatter');
  if(data.hostMix){
    const d=data.hostMix;
    const h=ask('Show native combination');
    assert.equal(h.kind,'hostMix');
    assert.equal(d.held_out,28);
    assert.equal(d.updated,40);
    assert.equal(d.rows[d.probe].selected,true);
    assert.equal(h.rows.filter(r=>r.ask?.startsWith('Show native combination ')).length,44);
    for(const [name,row] of Object.entries(d.rows)){
      const query=ask('Native combination '+name);
      assert.equal(query.sample,name);
      assert.equal(query.rows.length,5);
      for(const [i,key] of Object.keys(d.methods).entries()){
        const estimate=row.predictions[key];
        assert(query.rows[i].value.includes(estimate.toFixed(3)+'%'));
      }
    }
    for(const k of Object.keys(d.methods)){
      const reserved=Object.values(d.rows).filter(r=>r.split==='reserved');
      assert.equal(reserved.length,28);
      const mae=reserved.reduce((s,r)=>s+Math.abs(r.paired.cost_pct-r.predictions[k]),0)/reserved.length;
      assert(Math.abs(mae-d.errors[k])<1e-7);
    }
    assert.equal(ask('Native combination __proto__').title,'Unknown counter sample');
    assert.equal(app.b.id,initial);
  }
  if(data.formatter){
    const d=data.formatter;
    const summary=ask('Show formatter transfer');
    assert.equal(summary.kind,'substitution');
    assert.equal(ask(summary.rows[0].ask).job,d.job);
    assert.equal(summary.rows.length,37+Number(!!data.collector)+Number(!!data.entryScope)+Number(!!data.mixed));
    if(data.mixed){
      const d=data.mixed,a=ask('Show mixed formatter');
      assert.equal(a.rows.length,40);
      assert.equal(ask('Mixed formatter __proto__').title,'Unknown workload');
      assert(a.text[0].includes(d.probe));
      for(const link of a.rows.slice(5)){
        const r=ask(link.ask),j=d.jobs[r.job];
        assert.equal(r.kind,'mixed');
        assert.equal(r.rows.length,14);
        assert(r.text[1].includes(j.kernel.fieldmix.cost_pct.toFixed(4)+'%'));
        for(let b=0;b<7;b++)assert(r.rows[5+b].value.includes(j.kernel.fieldmix.blocks[b].toFixed(4)+'%'));
        assert.equal(ask(r.rows[12].ask).title,a.title);
        assert.equal(ask(r.rows[13].ask).kind,'timeline');
      }
    }
    if(data.entryScope){
      const s=ask('Show entry scope');
      assert.equal(s.kind,'scope');
      assert.equal(s.rows.length,40);
      assert.equal(ask('Entry scope __proto__').title,'Unknown workload');
      const checked=[];
      for(const l of s.rows.slice(5)){
        const row=ask(l.ask),j=data.entryScope.jobs[row.job];
        checked.push(row.job);
        assert(row.text[1].includes(j.actual.toFixed(4)+'%'));
        for(const [i,m] of data.entryScope.models.entries()){
          assert(row.rows[i].value.includes(j.predicted[m].toFixed(4)+'%'));
          assert(row.rows[i].value.includes(j.absolute[m].toFixed(5)+' pp'));
        }
        assert.equal(ask(row.rows[5].ask).title,s.title);
        assert.equal(ask(row.rows[6].ask).kind,'matched');
      }
      assert.deepEqual(new Set(checked),new Set(Object.keys(data.entryScope.jobs)));
    }
    assert.equal(ask('Kernel formatter xyzabc').title,'Unknown workload');
    assert.equal(ask('Kernel formatter __proto__').title,'Unknown workload');
    assert.equal(ask('Compare formatters').kind,'matched');
    assert.equal(ask('Compare substitution').kind,'matched');
    const available=new Set();
    if(data.collector){
      const r=ask('Show collector transfer');
      assert.equal(r.kind,'collectors');
      assert.equal(r.rows.length,7);
      for(const link of r.rows.slice(0,6)){
        const v=ask(link.ask), x=data.collector.items[v.key];
        assert(v.text[1].includes(x.measured.toFixed(3)+'%'));
        assert(v.text[2].includes(x.predictions.guarded.toFixed(3)+'%'));
        assert.equal(ask(v.rows[1].ask).rows.length,2);
      }
      assert.equal(ask('Collector transfer xyz').title,'Unknown collector combination');
    }
    for(const row of summary.rows.slice(-35)){
      const answer=ask(row.ask);
      available.add(answer.job);
      const record=d.jobs[answer.job];
      assert(answer.text[1].includes(record.kernel.combined.toFixed(3)+'%'));
      assert(answer.text[3].includes(record.estimates.guarded.toFixed(3)+'%'));
      assert.equal(ask(answer.rows[0].ask).title,summary.title);
      const matched=ask(answer.rows[1].ask);
      assert.equal(matched.kind,'matched',answer.rows[1].ask);
      assert(matched.title.includes(record.title),matched.title);
      assert.equal(matched.rows.length,2);
      const group=data.matched.comparisons.find(r=>r.panel==='substitution'&&r.build==='reportpair');
      assert(Math.abs(group.jobs[answer.job].kernel.cost_pct-record.kernel.combined)<1e-6);
      assert.equal(app.b.id,initial);
    }
    assert.deepEqual(available,new Set(Object.keys(d.jobs)));
    assert.equal(ask('Show formatter transfer sqlite').job,'sqlwal');
    console.log('Verified five-kernel summary and 35 linked forecasts, effects and comparisons');
  }else assert(ask('Show formatter transfer').text[0].includes('no five-kernel'));
  for(const key of Object.keys(examples.subjects)){
    const x=ask('Native counters '+key);
    assert.equal(x.title,'Counter mix · '+key);
    assert(x.text[0].includes(examples.subjects[key].count+' fields'));
    assert(x.text[2].includes(examples.metrics[key].pairwrite.cost_pct.toFixed(2)+'%'));
    assert.equal(app.b.id,initial);
  }
  assert.equal(ask('Native counters other/unknown').title,'Unknown counter mix');
  const args='0 0 0 2 1 0 3 5 341 10294';
  const p=ask('Estimate formatter '+args);
  assert.deepEqual(p.input.features,[1,.8,0,0,6/10/6]);
  assert.equal(p.input.count,10);
  assert.equal(p.input.single,8);
  assert(p.input.supported);
  const nearest=ask(p.rows[0].ask);
  assert.equal(nearest.title,'Counter mix · '+p.input.nearest.id);
  for(const [k,coef] of Object.entries(examples.model.weights)){
    const predicted=coef[0]+.8*coef[1]+.1*coef[4];
    assert(Math.abs(p.estimatedCostPct[k]-predicted)<1e-8);
  }
  assert.deepEqual(ask('Estimate formatter spaced '+args.replaceAll(' ',',')).estimatedCostPct,p.estimatedCostPct);
  const padded=ask('Estimate formatter padded 1 2 0 2203 2344 121 33321 38119 191291 324634');
  assert(padded.input.padded);
  assert(padded.input.supported);
  assert(padded.text.some(t=>t.includes('bypass')));
  for(const x of ['-1','0x10','1.5','00','18446744073709551616','a','1'.repeat(64),'0 '.repeat(8193)]){
    const out=ask('Estimate formatter '+x);
    assert(!out.estimatedCostPct&&!out.input);
    assert(out.text[0].includes('unsigned'));
  }
  const out=ask('Estimate formatter 18446744073709551615');
  assert(out.input&&!out.input.supported&&!out.estimatedCostPct);
  assert.equal(out.title,'Estimate withheld');
  console.log('Verified all '+Object.keys(examples.subjects).length+' counter mixes, nearest sample, prediction, range and abstention');
}
if(require.main===module) {
  const counters=JSON.parse(require('node:fs').readFileSync(process.argv[2],'utf8'));
  check({default:'base',builds:{base:{id:'base',bit:1}},ids:['base'],jobs:[],files:{},symbols:[],
      available:[],inventory:[],counters});
}
module.exports=check;
