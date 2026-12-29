#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-only
'use strict';
const fs = require('node:fs'), path = require('node:path'), z = require('node:zlib');
const assert = require('node:assert/strict'), crypto = require('node:crypto');
const {dataset} = require('../ask.js');
const root=path.resolve(__dirname,'..');
const packed=process.argv[2]||path.resolve(root,'Kernel-Lens-Systems.html');
const {data,source,embedded,library}=dataset(packed);
const lib=data.compact?library():null;
const missing=new Set();
const app=require('../app/engine.js')(data);
const req=new Set();
function sha(p){return crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex')}
function input(p){return JSON.parse(fs.readFileSync(p,'utf8'))}
function raw(p){return JSON.parse(z.gunzipSync(fs.readFileSync(p)))}
if(data.counters)require('./formatter.js')(data);
if(data.lineTransfer)require('./entry_lines.js').cases(app);
if(data.firstLines)require('./first_entries.js')(app);
if(data.zram){
  const m=data.zram.path;
  const pair=k=>[data.builds[k].image,data.builds[k].modules[m].sha256];
  const before=pair('broadbase'),after=pair('zpages');
  const alone=app.compareSources(before,after);
  assert.deepEqual(alone.changed.map(x=>x.path),[data.zram.source]);
  assert.deepEqual(alone.panels.map(x=>x.panel),data.joint?['zram','mounted','joint']:['zram','mounted']);
  for(const p of alone.panels)assert(fs.existsSync(path.join(root,p.source)),p.source);
  assert.equal(alone.panels[0].kernelCostPct,-data.zram.outcomes.groups.real.write.kernel.change_pp);
  assert.equal(alone.panels[1].kernelCostPct,-data.zram.mounted.observed.groups.all.kernel.change_pp);
  assert.deepEqual(app.compareSources([before[1]],[after[1]]).panels,[]);
  assert.deepEqual(app.compareSources(after,before).panels,[]);
  if(data.joint){
    for(const [name,[a,b]] of Object.entries(data.joint.plan.edges)){
      const r=app.compareSources(pair(a),pair(b));
      const measured=data.joint.observed.groups.all.pairs[name];
      const x=r.panels.find(v=>v.panel==='joint');
      assert.equal(x.contrast,name);
      assert.equal(x.kernelCostPct,-measured.kernel.change_pp);
      assert.equal(x.totalCostPct,-measured.total.change_pp);
      assert.equal(x.lower,measured.kernel.lower);
      assert.equal(x.pairs,7);
    }
    assert.equal(app.compareSources(before,pair('joint')).changed.length,4);
  }
}
if(data.ids.every(i=>data.builds[i].pathModel)){
  const original=app.b.id;
  const timeline=app.answer('When did the model learn the path for start_kernel?');
  assert.equal(timeline.kind,'timeline');
  assert.equal(timeline.rows.length,data.ids.length);
  assert.equal(timeline.rows[0].state,'withheld');
  assert.equal(timeline.counts.correct,data.ids.length-1);
  for(const [i,t] of timeline.rows.entries()){
    assert.equal(t.build,data.ids[i]);
    assert.equal(t.source[1],'init/main.c');
    assert(t.voters.every(v=>data.builds[v.key].order<i));
  }
  const arc=app.answer('Path history for rcu_exp_wait_wake.cold in vmlinux');
  if(data.builds.guided && arc.kind==='timeline'){
    const first=arc.rows.find(r=>r.state==='wrong');
    if(first){
      assert.notEqual(first.source[1],first.prediction);
      for(const t of arc.rows){
        for(const v of t.voters){
          assert.equal(arc.rows[data.builds[v.key].order].source[1],v.path);
          assert(data.builds[v.key].order<data.builds[t.build].order);
        }
      }
    }
  }
  assert.equal(app.answer('Show path history for definitely_absent_86420').kind,'unknown');
  app.answer('Where is start_kernel?');
  assert.deepEqual(app.answer('How did you learn it?').rows,timeline.rows);
  assert.equal(app.b.id,original);
}
// Distinguish conflicting nearest labels, a tie broken by size, and a
// shadowing module. A duplicate and an unverified entry must teach nothing.
{
  const ids=['one','two','three','four','five','six'];
  const fake={ids,default:'one',jobs:[],inventory:[],available:[],files:{},
    builds:Object.fromEntries(ids.map((id,i)=>[id,{id,bit:1<<i,order:i,arch:'x86_64',config:'cfg',pathModel:{}}])),
    symbols:[['example','p/a.c',7,10,'T','',1],['example','p/b.c',8,30,'T','',2],
             ['example','p/b.c',8,35,'T','',4],['example','p/b.c',8,35,'T','',8],
             ['example','p/a.c',7,10,'T','',8],['example','',0,10,'T','',16],
             ['example','p/b.c',8,35,'T','',32],['example','p/x.c',9,10,'T','fs/x.ko',63]]};
  const engine=require('../app/engine.js')(fake);
  assert.equal(engine.answer('Path history for example').kind,'matches');
  assert.equal(engine.answer('Path history for example in fs/x.ko').counts.correct,5);
  const h=engine.answer('Path history for example in vmlinux');
  assert.deepEqual(h.rows.map(r=>r.status),['First label','Wrong file','Disagreement','Duplicate name','No debug label','Correct']);
  assert.deepEqual(h.rows[5].voters,[{key:'three',path:'p/b.c'}]);
  assert.equal(h.rows[1].prediction,'p/a.c');
  const short=require('../app/engine.js')({...fake,ids:ids.slice(0,3)});
  assert.deepEqual(short.pathHistory('example','').rows,h.rows.slice(0,3));
}
const consumerGraphs=new Set();
let paths=0,total=0,mapped=0,images=0,modules=0,runs=0;
for(const key of data.ids) {
  const b=app.select(key),folder=path.join(root,'builds',key);
  const index=raw(path.join(folder,'index.json.gz'));
  const meta=input(path.join(folder,'build.json'));
  const digest=sha(path.join(folder,meta.boot_file||'bzImage'));
  assert.equal(b.image,digest);
  assert.deepEqual(app.identify(digest),data.ids.filter(id=>data.builds[id].image===digest)
    .map(id=>({id,part:data.builds[id].bootFile||'bzImage'})));
  assert(app.identify(b.elf).some(x=>x.id===key&&x.part==='vmlinux'));
  assert(app.identify(b.buildID).some(x=>x.id===key));
  images++;
  for (const [p,m] of Object.entries(b.modules)){
    assert.equal(m.sha256,sha(path.join(folder,'modules',p)));
    assert(app.identify(m.sha256).some(x=>x.id===key&&x.part===p));
    modules++;
  }
  if(b.jointTrace){
    const view=app.answer('joint results');
    assert.equal(view.kind,'joint');
    assert.deepEqual(view.evidence.observed,input(path.join(root,'results/joint/observed.json')));
    assert.equal(view.evidence.updated.order.length,20);
    assert.equal(app.answer('joint results zd_sql').title,view.evidence.plan.labels.zd_sql);
    assert(app.answer('joint results ze_pack').text.some(s=>s.includes('no forecast')));
    assert(Object.values(b.jointTrace.functions).length>0);
    assert.equal(app.sourceId(data.zram.source),data.zram.module.edited);
    for(const [k,c] of Object.entries(view.evidence.proof.systems)){
      const matches=app.identifySet([c.image,c.driver]);
      assert.equal(matches.status,'unique');
      assert.equal(matches.matches[0].id,k);
    }
  }
  if(b.ramTrace){
    const sel=app.answer('Which modules actually ran?');
    for(const path of Object.values(b.ramTrace.modules)){
      assert(sel.rows.some(r=>r.label===path));
      assert(app.moduleDetails(path).text.join(' ').includes('loaded and removed'));
    }
    const d=data.zram;
    assert.equal(d.boot,b.image);
    assert.equal(d.path,'drivers/block/zram/zram.ko');
    assert.equal(d.module[key==='zpages'?'candidate':'baseline'].sha256,b.modules[d.path].sha256);
    const report=app.answer('What happened in zram?');
    assert.equal(report.kind,'zram');
    assert.equal(report.build,key);
    assert.deepEqual(d.outcomes,input(path.join(root,'results/zpages/evaluation.json')));
    const drive=app.answer('zram mounted');
    assert.equal(drive.kind,'zram');
    assert.deepEqual(drive.evidence.observed,input(path.join(root,'results/zpages/mounted.json')));
    assert(drive.text.join(' ').includes('median absolute'));
    for(const name of Object.keys(drive.evidence.observed.cases)){
      const job=app.answer('zram mounted '+name);
      assert.equal(job.rows.filter(r=>r.label.startsWith('Group')).length,7);
      assert(job.rows.some(r=>r.source?.[5]===d.path));
    }
    const host=app.answer('zram native');
    assert.equal(host.kind,'zram');
    assert(host.text.join(' ').includes('Identical code'));
    assert.deepEqual(host.evidence,d.native);
    assert(Object.hasOwn(d.native,'native'));
    for(const [condition,v] of Object.entries(d.native)){
      assert.deepEqual(v,input(path.join(root,'results/zpages',condition+'.json')));
      assert.equal(v.groups.real.paired,16);
      assert.equal(v.inputs.real.length,6);
    }
    for(const name of Object.keys(d.outcomes.cases)){
      const job=app.answer('zram '+name);
      assert.equal(job.kind,'zram');
      assert.equal(job.rows.filter(r=>r.label.startsWith('Write pair')).length,7);
      assert(job.rows.some(r=>r.source?.[5]===d.path));
    }
    const ids=app.identifySet([d.module.candidate.sha256]).matches.map(row=>row.id).sort();
    assert.deepEqual(ids,data.joint?['joint','zpages']:['zpages']);
    assert.equal(app.answer('Show zram.ko').title,d.path);
    assert.equal(app.sourceId(d.source),d.module[key==='zpages'?'edited':'release']);
  }
  if(b.wide){
    const proof=input(path.join(root,'results/broadopt/wide-proof.json'));
    assert.deepEqual(b.wide.proof,proof);
    assert.equal(proof.modules,Object.keys(b.modules).length);
    assert(app.answer('What did the compiler add?').text.some(v=>v.includes('module binaries matched')));
  }
  const modulePath=Object.keys(b.modules)[0];
  if(modulePath) {
    const reply=app.answer('Show '+modulePath);
    assert.equal(reply.title,modulePath);
    assert(reply.text.join(' ').includes(b.modules[modulePath].sha256));
    assert.equal(app.answer('imaginary_unbuilt_test.ko').rows.length,0);
  }
  if(b.moduleRank){
    const record=input(path.join(root,'models/module-fit',key+'.json'));
    const metrics=record.scores[key==='broadbase'?'unseen_modules':'all'];
    assert.deepEqual(b.moduleRank.scores,metrics);
    assert.equal(metrics.line_exact,metrics.brace_exact+metrics.line_gains-metrics.line_losses);
    assert.equal(metrics.correct+metrics.errors+metrics.withheld,metrics.tested);
    const note=app.answer('Show module ranking');
    assert(note.text.join(' ').includes(app.fmt(metrics.line_exact)+' times'));
    assert.equal(note.kind,'location');
  }
  if(b.ranker){
    const summary=input(path.join(root,'models/localizer',key+'.json'));
    assert.deepEqual(b.ranker.scores,summary.scores);
    const question=app.answer('How well did the model do without debug labels?');
    assert.equal(question.title,'Source ranking with hidden paths');
    assert.equal(question.build,key);
    for(const r of question.rows){
      if(r.source){
        const x=r.source;
        assert(x[1] && x[2] && r.value.endsWith(x[1]+':'+x[2]));
        assert.equal(r.label,x[0]);
        assert(b.ranker.examples && Object.values(b.ranker.examples).flat()
          .some(v=>v.name===x[0]&&v.module===x[5]&&v.verified===x[1]&&v.line===x[2]));
      }else{
        assert(r.build&&r.ask);
        assert(data.builds[r.build].ranker.scores.new.tested>0);
      }
    }
    if(b.ranker.review){
      const review=input(path.join(root,'models/review',key+'.json'));
      for(const pct of [1,5]){
        const sample=app.answer('Show review order '+pct+'%');
        assert.equal(sample.title,'Review order for source files');
        assert.deepEqual(sample.evidence.results,review.results);
        assert.equal(sample.evidence.forecasts,review.forecasts);
        const measured=review.results.combined[String(pct)];
        assert.equal(measured.checked,Math.floor(review.offers*pct/100));
        assert.equal(measured.caught+measured.missed,review.errors);
        assert(sample.text[0].includes(pct+'%'));
        if(measured.checked)assert(sample.rows.some(r=>r.source));
        for(const r of sample.rows.filter(r=>r.source)){
          assert(r.value.endsWith(r.source[1]+':'+r.source[2]));
          assert(Object.values(review.samples).flat().some(v=>v.name===r.source[0]&&
              v.module===r.source[5]&&v.verified===r.source[1]&&v.line===r.source[2]));
        }
      }
    }
    const q=b.ranker.scores.new;
    assert.equal(q.tested,q.correct+q.errors+q.abstained);
    assert.equal(q.correct-q.single_correct,q.gained-q.lost);
    assert(q.near<=q.correct&&q.exact<=q.near);
  }
  if(b.storage){
    const summary=app.answer('Show filesystem checks');
    assert.equal(summary.kind,'storage');
    assert(summary.text[0].includes(b.storage.ext4.tree));
    for(const [kind,doc] of Object.entries(b.storage)){
      assert.deepEqual(doc,input(path.join(root,'results/storage',key,kind+'.json')));
      const answer=app.answer('Show '+kind+' filesystem');
      assert.equal(answer.kind,'storage');
      assert(answer.text[0].includes(app.fmt(doc.functions)+' functions'));
      const found=answer.rows[0].source;
      assert(app.sourceAnswer(found).text.join(' ').includes(app.fmt(doc.traces[found[0].slice(0,30)].calls)));
      assert.equal(answer.rows.length,Math.min(doc.functions,20));
    }
  }
  if(b.loadable){
    const info=input(path.join(root,'results/loadable',key+'.json'));
    assert.deepEqual(b.loadable,info);
    const reply=app.answer('Which modules actually ran?');
    assert.equal(reply.kind,'modules');
    const modulesLoaded=new Set([...Object.values(info.loaded),...Object.values(b.ramTrace?.modules||{}),...Object.values(b.storage||{}).flatMap(v=>v.drivers.map(d=>d.path))]);
    assert.deepEqual(new Set(reply.rows.map(r=>r.label)),modulesLoaded);
    assert(reply.text.join(' ').includes('RAM disks'));
    const seen=new Map(app.symbols.filter(x=>x[5]&&Object.values(info.loaded).includes(x[5])).map(x=>[x[5]+':'+x[0],x]));
    for(const f of Object.values(info.functions)){
      const row=seen.get(info.loaded[f.driver]+':'+f.name);
      assert.equal(row[1],f.path);
      assert.equal(row[2],f.line);
      assert(app.sourceAnswer(row).text.join(' ').includes(app.fmt(f.calls)+' calls'));
    }
    for(const r of reply.rows){
      const details=app.answer(r.ask);
      assert.equal(details.title,r.label);
      assert(details.text.join(' ').includes('loaded and removed'));
    }
    const absent=Object.keys(b.modules).find(p=>!modulesLoaded.has(p));
    assert(app.moduleDetails(absent).text.join(' ').includes('no guest load record'));
  }
  const counts=new Map();
  for(const row of app.symbols){
    const signature=JSON.stringify(row.slice(0,6));
    counts.set(signature,(counts.get(signature)||0)+1);
  }
  for(const row of index.symbols){
    const signature=JSON.stringify(row);
    assert(counts.get(signature)>0,'symbol mismatch in '+key+' '+row[0]);
    counts.set(signature,counts.get(signature)-1);
    if(row[1]){
      assert.equal(app.sourceId(row[1]),index.sources[row[1]]);
      assert.ok(row[2]>0);
      mapped++;
    }
    total++;
  }
  assert.equal(index.symbols.length,app.symbols.length);
  assert.equal(Object.keys(index.sources).length+(b.extraPaths||[]).length,app.paths.length);
  if(b.componentId){
    const group=data.componentInputs[b.componentId];
    // The combined system deliberately takes all modules from zpages
    // and the boot image from broadopt. Validate both parent identities.
    const owner=key==='joint'?'zpages':key;
    const doc=input(path.join(root,'analysis/linked',owner+'.json'));
    assert.equal(doc.key,owner);
    assert.equal(doc.resolved,b.componentId);
    if(key==='joint'){
      const donor=input(path.join(root,'builds','zpages','build.json'));
      assert.deepEqual(meta.modules,donor.modules);
      assert.equal(b.componentId,data.builds.zpages.componentId);
      assert.equal(b.image,data.builds.broadopt.image);
      const records=fs.readFileSync(path.join(root,'models','ledger.jsonl'),'utf8').trim().split('\n').map(v=>JSON.parse(v));
      const parent=records.find(r=>r.build==='zpages');
      assert.equal(data.joint.proof.inherited,parent.update.linked_inputs.zpages);
    }
    assert.equal(Object.keys(group).length,Object.keys(b.modules).length);
    assert.deepEqual(b.extraPaths,doc.additional);
    assert.equal(b.partCount,Object.values(group).reduce((n,g)=>n+g.length,0));
    for(const [mod,rows] of Object.entries(group)){
      assert(Object.hasOwn(b.modules,mod));
      for(const [file,p] of rows){
        assert(p.startsWith('@build/')||Object.hasOwn(index.sources,p));
        assert(app.sourceId(p));
        assert(file.endsWith('.o'));
      }
    }
    for(const [p,sha] of Object.entries(b.generated)){
      assert.equal(app.sourceId(p),sha);
      assert(embedded(sha));req.add(sha);
    }
    if(key==='broadbase'){
      const schema=app.answer('Show proc schema');
      assert.equal(schema.evidence.original_rows,203);
      assert.equal(schema.evidence.wide_rows,212);
      for(const r of schema.rows)assert(app.sourceId(r.path));
    }
    const generated=app.answer('Show generated module inputs');
    assert.equal(generated.rows.length,Object.keys(doc.generated).length);
    const module='lib/raid6/raid6_pq.ko';
    const parts=app.answer('Show inputs for '+module);
    assert.deepEqual(parts.evidence,group[module]);
    assert(parts.rows.some(r=>r.path==='@build/lib/raid6/tables.c'));
  }
  for(const [p,hash] of Object.entries(index.sources)){
    assert.equal(app.sourceId(p),hash);req.add(hash);paths++;
    if(data.compact&&!embedded(hash)){
      assert.equal(lib.files[p]?.[2],hash);
      assert(!b.changed.includes(p));
      missing.add(hash);
    }
    if(Object.hasOwn(meta.delta,p))assert.equal(sha(path.join(folder,'source',p)),hash);
  }
  if(b.coverage){
    const traced=raw(path.join(root,'results',key,'fields.json.gz'));
    for(const j of data.jobs){
      const observed=traced.counts[j.id];
      let hits=0;
      for(const [name,n] of Object.entries(observed)) {
        hits+=n;
        assert.equal(app.hits(name)[app.job[j.id].i],n);
      }
      assert.equal(hits,b.coverage.cases[j.id].calls);
    }
  }
  for(const n of Object.keys(b.stats?.workloads||{})){
    assert(app.workload(n).text.length>0);
    runs+=b.stats.repeats;
  }
  if(b.bands){
    const v=app.answer('Which predictions missed the error band?');
    assert.equal(v.title,'Forecast errors');
    assert.equal(v.rows.length,10);
    const test=b.bands.cases;
    assert.equal(b.bands.inside,Object.values(test).filter(t=>!t.missed).length);
    const used=new Set(b.bands.calibrated_on);
    assert.equal(used.size+b.bands.probes.length,25);
    assert(Object.keys(test).every(job=>!used.has(job)));
  }
  if(b.newNames){
    const n=b.newNames,c=n.control;
    assert.equal(c.errors+c.wrong_withheld,n.scores.combined.errors);
    assert.equal(c.offered+c.abstained,c.tested);
    const a=app.answer('Which new functions were seen?');
    assert.equal(a.title,'First-seen functions');
    for(const row of a.rows){
      assert.equal(app.sourceId(row.source[1]),index.sources[row.source[1]]);
    }
    for(const mod of Object.keys(n.byModule)){
      const data=n.byModule[mod];
      for(const name of Object.keys(data).slice(0,2)){
        const [guess,kind]=data[name];
        const r=app.pathLearning(name);
        if(r.source&&guess)assert(r.text.join(' ').includes(guess));
        if(kind==='conflict')assert(!guess);
      }
    }
  }
  assert.equal(app.answer('Where is start_kernel?').source[1],'init/main.c');
  assert.equal(app.answer('mm/filemap.c').build,key);
  assert.equal(app.answer('net/ipv4/proc.c').build,key);
  assert.equal(app.answer('Show coverage').kind,'coverage');
  assert.equal(app.answer('List modules').kind,'modules');
  assert.equal(app.answer('Check predictions').kind,'learning');
  assert.equal(app.answer('What got slower?').kind,b.role==='baseline'||!b.stats?'overview':'ranking');
  console.log('checked',key,index.symbols.length,'symbols,',app.paths.length,'sources');
}
let length=0;
for(const h of req)if(!missing.has(h))length+=source(h).length;
if(data.compact){
  assert(missing.size>0);
  assert.equal(data.compact.versions,req.size);
  assert.equal(data.compact.included,req.size-missing.size);
  assert.throws(()=>source(missing.values().next().value));
}
app.select('mib');
assert.equal(app.answer('Which workloads called netstat_seq_show?').kind,'source');
assert.match(app.answer('Did Redis call it?').text.join(' '),/no resolved calls/);
assert.equal(app.answer('Why did the model miss collector?').id,'collector');
assert.match(app.answer('How accurate was that?').text.join(' '),/Absolute error/);
assert.equal(app.answer('Compare it across builds').kind,'comparison');
assert.equal(app.answer('Where is start_kernel?').source[1],'init/main.c');
assert.equal(app.answer('What changed in this function?').kind,'comparison');
assert.equal(app.answer('mm/filemap.c').build,'mib');
assert.equal(app.answer('Explain the patch').kind,'patch');
assert.equal(app.answer('What about Redis?').id,'redis');
assert.equal(app.answer('Where is never_measured_98765?').title,'No measured answer');
assert.equal(app.identify('f'.repeat(64)).length,0);
{
  const one=data.builds.base, two=data.builds.mib;
  const module=Object.values(one.modules).find(m=>app.identify(m.sha256).some(x=>x.id==='mib')).sha256;
  assert.equal(app.identifySet([one.image,two.image]).status,'inconsistent');
  assert.equal(app.identifySet([module,'f'.repeat(64)]).status,'unknown');
  assert.throws(()=>app.identifySet([]));
  assert.throws(()=>app.identifySet(['short']));
  const shared=app.identifySet([module]);
  assert.equal(shared.status,'shared');
  assert.equal(shared.next.expected,1);
  assert.equal(shared.next.part,'bzImage');
  const combined=app.identifySet([one.image,module,one.image.toUpperCase()]);
  assert.equal(combined.status,'unique');
  assert.equal(combined.matches[0].id,'base');
  assert.equal(combined.matches[0].artifacts.length,2);
  if(data.zram){
    const d=data.zram;
    const boot=app.identifySet([d.boot]);
    assert.equal(boot.matches.length,2);
    assert.equal(boot.next.part,d.path);
    assert.equal(boot.next.expected,1);
    for(const [item,choice] of [['baseline','broadbase'],['candidate','zpages']]){
      const proof=app.identifySet([d.boot,d.module[item].sha256]);
      assert.equal(proof.matches[0].id,choice);
      assert.equal(proof.status,'unique');
    }
  }
}
assert.throws(()=>app.select('unregistered'));
assert.equal(app.sourceId('made_up.c'),null);
assert.throws(()=>source('1'.repeat(64)));
assert.equal(app.answer('Show build smaps').build,'smaps');
const noEntry=app.answer('Where is smaps_page_accumulate?');
assert.equal(noEntry.kind,'missing');
if(data.builds.base.exportTrace){
  assert(app.answer('What did Prometheus reach?').rows.length>0);
  assert(app.answer('Did Prometheus call netstat_seq_show?').text.some(x=>x.includes('40, 20, 8')));
}
app.select('mib');
const qline=app.answer('net/ipv4/proc.c:484');
assert.equal(qline.line,484);
if(data.summary?.probes?.length){
  assert.equal(app.answer('Which tests first?').rows.length,app.b.models.plan.selected.length);
}
app.select('base');app.resume(qline);assert.equal(app.b.id,'mib');
if(data.builds.stack?.history){
  app.select('stack');
  const history=app.answer('Which earlier changes were reused?');
  assert.equal(history.title,'Learning from earlier changes');
  assert.deepEqual(history.rows.map(r=>r.build).sort(),data.builds.stack.spec.members.slice().sort());
}
if(data.tree){
  const t=data.tree, all=t.groups[0];
  assert.equal(all.paths,86682);
  assert.equal(t.keys.length,data.ids.length);
  assert.equal(all.compiled,all.x86_only+all.arm_only+all.both+all.x86_rv+all.rv_only+all.arm_rv+all.all_three);
  assert.equal(app.answer('Show release inventory').rows.length,t.groups.length-1);
  const detail=app.answer('Which builds compiled mm/memory.c?');
  assert.equal(detail.rows.length,data.ids.length);
  assert.equal(detail.path,'mm/memory.c');
  assert(detail.rows.every(r=>r.value.includes('compiled')));
  assert.equal(app.answer('Release inventory for mm').rows.length,data.ids.length);
  const initial=app.b.id;
  assert.equal(app.answer('Release inventory for arch/arm64').rows.length,data.ids.length);
  assert.equal(app.b.id,initial);
  assert.equal(app.answer('Which builds compiled z/no-such-file.c?').rows.length,0);
  for(const [i,key] of data.ids.entries()){
    const direct=new Set(data.builds[key].compiled.filter(p=>!p.startsWith('@build/')));
    assert.equal(Object.values(t.files).filter(v=>app.includesBuild(v[1],data.builds[data.ids[i]].bit)).length,direct.size);
    assert([...direct].every(p=>app.includesBuild(t.files[p]?.[1],data.builds[data.ids[i]].bit)));
  }
}
if (data.library){
  assert.equal(app.answer('arch/m68k/kernel/setup.c').kind,'release');
  assert.equal(app.answer('Open Makefile').title,'Makefile');
  assert.equal(app.sourceId('arch/m68k/kernel/setup.c'),null);
}
for(const key of data.ids){
  const b=app.select(key);
  assert.equal(app.answer('Is CONFIG_SMP enabled?').kind,'configuration');
  assert.equal(app.answer('Compare CONFIG_VFAT_FS across builds').rows.length,data.ids.length);
  assert.equal(app.setting('CONFIG_NO_SUCH_OPTION_FROM_THE_TEST'),null);
  if(b.fileJobs?.['mm/memory.c']?.steps.length){
    const panel=app.answer('Which jobs cover mm/memory.c?');
    assert.equal(panel.kind,'selection');
    assert.equal(panel.path,'mm/memory.c');
    assert.deepEqual(panel.rows.map(r=>r.job),b.fileJobs['mm/memory.c'].steps.map(s=>s.id));
    assert(panel.rows.every(r=>app.job[r.job].split==='train'));
    assert.equal(app.answer('Which workloads cover that file?').kind,'selection');
    assert.equal(app.answer('What jobs cover missing/fake.c?').rows.length,0);
    app.answer('Show net/ipv4/proc.c');
    assert.equal(app.answer('Which jobs cover that file?').path,'net/ipv4/proc.c');
  }
  if(b.budget){
    assert.equal(app.answer('Replay with only 4 training jobs').rows.length,4);
    assert.equal(app.answer('Replay budget with 26 jobs').rows.length,0);
    const last=b.budget.rows.at(-1);
    assert(Math.abs(last.active_mae_pp-last.random_mae_pp)<1e-6);
    assert(Math.abs(last.active_mae_pp-last.cheap_mae_pp)<1e-6);
    assert.equal(app.replayBudget(0).rows.length,0);
    assert.equal(new Set(app.replayBudget(25).rows.map(r=>r.job)).size,25);
  }
  if(b.pathModel){
    const model=app.answer('Show the location model');
    assert.equal(model.kind,'location');
    assert.equal(model.rows.length,b.order+1);
    const first=app.answer('Predict the path for start_kernel');
    assert.equal(first.kind,'location');
    if(b.order)assert.equal(app.guess(app.location('start_kernel')).path,'init/main.c');
    // Check the replay against the independently stored Python mistakes.
    const truth=input(path.join(root,'analysis','locations',key+'.json'));
    for(const [part,sym,predicted,actual,group,support] of truth.wrong_paths.slice(0,4)){
      const h=app.pathHistory(sym,part), item=h.rows[b.order];
      assert.equal(item.state,'wrong');
      assert.equal(item.prediction,predicted);
      assert.equal(item.source[1],actual);
      assert.equal(item.voters.length,support);
      assert.equal(item.image,b.image);
      assert.equal(item.ledger,b.ledger);
    }
    if(b.role==='transfer'){
      const desc=app.learning().text.join(' ');
      assert(desc.includes(b.arch==='arm64'?'on Arm64':b.arch==='riscv64'?'on RISC-V':'on the wider x86-64 build'));
      if(b.arch!=='arm64')assert(!desc.includes('on Arm64'));
    }
    const x=b.pathModel.scores.all;
    assert.equal(x.errors+x.correct+x.abstained,x.resolved);
    assert.equal(x.resolved+b.pathModel.no_target+b.pathModel.duplicate_records,b.functions);
  }
  if(b.deps){
    const g=app.graph();
    assert.equal(g.objects.length,b.objects);
    if(!consumerGraphs.has(b.deps.graph)){
      const truth=raw(path.join(root,'dependencies',b.deps.graph+'.json.gz'));
      assert.deepEqual(g,truth);
      consumerGraphs.add(b.deps.graph);
    }
    const r=app.answer('Which objects use include/linux/mm.h?');
    assert.equal(r.kind,'dependencies');
    assert.equal(r.rows.length,16);
    assert(app.readers('include/linux/mm.h').length>500);
    assert.equal(app.answer('Which files does mm/filemap.o include?').path,'mm/filemap.c');
    assert.equal(app.answer('Which objects reference CONFIG_SMP?').kind,'dependencies');
    assert.equal(app.answer('Which objects include arch/m68k/kernel/setup.c?').rows.length,0);
  }
  if(b.compiler){
    assert.equal(app.answer('Show compiler inputs').kind,'compiler');
    if(b.inline)assert.equal(app.compiler().rows.length,b.inline.accepted);
  }
  if(key==='broadopt'&&b.controlApps?.postgres){
    const pg=app.answer('How did PostgreSQL do?');
    assert(pg.text.some(s=>s.includes('broadbase and broadopt')));
    assert.equal(pg.rows.length,4);
    assert.equal(app.answer('Show wide combined apps').rows.length,14);
    assert.equal(app.answer('How did Node Exporter do?').rows.length,3);
  }
  if(key==='plainopt'&&b.controlApps?.postgres){
    const control=app.answer('PostgreSQL without tracing');
    assert.equal(control.rows.length,4);
    assert(control.text.some(s=>s.includes('45 observations')));
    assert.equal(app.answer('Node Exporter without tracing').rows.length,3);
    assert.equal(app.answer('PostgreSQL trace').kind,'postgres');
  }
  if(b.postgres){
    const score=input(path.join(root,'results','postgres',key,'scores.json'));
    assert.deepEqual(score.cases,b.postgres.cases);
    assert.equal(b.postgres.released,49);
    assert.equal(b.postgres.trained,45);
    assert.equal(app.answer('Compare PostgreSQL builds').rows.length,3);
    const db=app.answer('PostgreSQL pgwrite');
    assert.equal(db.kind,'postgres');
    assert.equal(db.rows.length,8);
    assert(db.text.some(s=>s.includes("64-commits")));
    const trace=app.answer("PostgreSQL trace");
    assert.equal(trace.rows.length,14);
    assert(trace.rows.every(r=>r.build==='base'&&r.source[1]));
  }
  if(b.applications){
    assert.equal(app.answer('How did NGINX do?').kind,'apps');
    assert(app.answer('fio').text.some(s=>s.includes('8388608')));
    assert.equal(app.applications('additional apps trace').rows.length,14);
  }
}
if(data.matched){
  const doc=input(path.join(root,'results','comparisons.json'));
  assert.deepEqual(data.matched,doc);
  assert.equal(doc.ledger,data.ledger);
  const effects=app.answer('Compare builds for Redis');
  assert.equal(effects.kind,'matched');
  assert.equal(effects.rows.length,doc.comparisons.filter(d=>d.panel==='standard').length);
  assert(effects.title.includes('Redis'));
  for(const panel of doc.comparisons){
    assert([7,9].includes(panel.pairs));
    for(const item of [panel.estimates,...Object.values(panel.jobs),...Object.values(panel.groups)]){
      for(const measure of ['kernel','total']){
        const d=item[measure],v=d.before.map((x,i)=>100*(d.after[i]/x-1));
        assert.equal(d.lower,v.filter(p=>p<0).length);
        assert.equal(v.length,panel.pairs);
        assert(Math.abs(d.cost_pct-v.sort((x,y)=>x-y)[(v.length-1)/2])<1e-8);
      }
    }
  }
}
if(data.diagnostics){
  const doc=input(path.join(root,'results/broadcov/diagnostics.json'));
  assert.deepEqual(doc,data.diagnostics);
  assert.equal(doc.pilot.hit_lines,doc.common+doc.only_pilot);
  assert.equal(doc.final.hit_lines,doc.common+doc.only_final);
  assert.equal(app.answer('Show IOMMU diagnostics').title,'IOMMU diagnostic control');
}
for(const [name,lineData] of [['broadcov',data.wideLines],['broadpilot',data.pilotLines]]){
  if(!lineData)continue;
  app.select(name);
  const c=data.builds[name].lineCoverage;
  const records=raw(path.join(root,'results',name,'line-counts.json.gz'));
  let seen=0,lines=0;
  for(const [p,[hash,zip,hit,len]] of Object.entries(lineData)){
    const sheet=JSON.parse(z.gunzipSync(Buffer.from(zip,'base64')));
    assert.deepEqual(sheet,records[p]);
    assert.equal(hit,sheet.filter(v=>v[1]>0).length);
    assert.equal(len,sheet.length);
    seen+=hit;lines+=len;
  }
  assert.equal(c.lines,lines);
  assert.equal(c.hit_lines,seen);
  assert(app.answer('Show coverage for mm/memory.c').text.join(' ').includes(name));
}
if(data.reach){
  app.select('coverage');
  const panel=app.answer('Show combined coverage');
  assert.equal(panel.rows.length,data.reach.panels.length);
  assert.equal(panel.kind,'coverage');
  const file=app.answer('Show coverage for mm/memory.c');
  assert.equal(file.path,'mm/memory.c');
  assert.equal(file.rows.length,data.reach.panels.length);
  for(const r of Object.values(data.reach.total)){
    assert(r.union<=r.measurable);
    assert.equal(data.reach.panels.reduce((t,k)=>t+r['new_'+k],0),r.union);
  }
}
for(const key of ['broadopt','armplusstack','rvstack']){
  if(!data.builds[key])continue;
  const check=app.answer('Show one test for build '+key);
  const study=input(path.join(root,'results',key,'one-test.json'));
  assert.equal(check.build,key);
  assert.equal(check.title,'One new test · '+key);
  assert.deepEqual(check.evidence.study,study);
  assert.equal(check.rows.filter(r=>r.job).length,10);
  assert(check.rows[0].value.includes(study.holdout.scores.one.mae_pp.toFixed(3)));
  assert(!study.holdout_ids.includes(study.selected));
  if(key!=='broadopt'){
    const guard=input(path.join(root,'results',key,'probe-guard.json'));
    assert.deepEqual(check.evidence.guard,guard);
    const {reduced,suppressed,unchanged}=guard.reserved;
    assert.equal(reduced+suppressed+unchanged,10);
    assert(check.rows.some(r=>r.label.includes('donor check')&&
      r.value.includes(guard.holdout.scores.guarded.mae_pp.toFixed(3))));
    for(const c of Object.values(guard.cases)){
      assert(Math.abs(c.retained)<=Math.abs(c.full));
      assert(c.retained*c.full>=0);
    }
  }
}
if(data.builds.rvstack){
  assert.equal(app.answer('How did Redis do on RISC-V?').build,'rvstack');
  assert.equal(app.answer('Show the original kernel').build,'rvbase');
  assert.equal(app.answer('Show the original RISC-V kernel').build,'rvbase');
  assert.equal(app.answer('How did Redis do on riscv64?').build,'rvstack');
}
if(data.builds.armplus){
  assert.deepEqual(data.probes,input(path.join(root,'results/source-probes.json')));
  assert.equal(app.answer('Show wider Arm64 baseline').build,'armplus');
  assert.equal(app.answer('Show compiler probes 9').kind,'unknown');
  for(const budget of [1,4,8,16,32]){
    const out=app.answer('Show compiler probes '+budget);
    assert.equal(out.kind,'location');
    assert(out.title.includes(budget+' request'));
    const rows=data.probes.curves.filter(r=>r.budget===budget);
    assert.equal(rows.length,3);
    for(const [i,r] of rows.entries()){
      assert.equal(r.units,budget);
      assert.equal(r.attempted,r.scorable+r.unlabelled);
      assert.equal(r.scorable,r.offered+r.withheld);
      assert.equal(r.offered,r.correct+r.wrong);
      assert(out.rows[i].value.includes(r.correct_external.toLocaleString('en-US')+' outside primary'));
    }
    const examples=out.rows.filter(r=>r.source);
    assert.equal(examples.length,budget===32?data.probes.examples.length:0);
    for(const {source:s} of examples)assert(data.probes.examples.some(x=>x.module===s[5]&&x.path===s[1]&&x.line===s[2]));
  }
  if(data.builds.armplusstack){
    assert.equal(app.answer('How did Redis do on the wider Arm64 build?').build,'armplusstack');
    assert.equal(app.answer('Show the original kernel').build,'armplus');
  }
}
if(data.builds.armstack){
  assert.equal(app.answer('How did Redis do on Arm64?').build,'armstack');
  assert.equal(app.answer('Show the original kernel').build,'armbase');
}
console.log(JSON.stringify({images,modules,total,mapped,paths,uniqueSources:req.size,sourceBytes:length,runs,ledger:data.ledger}));
