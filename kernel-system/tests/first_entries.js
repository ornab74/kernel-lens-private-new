// SPDX-License-Identifier: GPL-2.0-only
'use strict';
const assert=require('node:assert/strict');

module.exports=function(app){
  const first=app.data.firstLines;
  if(!first)return;
  const initial=app.b.id;
  const all=app.answer('Show first appearances');
  assert.equal(all.kind,'firstLines');
  assert.equal(all.rows.length,Object.keys(first.builds).length);
  assert.equal(app.answer('First appearances __proto__').title,'No first-appearance results for this build');
  assert.equal(app.answer('First entry for NO_SUCH_LENS_ENTRY').title,'No transfer record for this identity');
  let records=0;
  for(const [key,b] of Object.entries(first.builds)){
    const out=app.answer('Show first appearances '+key);
    assert.equal(out.title,key+' · first appearances');
    const m=b.counts;
    assert.equal(m.brace+m.gains-m.losses,m.selected);
    if(!b.forecast){
      assert.equal(b.rows.length,0);
      continue;
    }
    assert.equal(m.tested,b.rows.length);
    const unique=new Set();
    let eligible=0,chosen=0,brace=0,offered=0,exact=0,high=0;
    for(const r of b.rows){
      const [mod,name,size,binding,file,token,open,after,line,score,support,offer,path,number]=r;
      assert.equal(r.length,14);
      assert(size>0 && binding && path && number>0);
      const id=JSON.stringify([mod,name]);
      assert(!unique.has(id));
      unique.add(id);
      if(!line){assert(!offer);continue}
      assert([token,open,after].includes(line) && open>=token && after>=open);
      assert(score>=0 && score<=1000000);
      assert.equal(offer,score>=900000 && support>=40);
      const good=file===path && line===number;
      eligible++;
      chosen+=+good;
      brace+=+(file===path && open===number);
      offered+=+offer;
      exact+=+(offer && good);
      high+=+(score>=990000);
    }
    assert.deepEqual([eligible,chosen,brace,offered,exact],[m.eligible,m.selected,m.brace,m.offered,m.offered_exact]);
    assert.equal(high,m.confidence.filter(b=>b.lower>=990000).reduce((n,b)=>n+b.n,0));
    for(const row of out.rows.filter(r=>r.ask.startsWith('First entry for '))){
      const example=app.answer(row.ask);
      const r=example.record;
      assert(r && r[1]===row.label);
      assert(example.text[0].includes(r[12]+':'+r[13]));
      const history=app.answer(example.rows[0].ask);
      const found=history.rows.find(x=>x.build===key);
      assert.equal(found.actual,r[12]+':'+r[13]);
    }
    records+=b.rows.length;
  }
  if(first.confidence){
    const audit=app.answer('Show confidence audit');
    assert.equal(audit.kind,'confidenceAudit');
    assert.equal(audit.rows.length,Object.keys(first.confidence.builds).length);
    assert.equal(app.answer('Confidence audit __proto__').title,'No confidence audit for this build');
    for(const [k,x] of Object.entries(first.confidence.builds)){
      const details=app.answer('Confidence audit '+k);
      const raw=first.builds[k].rows.filter(r=>r[8]);
      const correct=r=>r[4]===r[12]&&r[8]===r[13];
      const extreme=raw.filter(r=>r[9]>=999600);
      assert(details.text.some(t=>t.includes('Brier')));
      assert.equal(raw.length,x.proposed-x.no_label);
      const loss=raw.reduce((s,r)=>s+(r[9]/1e6-Number(correct(r)))**2,0)/raw.length;
      if(raw.length)assert(Math.abs(loss-x.methods.original.all.brier)<1e-12);
      let links=0;
      for(const a of Object.values(x.methods)){
        for(const [cohort,list] of [['all',raw],['above_99',raw.filter(r=>r[9]>=990000)],['above_9996',extreme]]){
          assert.equal(a[cohort].n,list.length);
          assert.equal(a[cohort].misses,list.filter(r=>!correct(r)).length);
          assert(a[cohort].expected>=0&&a[cohort].expected<=list.length);
        }
        const question=a.review.first;
        if(question&&question.exact!==null){
          links++;
          const r=raw.find(row=>row[0]===question.module&&row[1]===question.symbol);
          assert(r&&r[9]>=999600&&r[4]===question.file&&r[8]===question.line);
          assert.equal(question.exact,correct(r));
        }
      }
      const choices=details.rows.filter(r=>r.ask?.startsWith('First entry for '));
      assert.equal(choices.length,links);
      for(const link of choices){
        const r=app.answer(link.ask).record;
        assert(link.value.includes(r[4]+':'+r[8]));
      }
    }
  }
  assert.equal(app.b.id,initial);
  console.log('Checked first-appearance counts and '+records+' prospective compiler locations');
};
