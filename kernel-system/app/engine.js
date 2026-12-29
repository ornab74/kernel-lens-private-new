// SPDX-License-Identifier: GPL-2.0-only
// Shared by the offline page and Node. The vocabulary maps questions to
// measured records, versioned source, or an explicit lack of evidence.
(function (host, make) {
  if (typeof module === 'object' && module.exports) module.exports = make;
  else host.KernelLens = make;
})(globalThis, function KernelLens(data) {
  'use strict';
  const title = n => data.jobs.find(j => j.id === n)?.title || n;
  const job = Object.fromEntries(data.jobs.map((x,i) => [x.id,{...x,i}]));
  const fmt = n => new Intl.NumberFormat('en-US').format(n);
  const pp = n => Math.abs(n).toFixed(2) + '%';
  const delta = n => Math.abs(n) < .005 ? 'under 0.01% change' : pp(n) + (n > 0 ? ' fewer' : ' more');
  const builds = data.builds;
  // Small masks are exact JS bitwise operands. Newer revisions can exceed
  // both the 32-bit operator limit and the 53-bit JSON number limit.
  const wideMasks=new Map();
  function wideInteger(x){
    let value=wideMasks.get(x);
    if(value===undefined){
      value=BigInt(x);
      wideMasks.set(x,value);
    }
    return value;
  }
  function includesBuild(mask,bit){
    if(!mask||!bit)return false;
    if(typeof mask==='number'&&typeof bit==='number')return (mask&bit)!==0;
    return (wideInteger(mask)&wideInteger(bit))!==0n;
  }
  let current, table, index, paths, locations, previous;
  const emitted = new Set(data.inventory);
  const traceable = new Set(data.available);
  const aliases = {sqlite:'sqlwal',gcc:'cc',make:'cc',shell:'fork',wal:'sqlwal',memory:'memstat',
    git:'gitindex',database:'sqlwal','netstat -s':'nettools','netstat -i':'netdev',
    'proc/net/netstat':'netstat','proc/net/snmp':'snmp','proc/net/dev':'interfaces',
    'proc/meminfo':'memstat','proc/self/smaps':'smaps','proc/vmstat':'memstat'};
  const shortcuts = {original:'base',baseline:'base',upstream:'base',final:data.default,selected:data.default};
  function select(key) {
    if (!Object.hasOwn(builds,key)) throw new Error('Unknown kernel revision');
    current = builds[key];
    table = data.symbols.filter(r => includesBuild(r[6],current.bit));
    index = new Map(); locations = new Map();
    for (const r of table) {
      if (!index.has(r[0])) index.set(r[0], []);
      index.get(r[0]).push(r);
      if (r[1]) {
        if (!locations.has(r[1])) locations.set(r[1], []);
        locations.get(r[1]).push(r);
      }
    }
    paths = Object.keys(data.files).filter(p => sourceId(p)).sort();
    previous = null;
    return current;
  }
  function sourceId(path, key=current.id) {
    const bit=builds[key]?.bit;
    return Object.entries(data.files[path] || {}).find(([,mask])=>includesBuild(mask,bit))?.[0] || null;
  }
  function releasePath(path){return !!data.library && emitted.has(path)}
  const expandedGraphs=new WeakMap();
  function graph(key=current.id){
    const g=data.depGraphs?.[builds[key]?.deps?.graph];
    if(!g)return null;
    if(!g.readerFormat)return g;
    if(g.readerFormat!=='gap-run-1')throw new Error('Unknown dependency encoding');
    if(expandedGraphs.has(g))return expandedGraphs.get(g);
    const limit=g.objects.length;
    const rows=g.readers.map(row=>{
      let n=0,top=-1;
      for(const step of row){
        if(!Number.isSafeInteger(step)||step===-1)throw new Error('Bad dependency gap');
        n+=step<0?-step:1;
        top+=step<0?-step:step+1;
        if(top>=limit)throw new Error('Dependency references an unknown object');
      }
      if(!n)throw new Error('No consumers for this dependency');
      const values=new Array(n);
      let j=0,last=-1;
      for(const step of row){
        if(step<0){for(let k=0;k< -step;k++)values[j++]=++last;}
        else {last+=step+1;values[j++]=last;}
      }
      return values;
    });
    const {readerFormat,readers,...rest}=g;
    const full={...rest,readers:rows};
    expandedGraphs.set(g,full);
    return full;
  }
  function readers(name,key=current.id){
    const g=graph(key);
    const column=g && (name.startsWith('CONFIG_') ? g.options : g.paths);
    if(!column || !Object.hasOwn(column,name))return [];
    return g.readers[column[name]].map(i=>({object:g.objects[i],path:g.sources[i]}));
  }
  function setting(name,key=current.id){
    const t=data.settings?.[builds[key]?.config];
    return t && Object.hasOwn(t,name)? t[name] : null;
  }
  function configAnswer(key,multi){
    const names=multi?data.ids:[current.id];
    const rows=names.map(k=>{
      const v=setting(key,k), use=graph(k)?fmt(readers(key,k).length)+' references':'no dependency record';
      return {label:builds[k].title,build:k,value:(v??'absent')+' · '+use};
    });
    return {kind:'configuration',title:key,text:[
      (setting(key)===null?'This option has no entry in the selected configuration.':key+' = '+setting(key)+' in '+current.title+'.'),
      'y means built in, m selects a module and n means explicitly disabled. An absent option has no recorded value. References count compiler inputs that Kbuild tracks for changes in this option. They do not prove that a code path ran.'
    ],rows};
  }
  function dependencies(key){
    const g=graph(), cfg=key.startsWith('CONFIG_'), ids=readers(key);
    const msg=!g?'No Kbuild dependency graph is available for this build.':
        fmt(ids.length)+' compilation units list this '+(cfg?'configuration flag':'file')+' in their Kbuild records.';
    return {kind:'dependencies',title:key,path:(!cfg&&(sourceId(key)||releasePath(key)))?key:null,
      text:[msg,'This includes indirect includes. A dependency does not prove that code reached the final image or executed in a workload.'+
           (ids.length>16?' Showing the first 16 objects in path order. The source view can export the full list.':'')],
      rows:ids.slice(0,16).map(r=>({label:r.object,path:r.path,value:r.path}))};
  }
  function objectAnswer(key){
    const g=graph(), i=g?g.objects.indexOf(key):-1;
    if(i<0)return {kind:'unknown',title:key,text:['There is no such object in the selected source dependency record.'],rows:[]};
    const names=Object.keys(g.paths).filter(p=>g.readers[g.paths[p]].includes(i));
    const cfg=Object.keys(g.options).filter(p=>g.readers[g.options[p]].includes(i));
    return {kind:'object',title:key,path:g.sources[i],
      text:['Kbuild compiled '+g.sources[i]+' with '+fmt(names.length)+' tracked source inputs and '+fmt(cfg.length)+' configuration references.',
      'The source link opens the primary input. The rows show up to 16 other files. Generated files and compiler headers outside this release are excluded.'],
      rows:names.filter(p=>p!==g.sources[i]).slice(0,16).map(path=>({label:path,path,value:sourceId(path)?'pinned':'release'}))};
  }
  function hits(symbol, key=current.id) {
    return data.hits[key]?.[symbol] || null;
  }
  function observed(symbol, key=current.id) {
    const h=hits(symbol,key);
    return h ? data.jobs.map((j,i)=>({id:j.id,calls:h[i]})).filter(r=>r.calls>0)
      .sort((a,b)=>b.calls-a.calls) : [];
  }
  function byFile(path) {
    const seen = new Set(), total = data.jobs.map(()=>0);
    for (const r of locations.get(path) || []) {
      const name = r[0], h=hits(name);
      if (r[5] || !h || seen.has(name) || current.unlocated?.includes(name)) continue;
      seen.add(name);
      h.forEach((v,i)=>total[i]+=v);
    }
    return {names:seen.size,calls:total.reduce((a,b)=>a+b,0),total};
  }
  function hot(id, limit=12) {
    const k = job[id]?.i;
    if (k==null) return [];
    return Object.entries(data.hits[current.id]||{}).filter(([,values])=>values[k]>0)
      .map(([name,values])=>({name,hits:values[k],row:location(name)}))
      .sort((a,b)=>b.hits-a.hits || a.name.localeCompare(b.name)).slice(0,limit);
  }
  function location(name) {
    if (current.unlocated?.includes(name)) return null;
    const rows=(index.get(name)||[]).filter(r=>!r[5]);
    return rows.length===1 && rows[0][1] ? rows[0] : null;
  }
  // Many builds share identical module bytes. Keep every matching context.
  let identities;
  function identify(hash) {
    if(!identities){
      identities=new Map();
      const remember=(token,id,part)=>{
        if(!token)return;
        const k=token.toLowerCase();
        if(!identities.has(k))identities.set(k,[]);
        identities.get(k).push({id,part});
      };
      for(const b of Object.values(builds)){
        for(const [part,tag] of [[b.bootFile || 'bzImage',b.image],['vmlinux',b.elf],['Build ID',b.buildID]])
          remember(tag,b.id,part);
        for(const [part,m] of Object.entries(b.modules)){
          remember(m.sha256,b.id,part);
          if(m.build_id!==m.sha256)remember(m.build_id,b.id,part);
        }
      }
    }
    return (identities.get(hash.toLowerCase())||[]).slice();
  }

  // Find the next file with the smallest expected number of surviving contexts.
  // Missing files provide no evidence. All remaining builds have equal weight.
  function nextFile(ids){
    if(ids.length<2)return null;
    const choices=ids.map(id=>builds[id]), first=choices[0], n=choices.length;
    let best=null;
    function assess(part,read){
      const groups=new Map();
      for(const b of choices){
        const code=read(b);
        if(!code)return;
        groups.set(code,(groups.get(code)||0)+1);
      }
      if(groups.size<2)return;
      const sizes=[...groups.values()].sort((a,b)=>b-a), score=sizes.reduce((t,k)=>t+k*k,0);
      if(!best||score<best.sumSquares||score===best.sumSquares&&sizes[0]<best.worst)
        best={part,sumSquares:score,expected:score/n,worst:sizes[0],groups:sizes.length,sizes,remaining:n};
    }
    assess(first.bootFile||'bzImage',b=>(b.bootFile||'bzImage')===(first.bootFile||'bzImage')?b.image:null);
    if(best?.groups===n)return best;
    for(const path of Object.keys(first.modules).sort()){
      assess(path,b=>b.modules[path]?.sha256);
      if(best?.groups===n)return best;
    }
    assess('vmlinux',b=>b.elf);
    return best;
  }
  function identifySet(values,chooseNext=true){
    if(!Array.isArray(values)||!values.length||values.some(x=>typeof x!=='string'||!/^[0-9a-f]{64}$/i.test(x)))
      throw new Error('Use one or more full SHA-256 file digests.');
    const hashes=[...new Set(values.map(s=>s.toLowerCase()))];
    const files=hashes.map(hash=>{
      const map=new Map();
      for(const r of identify(hash)){
        const b=builds[r.id];
        const actual=r.part==='vmlinux'?b.elf:r.part===(b.bootFile||'bzImage')?b.image:b.modules[r.part]?.sha256;
        if(actual!==hash)continue;
        if(!map.has(r.id))map.set(r.id,[]);
        map.get(r.id).push(r.part);
      }
      return map;
    });
    const unknown=hashes.filter((_,i)=>!files[i].size);
    const matches=data.ids.filter(id=>files.every(m=>m.has(id))).map(id=>({
      id,artifacts:files.map((m,i)=>({part:m.get(id).join(' or '),sha256:hashes[i]}))}));
    const next=chooseNext?nextFile(matches.map(m=>m.id)):null;
    const status=unknown.length?'unknown':!matches.length?'inconsistent':matches.length===1?'unique':'shared';
    return {status,hashes,unknown,matches,next};
  }
  // Keep the active build unchanged. A release path shared across unrelated
  // parts is insufficient. Require a function location for the same supplied
  // artifact in every remaining context, plus a single source digest.
  let byPart;
  function commonSources(values,requested=null){
    const proof=identifySet(values,false);
    if(proof.status==='unknown'||proof.status==='inconsistent')
      throw new Error('Common source requires a matching set of registered binaries.');
    const candidates=proof.matches.map(m=>m.id);
    const allowed=new Set(candidates);
    const all=candidates.reduce((mask,id)=>mask|BigInt(builds[id].bit),0n);
    const needs=new Map(),parts=new Set();
    for(const hash of proof.hashes){
      const required=new Map(),seen=new Set();
      for(const {id,part} of identify(hash)){
        if(!allowed.has(id))continue;
        const b=builds[id],core=part==='vmlinux'||part===(b.bootFile||'bzImage');
        const actual=part==='vmlinux'?b.elf:core?b.image:b.modules[part]?.sha256;
        if(actual!==hash)continue;
        // One binary could occur with several part names. Cover them all.
        const name=core?'':part;
        required.set(name,(required.get(name)||0n)|BigInt(b.bit));
        parts.add(name);
        seen.add(id);
      }
      if(seen.size!==candidates.length)throw new Error('Incomplete artifact record.');
      needs.set(hash,required);
    }
    if(!byPart){
      byPart=new Map();
      for(const row of data.symbols){
        if(!row[1])continue;
        const part=row[5]||'';
        if(!byPart.has(part))byPart.set(part,[]);
        byPart.get(part).push(row);
      }
    }
    const paths=new Map();
    for(const part of parts)for(const row of byPart.get(part)||[]){
      const p=row[1];
      if(requested!==null&&p!==requested)continue;
      const mask=BigInt(row[6])&all;
      if(!mask)continue;
      if(!paths.has(p))paths.set(p,new Map());
      const perPart=paths.get(p);
      perPart.set(part,(perPart.get(part)||0n)|mask);
    }
    const files=[];
    for(const path of [...paths.keys()].sort()){
      const versions=Object.entries(data.files[path]||{}).filter(([,mask])=>(BigInt(mask)&all)!==0n);
      if(versions.length!==1||(BigInt(versions[0][1])&all)!==all||!/^[a-f0-9]{64}$/.test(versions[0][0]))continue;
      const via=[];
      for(const [hash,required] of needs){
        const mapped=paths.get(path);
        if([...required].every(([part,mask])=>((mapped.get(part)||0n)&mask)===mask))via.push(hash);
      }
      if(via.length)files.push({path,sha256:versions[0][0],via});
    }
    return {status:proof.status,hashes:proof.hashes,candidates,files};
  }
  function storagePanels(a,b){
    const ram=data.zram, joint=data.joint, results=[];
    if(!ram||a.candidates.length!==1||b.candidates.length!==1)return results;
    const left=a.candidates[0],right=b.candidates[0];
    // A shared kernel can be combined with two different drivers. Require
    // evidence for the kernel and the corresponding module on each side.
    for(const side of [a,b]){
      const system=builds[side.candidates[0]],driver=system.modules[ram.path];
      if(!driver||!side.hashes.includes(driver.sha256)||
         ![system.image,system.elf].some(h=>side.hashes.includes(h)))return results;
    }
    function add(panel,title,group,kind,proof){
      results.push({panel,title,contrast:kind,pairs:group.kernel.before.length,
        kernelCostPct:-group.kernel.change_pp,totalCostPct:-group.total.change_pp,
        lower:group.kernel.lower,source:proof});
    }
    if(left==='broadbase'&&right==='zpages'){
      const a=ram.outcomes.groups.real,m=ram.mounted.observed;
      add('zram','Direct writes to zram',a.write,'writes','results/zpages/evaluation.json');
      add('mounted','Ext4 applications on zram',m.groups.all,'mounted','results/zpages/mounted.json');
    }
    if(joint){
      const labels={combined:'Both changes',driver:'Driver on reference kernel',kernel:'Optimized kernel with original driver',
                    driver_on_kernel:'Driver on optimized kernel',kernel_on_driver:'Optimized kernel with changed driver'};
      for(const [role,pair] of Object.entries(joint.plan.edges)){
        if(left===pair[0]&&right===pair[1]){
          add('joint','Ext4 four-kernel study · '+labels[role],joint.observed.groups.all.pairs[role],
              role,'results/joint/observed.json');
        }
      }
    }
    return results;
  }
  function compareSources(before,after){
    const a=commonSources(before),b=commonSources(after);
    const old=new Map(a.files.map(f=>[f.path,f])),next=new Map(b.files.map(f=>[f.path,f]));
    const changed=[],beforeOnly=[],afterOnly=[],panels=[];
    let identical=0;
    for(const [p,f] of old){
      if(!next.has(p)){beforeOnly.push(p);continue}
      const g=next.get(p);
      if(f.sha256===g.sha256){identical++;continue}
      changed.push({path:p,before:f.sha256,after:g.sha256,viaBefore:f.via,viaAfter:g.via});
    }
    for(const p of next.keys())if(!old.has(p))afterOnly.push(p);
    if(a.candidates.length===1&&b.candidates.length===1){
      for(const d of data.matched?.comparisons||[]){
        if(d.reference!==a.candidates[0]||d.build!==b.candidates[0])continue;
        panels.push({panel:d.panel,pairs:d.pairs,kernelCostPct:d.estimates.kernel.cost_pct,
          totalCostPct:d.estimates.total.cost_pct});
      }
    }
    panels.push(...storagePanels(a,b));
    const describe=s=>({hashes:s.hashes,candidates:s.candidates,mappedPaths:s.files.length});
    return {release:data.release,before:describe(a),after:describe(b),identical,changed,
      beforeOnly,afterOnly,panels,
      scope:'Only files with verified source and a mapped function in every matching build on that side are comparable. One-sided paths can reflect missing mappings. Measured changes apply to entire build pairs.'};
  }
  function identifyAnswer(values){
    const info=identifySet(values), next=info.next;
    const messages={
      unknown:'One or more supplied files are unrecognized. No mapping was assigned.',
      inconsistent:'The files are recognized separately, but no recorded build contains all of them.',
      unique:'One source context matches every supplied file.',
      shared:info.matches.length+' source contexts match the supplied file evidence.'};
    const text=[messages[info.status]];
    if(next)text.push(next.worst===1?
      `Next file to check · ${next.part}. An exact match distinguishes all ${next.remaining} remaining builds.`:
      `Next file to check · ${next.part}. It separates the remaining builds into ${next.groups} groups. With equal weight per build, an exact match leaves ${next.expected.toFixed(2)} candidates on average and at most ${next.worst}.`);
    if(info.status==='shared'&&!next)text.push('No other file shared across all these builds distinguishes their source contexts.');
    text.push(...info.hashes);
    return {kind:'identity',title:info.status==='unknown'?'Unrecognized identity':info.status==='inconsistent'?
      'Incompatible files':'Registered artifact'+(info.hashes.length>1?'s':''),text,
      evidence:info,rows:info.matches.map(m=>({label:builds[m.id].title,value:m.artifacts.map(x=>x.part).join(' · '),build:m.id}))};
  }
  function rank(query, limit=12) {
    const q=query.trim().toLowerCase();
    if (!q) return [];
    const found=[];
    for(const p of paths) {
      const lower=p.toLowerCase();
      if(lower===q || lower.endsWith('/'+q)) found.push({path:p,score:-4});
      else if (q.length >= 3 && lower.includes(q)) found.push({path:p,score:2});
    }
    if(data.library && (q.length>=3 || q.includes('/'))) {
      const active=new Set(paths);
      for(const p of data.inventory){
        const k=p.toLowerCase();
        if(!active.has(p)&&k.includes(q))found.push({path:p,release:true,dependency:graph()?.paths[p]!=null,score:k===q?-4:k.endsWith('/'+q)?-2:3});
      }
    }
    for (const [name,rows] of index) {
      const k=name.toLowerCase();
      if (!k.includes(q)) continue;
      for (const row of rows) found.push({row,path:row[1],score:(k===q?-5:k.startsWith(q)?0:2)
        + (row[1]?0:1) + Math.min(.9,k.length/200)});
    }
    return found.sort((a,b)=>a.score-b.score || (a.path||'').localeCompare(b.path||'')).slice(0,limit);
  }
  function jobFor(q) {
    const clean=q.toLowerCase();
    for (const k of Object.keys(aliases).sort((a,b)=>b.length-a.length))
      if ((k.includes('/') || k.includes(' ')) && clean.includes(k)) return aliases[k];
    const words=clean.match(/[a-z0-9_]+/g)||[];
    return words.find(w=>Object.hasOwn(job,w)) ||
           words.map(w=>Object.hasOwn(aliases,w)?aliases[w]:null).find(Boolean);
  }
  function buildFor(q){
    const clean=q.toLowerCase().replace(/(?:[\w.-]+\/)+[\w.+-]+\.\w+\b/g,'');
    const words=clean.match(/[a-z0-9_-]+/g)||[];
    const explicit=clean.match(/\b(?:build|revision|image|version|kernel)\s+([a-z0-9_-]+)\b/);
    if(explicit && Object.hasOwn(builds,explicit[1]))return explicit[1];
    const comparing=/compar| vs |versus|against|differ/i.test(clean);
    const arm=/\b(arm64|arm|aarch64)\b/.test(clean);
    const riscv=/\b(risc[ -]?v(64)?|rv64)\b/.test(clean);
    if(riscv&&builds.rvbase){
      if(/\b(baseline|original|upstream)\b/.test(clean)||!builds.rvstack)return 'rvbase';
      return 'rvstack';
    }
    if(builds.joint&&/\b(joint|combined zram|four[- ]way|both changes|driver interaction)\b/.test(clean))return 'joint';
    if(builds.zpages&&/\bzram\b/.test(clean)&&!current.ramTrace&&!current.jointTrace&&!/\b(baseline|broadbase|module|original|config)\b/.test(clean))return 'zpages';
    if(arm&&/\b(wide|wider)\b/.test(clean)&&builds.armplus){
      if(/\b(baseline|original|upstream)\b/.test(clean)||!builds.armplusstack)return 'armplus';
      return 'armplusstack';
    }
    if(!arm&&/\b(wide|wider)\b/.test(clean) && builds.broadstack){
      if(/\b(pilot|broadpilot)\b/.test(clean)&&builds.broadpilot)return 'broadpilot';
      if(/\b(baseline|original|upstream)\b/.test(clean))return 'broadbase';
      if(/\b(coverage|instrumented|broadcov)\b/.test(clean)&&builds.broadcov)return 'broadcov';
      if(builds.broadopt&&/\b(compiler|combined|optimized|optimised|tuned|broadopt|applications|postgresql|exporter|apps)\b/.test(clean))return 'broadopt';
      return 'broadstack';
    }
    const x86=/\b(x86_64|x86|x86-64)\b/.test(clean);
    if (!comparing && /\b(baseline|original|upstream)\b/.test(clean))
      return arm && builds.armbase ? 'armbase' : x86 ? 'base' : (current.reference || 'base');
    if (arm && !x86 && builds.armstack)return 'armstack';
    if (x86 && !arm && current.arch!=='x86_64')return data.default;
    for (const w of words) if (Object.hasOwn(shortcuts,w) && !['baseline','original','upstream'].includes(w)) return shortcuts[w];
    return words.find(w=>Object.hasOwn(builds,w) && !Object.hasOwn(job,w) &&
      w!=='coverage' && w!=='base' && (words.length===1 || /\b(in|use|about|on|show|switch|select|for)\b/.test(clean)));
  }
  function history(row, multi=false){
    const [name,path,line]=row;
    const changes=[];
    const targets=multi?data.ids:[current.reference||'base',current.id];
    const out=sourceAnswer(row);
    const notes=[];
    for (const id of new Set(targets)) {
      const b=builds[id];
      const other=data.symbols.filter(r=>r[0]===name && r[5]===row[5] && includesBuild(r[6],b.bit));
      if(other.length!==1){
        changes.push({label:b.title,value:other.length?'Ambiguous':'No standalone entry',build:id});
        continue;
      }
      const r=other[0], tag=r[1] && sourceId(r[1],id);
      const calls=b.coverage && !b.unlocated?.includes(name) && !r[5] ? hits(name,id) : null;
      const value=fmt(r[3])+' B'+(r[1]?' · line '+r[2]:'')+(calls?' · '+fmt(calls.reduce((a,b)=>a+b,0))+' calls':'');
      changes.push({label:b.title,value,build:id,source:r});
      if(id!==current.id && !multi){
        const before=tag && tag===sourceId(path);
        if(tag&&path)notes.push(before?'This source file is identical to the reference. Compiler output and other files can still differ.':
          'This source file differs from the reference. The patch view shows the edits.');
        if(r[3]!==row[3])notes.push('Code size changed from '+fmt(r[3])+' to '+fmt(row[3])+' bytes.');
      }
    }
    return {...out,kind:'comparison',rows:changes,
      text:[...notes, multi?'Each row comes from its own debug information. Call counts come from separate profiling runs.':'The comparison uses the original kernel on the same architecture.',...out.text.slice(0,1)]};
  }
  function jobHistory(id) {
    const rows=[];
    for(const b of Object.values(builds)){
      const x=b.stats?.workloads[id];if(!x)continue;
      rows.push({label:b.title,value:b.role==='baseline'?'Reference':delta(x.change_pp),build:b.id});
    }
    return {kind:'comparison',id,title:title(id),text:['Each value compares with the original kernel of the same architecture. Use the individual builds to inspect variation across repetitions.'],rows};
  }
  function explain(id){
    const b=current, change=b.stats?.workloads?.[id];
    const reply=workload(id), plan=b.models.early||b.models.forecast;
    const sample=plan?.cases?.[id];
    if(!sample||!change)return reply;
    const miss=Math.abs(sample.predicted_pp-change.change_pp);
    const text=['For '+title(id)+', the early estimate was '+delta(sample.predicted_pp)+' kernel instructions. The measured result was '+delta(change.change_pp)+'. Absolute error was '+miss.toFixed(3)+' percentage points.'];
    const m=b.models.training?.cases?.[id];
    if(m)text.push('The 25-job estimate was '+delta(m.predicted_pp)+'. This job was '+(job[id].split==='train'?'included in that fit.':'held out of that fit.'));
    if(sample.parts)text.push('Estimated contributions in percentage points by change, with positive values indicating savings. '+Object.entries(sample.parts).map(([k,n])=>k+' '+n.toFixed(3)).join(', ')+'.');
    if(b.role==='transfer')text.push('The initial x86-64 estimate for this job was '+delta(b.models.forecast.cases[id].predicted_pp)+'. The '+(b.arch==='arm64'?'Arm64':b.arch==='riscv64'?'RISC-V':'wider x86-64')+' model used the selected jobs to update that starting point.');
    text.push('Weights describe transfer from calibration jobs. They are signed and can exceed one.');
    const rows=(sample.donors||[]).map(([n,v])=>({label:n,value:v.toFixed(4),job:n.split(' / ').pop()}));
    return {kind:'workload',id,title:title(id),text,rows};
  }
  function focused(row,id){
    const out=sourceAnswer(row);
    const k=job[id].i, count=hits(row[0])?.[k];
    if(row[5] || !location(row[0]) || !current.coverage)out.text.unshift('No uniquely attributable trace evidence for this function and job.');
    else out.text.unshift(count?title(id)+' recorded '+fmt(count)+' calls to '+row[0]+'.':title(id)+' recorded no resolved calls to this name. This does not rule out inlining or untraced execution.');
    out.rows=out.rows.filter(r=>r.job===id);
    return out;
  }
  function workload(id) {
    const b=current, r=b.stats?.workloads[id], model=b.models.early||b.models.forecast;
    const pre=model?.cases?.[id], label=title(id), c=b.coverage?.cases?.[id];
    const out={kind:'workload',id,title:label,rows:[],text:[]};
    if (r && b.role!=='baseline') {
      out.text.push(`${delta(r.change_pp)} kernel instructions for ${b.title} versus the original. Median counts were ${fmt(r.before)} before and ${fmt(r.after)} after.${b.stats.paired?' Differences use the median of matched pairs.':''}`);
      out.text.push(`${r.lower_count} of ${r.runs.length} comparisons favored the new image. Observed range from ${delta(r.min_pp)} to ${delta(r.max_pp)}.`);
      if (pre) {
        out.text.push(`Early estimate of ${delta(pre.predicted_pp)}. Model status was ${pre.status}.${pre.donors?.length?' Main evidence came from '+pre.donors.slice(0,3).map(d=>d[0]).join(', ')+'.':''}`);
      }
    } else if (r) out.text.push(`The original kernel used a median of ${fmt(r.before)} kernel instructions over ${b.stats.repeats} fresh boots.`);
    if (c) {
      out.text.push(`The separate profile resolved ${fmt(c.calls)} function calls across ${fmt(c.names)} names, including startup and kernel background work.`);
      for (const h of hot(id,8)) out.rows.push({label:h.name,value:fmt(h.hits)+' calls',source:h.row});
    } else out.text.push('No separate per-workload function trace is registered for this build.');
    return out;
  }
  // The vote uses only confirmed labels supplied by *earlier* builds. The
  // current row contributes only its identity, binding and code size.
  function pathVote(b,bytes,binding,examples){
    let best=-1, voters=[];
    for(const {key,path,size,bind} of examples){
      const p=builds[key];
      const level=8*(p.arch===b.arch)+4*(p.config===b.config)+2*(size===bytes)+(bind===binding);
      if(level>best){voters=[];best=level}
      if(level===best)voters.push({key,path});
    }
    const files=new Set(voters.map(v=>v.path));
    return {voters,path:files.size===1?voters[0].path:null,level:best};
  }
  function guess(row){
    const [name,,,bytes,binding,mod]=row;
    if(!current.pathModel || (index.get(name)||[]).filter(x=>x[5]===mod).length!==1)return null;
    const candidates=data.symbols.filter(r=>r[0]===name&&r[5]===mod);
    const examples=[];
    for(const key of data.ids.slice(0,current.order)){
      const records=candidates.filter(r=>includesBuild(r[6],builds[key].bit));
      if(records.length!==1 || !records[0][1])continue;
      const r=records[0];
      examples.push({key,path:r[1],size:r[3],bind:r[4]});
    }
    return pathVote(current,bytes,binding,examples);
  }
  // The text maps are run-length encodings of unchanged blocks. A gap
  // supplies no aligned location, so it cannot silently shift deleted code.
  function lineChoice(key,size,bind,examples){
    if(!examples.length||!data.lineTransfer)return null;
    const model=data.lineTransfer, target=model.builds[key], b=builds[key];
    const edition=(id,p)=>Object.hasOwn(model.builds[id].changes,p)?model.builds[id].changes[p]:'release';
    const current=p=>edition(key,p);
    let nearest,identical,best=-1,sameBest=-1;
    for(const r of examples){
      const ref=builds[r.key];
      const grade=8*(ref.arch===b.arch)+4*(ref.config===b.config)+2*(r.size===size)+(r.bind===bind);
      if(grade>=best){nearest=r;best=grade}
      if(grade>=sameBest&&edition(r.key,r.path)===current(r.path)){identical=r;sameBest=grade}
    }
    const options=new Map(),voters=[];
    let primary;
    const last=examples.at(-1);
    for(const [slot,r] of [last,nearest,identical].entries()){
      if(!r)continue;
      const x=builds[r.key], a=edition(r.key,r.path), d=current(r.path);
      const loc=r.path+':'+r.line, same=a===d;
      let shifted=loc,anchored=true;
      if(!same){
        const map=model.motions[r.path]?.[a+'>'+d];
        if(!map)throw Error('Missing verified edit alignment for '+r.path);
        const hit=map.find(([start,end])=>r.line>=start&&r.line<=end);
        shifted=hit?r.path+':'+(r.line+hit[2]):null;
        anchored=!!hit?.[3];
      }
      if(slot===1)primary=shifted||loc;
      const ma=b.arch===x.arch, mc=b.config===x.config, ms=size===r.size, mb=bind===r.bind;
      for(const [j,point] of [loc,shifted].entries()){
        if(!point)continue;
        if(!options.has(point))options.set(point,new Array(18).fill(0));
        const v=options.get(point);
        v[slot*2+j]=1;
        const flags=[ma,mc,ms,mb,same,ma&&ms&&mb,mc&&ms&&mb&&same,j&&loc!==shifted,j&&anchored,!j&&!shifted];
        for(let i=0;i<flags.length;i++)if(flags[i])v[6+i]=1;
        v[16+j]++;
      }
      voters.push({key:r.key,path:['Most recent','Closest build','Same source'][slot]+' · '+loc+
        (shifted===loc?'':shifted?' → '+shifted:' · no matched line')});
    }
    const order=[...options.keys()].sort((a,b)=>{
      if(a===b)return 0;
      if(a===primary)return -1;
      if(b===primary)return 1;
      const p=a.slice(0,a.lastIndexOf(':')),q=b.slice(0,b.lastIndexOf(':'));
      return p===q?Number(a.slice(p.length+1))-Number(b.slice(q.length+1)):p<q?-1:1;
    });
    const scores=order.map(p=>options.get(p).reduce((s,x,i)=>s+x*target.weights[i],0));
    const res=order[scores.indexOf(Math.max(...scores))];
    return {last:last.path+':'+last.line,nearest:primary,prediction:res,voters,options:order};
  }
  function confidenceAudit(input){
    const results=data.firstLines?.confidence?.builds;
    const out={kind:'confidenceAudit',title:'Confidence audit',text:[],rows:[]};
    if(!results){
      out.text.push('This edition does not include a comparison of confidence estimates.');
      return out;
    }
    const labels={original:'Original',disjoint:'Count once',empirical:'Past accuracy'};
    const key=input.toLowerCase().replace(/^(show )?confidence audit\b/,'').replace(/[?!.]+$/,'').trim();
    if(key&&!Object.hasOwn(results,key)){
      out.title='No confidence audit for this build';
      out.rows.push({label:'Available results',value:'All builds',ask:'Show confidence audit'});
      return out;
    }
    if(!key){
      out.text.push('Three estimates rate the same proposed file and line. The original model counts nested groups. Count once separates them. Past accuracy uses previous builds with similar scores.',
        'Brier score measures mean squared probability error across all testable proposals. Smaller is better. Select a build to see which location each estimate would check first.');
      for(const [id,b] of Object.entries(results)){
        const h=b.methods.original.above_9996;
        out.rows.push({label:id+' · '+b.stage,value:fmt(h.misses)+' misses in '+fmt(h.n)+' estimates at 99.96% or higher',ask:'Show confidence audit '+id});
      }
      return out;
    }
    const result=results[key], all=result.methods.original.all, high=result.methods.original.above_9996;
    out.title=key+' · confidence audit';
    out.text.push(result.stage==='before registration'?'RISC-V predictions and review order saved before registration.':'ARM development replay. These results were known when the rules were set.',
      'The proposed locations had '+fmt(all.misses)+' misses among '+fmt(all.n)+' labels. Each estimate below uses those same choices. Smaller Brier scores are better.',
      'Of '+fmt(high.n)+' testable original scores at 99.96% or higher, '+fmt(high.misses)+' were wrong. The review budget covers the least certain 1% in this group, rounded up. Missing labels leave a slot unused.');
    for(const [k,label] of Object.entries(labels)){
      const a=result.methods[k], check=a.review, info=check.first;
      out.text.push(label+' · Brier '+(a.all.brier==null?'n/a':a.all.brier.toFixed(8))+
        ' · expected '+a.above_9996.expected.toFixed(4)+' misses in the high group · found '+fmt(check.misses)+
        ' in '+fmt(check.labelled)+' of '+fmt(check.asked)+' planned checks.');
      if(info){
        const where=info.file+':'+info.line, title=info.symbol+' in '+(info.module||'vmlinux');
        const row={label:label+' · '+info.symbol,value:'First check · '+where+' · '+
          (info.exact==null?'no label':info.exact?'matched':'missed')};
        if(info.exact!=null)row.ask='First entry for '+title;
        out.rows.push(row);
      }
    }
    out.text.push('Each check asks whether the compiler points to the proposed file and line. A result only verifies that one function. Predictions never replace compiler links.');
    out.rows.push({label:'Compare builds',value:'Confidence audit',ask:'Show confidence audit'},
                  {label:'Study the line choices',value:key,ask:'Show first appearances '+key});
    return out;
  }
  function firstAppearance(input){
    const d=data.firstLines, out={kind:'firstLines',title:'First appearances',text:[],rows:[]};
    if(!d){out.text.push('There is no first-appearance study in this edition.');return out}
    const match=input.match(/^first entry for\s+([^\s]+)(?:\s+in\s+([^\s]+))?$/i);
    if(match){
      const [,name,part]=match, module=part?.toLowerCase()==='vmlinux'?'':part;
      const options=[];
      for(const [k,b] of Object.entries(d.builds)){
        for(const r of b.rows)if(r[1]===name&&(module===undefined||r[0]===module))options.push([k,r]);
      }
      if(!options.length){
        out.title='No transfer record for this identity';
        out.text.push('An earlier label, an unresolved identity or a build outside the transfer study may explain the gap.');
        out.rows.push({label:'Across all builds',value:'Check returning labels',ask:'Line history for '+name+(part?' in '+part:'')});
        return out;
      }
      if(options.length>1){
        out.title='Choose a module for '+name;
        for(const [k,r] of options.slice(0,35)){
          out.rows.push({label:r[0]||'vmlinux',value:k,ask:'First entry for '+name+' in '+(r[0]||'vmlinux')});
        }
        return out;
      }
      const [k,r]=options[0], [m,n,size,binding,file,token,brace,first,choice,confidence,support,offer,path,line]=r;
      out.title=n+' · '+k;
      out.record=r;
      out.text.push((m||'vmlinux')+' · '+size+' bytes. Verified compiler entry at '+path+':'+line+'.');
      if(choice){
        const exact=file===path&&line===choice;
        out.text.push('Before registration the model selected '+file+':'+choice+'. '+(exact?'Exact match.':file===path?'Right file, wrong line.':'Wrong file.'),
          'Name at '+token+', opening brace at '+brace+', first token after it at '+first+'.',
          'Score '+(confidence/10000).toFixed(3)+'% with '+fmt(support)+' examples in the size and binding group. '+
          (offer?'The selective rule also offered this estimate.':'The selective rule withheld it.')+' The score does not guarantee a match.');
      }else out.text.push(file?'The ranker proposed '+file+' but found no matching definition to score.':'The ranker withheld its file estimate.');
      out.rows.push({label:'Verified history',value:n,ask:'Line history for '+n+' in '+(m||'vmlinux')},
        {label:'All first appearances',value:k,ask:'Show first appearances '+k});
      return out;
    }
    const key=input.toLowerCase().replace(/^(show )?first appearances\b/,'').replace(/[?!.]+$/,'').trim();
    if(!key){
      out.text.push('These identities had no earlier unique compiler label for the same name and module. The ranker proposes a file. The model then chooses the name, opening brace or first token after the brace.',
        'Only transfer rows were sealed before registration. Historical results supplied training data. Each fraction counts exact matches among entries with a proposed definition.');
      for(const [k,v] of Object.entries(d.builds)){
        const r=v.counts;
        out.rows.push({label:k+(v.forecast?' · transfer':' · history'),
          value:fmt(r.selected)+' / '+fmt(r.eligible)+' exact · '+fmt(r.tested)+' tested',ask:'Show first appearances '+k});
      }
      return out;
    }
    if(!Object.hasOwn(d.builds,key)){
      out.title='No first-appearance results for this build';
      out.rows.push({label:'See available builds',value:'Open study',ask:'Show first appearances'});
      return out;
    }
    const b=d.builds[key], x=b.counts, high=x.confidence.filter(r=>r.lower>=990000),
      sum=key=>high.reduce((n,v)=>n+v[key],0);
    out.title=key+' · first appearances';
    out.text.push((b.forecast?'Predictions saved before registration. ':'Historical replay. ')+fmt(b.prior)+' prior examples. Of '+fmt(x.tested)+' tested entries, '+fmt(x.eligible)+' had a proposed definition.',
      'Exact matches on the same entries included '+fmt(x.token)+' for the name, '+fmt(x.brace)+' for the opening brace, '+fmt(x.statement)+' for the first token after it and '+fmt(x.selected)+' for the model.',
      'Compared with the brace, the model gained '+fmt(x.gains)+' exact locations and lost '+fmt(x.losses)+'. The selective rule got '+fmt(x.offered_exact)+' of '+fmt(x.offered)+' offers right.',
      'Among '+fmt(sum('n'))+' estimates scoring at least 0.99, '+fmt(sum('n')-sum('exact'))+' were wrong. Scores can be wrong on a new platform.');
    const choices=b.rows.filter(r=>r[8]);
    const exact=(r,i)=>r[4]===r[12]&&r[i]===r[13];
    const examples=[['Gained',r=>exact(r,8)&&!exact(r,6)],['Lost',r=>!exact(r,8)&&exact(r,6)],
      ['Miss',r=>!exact(r,8)&&!exact(r,6)],['Match',r=>exact(r,8)&&exact(r,6)]];
    for(const [label,select] of examples){
      const rows=choices.filter(select).sort((a,b)=>b[9]-a[9]).slice(0,5);
      for(const r of rows)out.rows.push({label:r[1],value:label+' · '+(r[0]||'vmlinux'),ask:'First entry for '+r[1]+' in '+(r[0]||'vmlinux')});
    }
    if(d.confidence&&Object.hasOwn(d.confidence.builds,key))
      out.rows.push({label:'Which estimate would you check first?',value:'Confidence audit',ask:'Show confidence audit '+key});
    out.rows.push({label:'All builds',value:'First appearances',ask:'Show first appearances'});
    return out;
  }
  function lineSummary(){
    const d=data.lineTransfer;
    const out={kind:'lines',title:'Source lines across kernel changes',text:[],rows:[]};
    if(!d){out.text.push('There is no entry-line replay in this edition.');return out}
    if(d.evaluation.length){
      const t=d.totals.returning, choice=d.totals.choice;
      out.text.push(`Across ${d.evaluation.length} new builds the model matched ${fmt(t.learned_exact)} of ${fmt(t.tested)} returning compiler labels. Copying the last entry matched ${fmt(t.last_exact)}. Aligning the closest build matched ${fmt(t.nearest_exact)}.`,
        `Where proposals differed, the model matched ${fmt(choice.learned_exact)} of ${fmt(choice.tested)}. It made no estimate for ${fmt(d.totals.new.tested)} functions with no earlier label in that module.`);
    }
    out.text.push('Each revision uses earlier compiler labels, the current symbol table, build settings and the edited text. Only verified file and line locations open the source.',
      'Each count below covers returning functions. The examples show how earlier labels moved. Choose a build to inspect its recorded evidence.');
    for(const name of ['seq_put_decimal_ull_width','start_kernel','rcu_exp_wait_wake.cold']){
      out.rows.push({label:name,value:'Follow entry predictions',ask:'Line history for '+name+' in vmlinux'});
    }
    for(const k of data.ids){
      const r=d.builds[k], s=r.scored;
      out.rows.push({label:k+' · '+(r.independent?'independent edit':r.mode==='before registration'?'new build':'replay'),build:k,
        value:fmt(s.learned.exact)+' of '+fmt(s.tested)+' exact · '+fmt(s.learned.wrong_file)+' wrong file · '+fmt(s.learned.wrong_line)+' wrong line'});
    }
    return out;
  }
  function lineHistory(name,module=null){
    const d=data.lineTransfer;
    if(!d)return lineSummary();
    const records=data.symbols.filter(r=>r[0]===name&&(module===null||r[5]===module));
    if(!records.length)return {kind:'unknown',title:'No matching entry history',
      text:['No build lists this exact symbol and module.'],rows:[]};
    const parts=[...new Set(records.map(r=>r[5]))].sort();
    if(parts.length>1)return {kind:'matches',title:'Choose a module for '+name,
      text:['Each module supplies its own evidence. Up to 24 modules appear below.'],
      rows:parts.slice(0,24).map(m=>({label:m||'vmlinux',value:'Show entry predictions',ask:'Line history for '+name+' in '+(m||'vmlinux')}))};
    const examples=[],rows=[],counts={correct:0,wrong:0,withheld:0,unscored:0};
    for(const key of data.ids){
      const b=builds[key], matches=records.filter(r=>includesBuild(r[6],b.bit));
      const stub={label:key,build:key,ledger:b.ledger,image:b.image,module:parts[0],forecast:d.builds[key].forecast,unit:'line'};
      if(matches.length!==1){
        const status=matches.length?'Duplicate name':'No entry';
        rows.push({...stub,state:'unscored',status,value:status,voters:[]});
        counts.unscored++;
        continue;
      }
      const r=matches[0], pick=lineChoice(key,r[3],r[4],examples);
      const valid=r[1]&&r[2]>0&&!r[1].startsWith('@build/');
      const actual=valid?r[1]+':'+r[2]:null;
      const state=!valid?'unscored':!pick?'withheld':pick.prediction===actual?'correct':'wrong';
      const status=!valid?(r[1]?'Generated':'No debug label'):!pick?'First label':state==='correct'?'Exact':
        pick.prediction.slice(0,pick.prediction.lastIndexOf(':'))===r[1]?'Wrong line':'Wrong file';
      counts[state]++;
      const value=[status,pick?'predicted '+pick.prediction:null,actual?'verified '+actual:null].filter(Boolean).join(' · ');
      rows.push({...stub,...pick,state,status,value,voters:pick?.voters||[],actual,source:valid?r:null});
      if(valid)examples.push({key,path:r[1],line:r[2],size:r[3],bind:r[4]});
    }
    return {kind:'timeline',unit:'line',title:name+' · entry lines · '+(parts[0]||'vmlinux'),rows,counts,
      symbol:name,module:parts[0],text:[
        counts.correct+' exact entries, '+counts.wrong+' misses, '+counts.withheld+' first labels and '+counts.unscored+' unscored builds.',
        'Earlier revisions propose an entry file and line. The model can follow an unchanged block of text to a new line. Expand a row for its evidence.',
        'The compiler entry can be in an included file or an inlined call. Only the verified location opens source and teaches the next revision.']};
  }
  function pathHistory(name,module=null){
    const records=data.symbols.filter(r=>r[0]===name && (module===null||r[5]===module));
    if(!records.length)return {kind:'unknown',title:'No matching function history',
      text:['No build lists this exact symbol and module. Try “Path history for start_kernel”.'],rows:[]};
    const parts=[...new Set(records.map(r=>r[5]))].sort();
    if(parts.length>1)return {kind:'matches',title:'Choose one module for '+name,
      text:['Each module has its own history. To specify the module, add “in vmlinux” or “in” followed by its .ko path. Showing up to 24 matches.'],
      rows:parts.slice(0,24).map(m=>({label:m||'vmlinux',value:'Show file predictions',ask:'Path history for '+name+' in '+(m||'vmlinux')}))};
    const part=parts[0]||'vmlinux', examples=[], rows=[];
    const counts={correct:0,wrong:0,withheld:0,unscored:0};
    for(const key of data.ids){
      const b=builds[key],matches=records.filter(r=>includesBuild(r[6],b.bit));
      const line={label:key,build:key,ledger:b.ledger,image:b.image,module:parts[0]};
      if(!b.pathModel||matches.length!==1){
        const status=!b.pathModel?'No replay':!matches.length?'No entry':'Duplicate name';
        rows.push({...line,state:'unscored',status,value:status,voters:[]});
        counts.unscored++;
        continue;
      }
      const r=matches[0], vote=pathVote(b,r[3],r[4],examples);
      const path=r[1], state=!path?'unscored':!vote.path?'withheld':vote.path===path?'correct':'wrong';
      const status=!path?'No debug label':state==='wrong'?'Wrong file':state==='correct'?'Correct':
                   examples.length?'Disagreement':'First label';
      counts[state]++;
      const actual=path?path+':'+r[2]:null;
      const detail=[status,vote.path?'predicted '+vote.path:null,actual?'verified '+actual:null,
        vote.voters.length?vote.voters.length+(vote.voters.length===1?' vote':' votes'):null].filter(Boolean).join(' · ');
      rows.push({...line,state,status,prediction:vote.path,voters:vote.voters,level:vote.level,
        source:path?r:null,actual,value:detail});
      // Only the debug answer is eligible to teach later builds.
      if(path)examples.push({key,path,size:r[3],bind:r[4]});
    }
    const first=examples[0];
    const text=[first?'The first verified file came from '+first.key+' · '+first.path+'.':
         'No revision supplied a unique function with a verified file.',
      counts.correct+' correct file predictions, '+counts.wrong+' wrong, '+counts.withheld+' withheld and '+counts.unscored+' unscored.',
      'Each row uses earlier builds only. Architecture, configuration, size and binding select the closest votes. Only a unanimous file is offered. The next update uses the verified file, including after a mistake.'];
    return {kind:'timeline',title:name+' · '+part,rows,counts,text,module:parts[0],symbol:name};
  }
  function historyRequest(q){
    const m=q.match(/^(?:(?:please )?(?:show|trace|follow|replay|explain)(?: me)? (?:the )?)?(?:(?:path|location|learning|file prediction) history (?:of |for )?|(?:how|when|what) did (?:you|the model|it) (?:first )?learn (?:about )?(?:(?:the )?(?:path|location) (?:of|for) )?)([a-zA-Z_][\w.$]*?)(?: in (vmlinux|(?:[\w.+-]+\/)*[\w.+-]+\.ko))?(?: across (?:all )?(?:builds|revisions))?[?.]?$/i);
    if(!m)return null;
    let module=m[2]||null;
    if(module?.toLowerCase()==='vmlinux')module='';
    if(/^(it|that|this)$/i.test(m[1]) && previous?.source)
      return pathHistory(previous.source[0],module??previous.source[5]);
    return pathHistory(m[1],module);
  }
  function errorBands(){
    const r=current.bands;
    if(!r)return {kind:'learning',title:'Forecast errors',text:['No first forecast is available for this reference or training image.'],rows:[]};
    const text=[`After excluding ${r.probes.length} probe jobs, ${r.orders} training outcomes set a band of ±${r.radius_pp.toFixed(3)} percentage points around the original forecast.`,
      `${r.inside} of ${r.test_size} held-out results fell inside. For ${r.directional.length} jobs the band excluded zero. ${r.reversals.length} of these moved in the wrong direction or did not change.`,
      'This is a replay. We used the absolute error at rank '+r.rank+' after obtaining the remaining training outcomes. Workload selection and shared behavior limit its interpretation. This gives no guaranteed confidence level.'];
    const rows=Object.entries(r.cases).sort((a,b)=>b[1].error_pp-a[1].error_pp).map(([id,x])=>({
      label:title(id),job:id,value:(x.missed?'Outside · ':'Inside · ')+x.error_pp.toFixed(3)+' pp'}));
    return {kind:'learning',title:'Forecast errors',text,rows};
  }
  function firstSeen(){
    const m=current.newNames;
    if(!m)return {kind:'location',title:'First-seen functions',text:['No link-order replay is available for this revision.'],rows:[]};
    const x=m.scores.combined, q=m.control, intro=current.order===0?'The reference provided the first location labels. It has no earlier neighbors.':
      `Of ${fmt(x.tested)} new identities with a verified file, the two rules proposed ${fmt(x.offered)} files. ${fmt(x.correct)} were correct and ${fmt(x.errors)} were wrong.`;
    const text=[intro,
      `Using only earlier outcomes, the filter retained ${fmt(q.offered)} suggestions with ${fmt(q.errors)} errors. It withheld ${fmt(q.wrong_withheld)} wrong and ${fmt(q.correct_withheld)} correct guesses.`,
      'A family is an earlier function with the same name after a compiler suffix is removed. The other rule requires known functions on both sides in the same linked section to point to one file.',
      'Only verified source labels enter the next update. The thresholds were chosen using the first ten builds. This row is a '+q.phase+'.'];
    const rows=[];
    for(const field of ['wrong','correct','conflict']){
      for(const sample of (m.examples[field]||[]).slice(0,3)){
        const match=(index.get(sample.name)||[]).find(r=>r[5]===sample.module&&r[1]===sample.source);
        if(match)rows.push({label:sample.name,value:field==='wrong'?'Error · verified '+sample.source:field==='correct'?'Matched · '+sample.source:'Withheld · disagreement',source:match});
      }
    }
    if(m.examples.wrong?.length){
      const e=m.examples.wrong[0];
      text.push(e.name+' was proposed in '+e.guess+'. Its verified location was '+e.source+'.');
    }
    return {kind:'location',title:'First-seen functions',text,rows};
  }
  function compilerProbes(budget=32){
    const evidence=data.probes;
    if(!evidence)return {kind:'unknown',title:'Compiler probes',text:['This release has no compiler probe results.'],rows:[]};
    const names={learned:'Learned order', most_unresolved:'Most unresolved names', uniform:'Stable hash sample'};
    const scores=evidence.curves.filter(r=>r.budget===budget);
    if(!scores.length)return {kind:'unknown',title:'Compiler probes',text:['Available budgets are 1, 4, 8, 16 and 32.'],rows:[]};
    const t=evidence.calibration;
    const text=[
      `One request preprocesses one module. GCC expands macros and included files without booting Linux. We count correct function assignments outside the main C file. Several functions can point to the same file.`,
      `Training used ${t.units} x86-64 modules. The selector was fixed before the new Arm64 build. ${fmt(evidence.eligible)} of ${fmt(evidence.single_object)} new single-object modules had unresolved names. The union of all three 32-request lists needed ${evidence.requested} probes.`,
      `Only unique matches against debug locations count. A file match can still have a different entry line. The budget counts requests, without adjusting for build time or module size.`
    ];
    const rows=scores.map(r=>({
      label:names[r.method],value:`${fmt(r.correct_external)} outside primary · ${fmt(r.correct)} correct files in all · ${fmt(r.line_exact)} exact lines · ${r.wrong} wrong · ${r.withheld} withheld · ${r.unlabelled} without label`
    }));
    for(const n of [1,4,8,16,32])if(n!==budget){
      const c=evidence.curves.find(r=>r.budget===n&&r.method==='learned');
      rows.push({label:n+(n===1?' request':' requests'),value:fmt(c.correct_external)+' recovered outside primary',ask:'Show compiler probes '+n});
    }
    if(current.id!=='armplus'){
      rows.push({label:'Inspect examples',value:builds.armplus.title,build:'armplus',ask:'Show compiler probes '+budget});
    }else if(budget===32){
      for(const e of evidence.examples){
        const src=(index.get(e.symbol)||[]).find(r=>r[5]===e.module&&r[1]===e.path&&r[2]===e.line);
        if(src)rows.push({label:e.symbol,value:e.primary+' → '+e.path+':'+e.line+' · proposed line '+e.proposed.line,source:src});
      }
    }
    return {kind:'location',title:'Compiler probes · '+budget+(budget===1?' request':' requests'),text,rows,evidence};
  }
  function reviewOrder(percent=1){
    const evidence=current.ranker?.review, key=String(percent);
    const available=data.ids.filter(k=>builds[k].ranker?.review?.results.combined[key].checked);
    if(!evidence)return {kind:'unknown',title:'Review order',text:['No review was recorded for this build.'],rows:[]};
    const stats=mode=>evidence.results[mode][key], main=stats('combined'), rows=[];
    const text=[
      `The review limit is ${percent}% of accepted new file assignments, rounded down per build. The rules use earlier verified errors and check module inputs when available. The current answers stay hidden until every priority is fixed.`,
      `${fmt(evidence.prior_errors)} mistakes among ${fmt(evidence.prior)} earlier proposals informed the model. This is a ${evidence.phase==='design'?'design replay':'transfer test'}.`];
    if(main.checked){
      text.push(`Checking ${fmt(main.checked)} of ${fmt(evidence.offers)} proposals found ${fmt(main.caught)} of ${fmt(evidence.errors)} mistakes. ${fmt(main.missed)} mistakes remained. ${fmt(main.correct_checked)} checked proposals were already correct.`,
        `Mistakes found with the same limit · weakest score first ${fmt(stats('score').caught)} · learned order only ${fmt(stats('learned').caught)} · module inputs then score ${fmt(stats('inputs').caught)} · both ${fmt(main.caught)}. A uniform sample would find ${main.uniform_mean.toFixed(2)} on average.`,
        `${fmt(evidence.excluded)} proposals were absent from a complete list of module inputs. This check can flag a conflict. Only the matching debug record supplies an answer.`);
      if(percent===1&&evidence.first_group){
        const group=evidence.first_group;
        text.push(`The most frequent proposed file in the first 1% was ${group.path} with ${fmt(group.queued)} assignments. The debug records disagreed on ${fmt(group.wrong)}.`);
      }
      const used=new Set();
      for(const r of [...evidence.samples.first,...evidence.samples.caught,...evidence.samples.missed]){
        if(used.has(r.rank))continue;
        used.add(r.rank);
        const found=(index.get(r.name)||[]).find(x=>x[5]===r.module&&x[1]===r.verified&&x[2]===r.line);
        const state=r.rank<=main.checked?(r.wrong?'Caught':'Confirmed'):(r.wrong?'Missed':'Outside budget');
        if(found)rows.push({label:'#'+fmt(r.rank)+' · '+r.name,value:state+' · '+(r.wrong?r.proposed+' → ':'')+r.verified+':'+r.line,source:found});
      }
      text.push('The examples include the first requests and selected mistakes. Each link opens the verified location.');
    }else{
      text.push(`This revision has ${fmt(evidence.offers)} accepted new assignments. Rounding down leaves no checks at this budget. Choose a scored build below.`);
    }
    for(const k of available.filter(k=>k!==current.id).sort((a,b)=>builds[b].ranker.review.offers-builds[a].ranker.review.offers)){
      const record=builds[k].ranker.review;
      rows.push({label:builds[k].title,value:fmt(record.results.combined[key].caught)+' of '+fmt(record.errors)+' errors found',
        build:k,ask:'Show review order '+percent+'%'});
    }
    return {kind:'location',title:'Review order for source files',text,rows,evidence};
  }
  function sourceRanking(){
    const doc=current.ranker, score=doc?.scores.new;
    if(!doc)return {kind:'unknown',title:'Source ranking',text:['This revision has no source-assisted evaluation.'],rows:[]};
    const tested=data.ids.filter(k=>builds[k].ranker?.scores.new.tested);
    const sum=field=>tested.reduce((n,k)=>n+builds[k].ranker.scores.new[field],0);
    const text=[
      `With debug labels hidden, the learner ranked matching files among ${fmt(doc.active)} C and header inputs. It used symbol names, binding, size, module paths and the surrounding text. Only verified locations open source.`,
      score.tested?`For ${fmt(score.tested)} new function identities in this revision it proposed ${fmt(score.offered)} files. ${fmt(score.correct)} were correct, ${fmt(score.errors)} were wrong and ${fmt(score.abstained)} were withheld. ${fmt(score.near)} matched within three lines of the debug entry.`:
        current.order?'This revision supplied no new, uniquely resolved function identities.':'The first revision supplied training labels. No earlier fit was available.',
      `The fit gained ${fmt(doc.added)} distinct labeled examples after this revision, reaching ${fmt(doc.distinct)}. Repeated examples with the same features and labels count once.`,
      `Across all recorded builds, ${fmt(sum('correct'))} of ${fmt(sum('tested'))} new identities were correctly located. There were ${fmt(sum('errors'))} wrong proposals and ${fmt(sum('abstained'))} abstentions. Taking a sole definition-shaped match instead gave ${fmt(sum('single_correct'))} correct and ${fmt(sum('single_body')-sum('single_correct'))} wrong.`];
    const rows=[];
    for(const k of ['wrong','correct','withheld']){
      for(const r of (doc.examples[k]||[]).slice(0,2)){
        const found=(index.get(r.name)||[]).find(x=>x[5]===r.module&&x[1]===r.verified&&x[2]===r.line);
        if(found)rows.push({label:r.name,value:(k==='wrong'?'Wrong proposal · '+r.candidate+' → ':k==='correct'?'Matched · ':'Withheld · ')+r.verified+':'+r.line,source:found});
      }
    }
    for(const k of tested.filter(id=>id!==current.id).sort((a,b)=>builds[b].ranker.scores.new.tested-builds[a].ranker.scores.new.tested).slice(0,6)){
      const result=builds[k].ranker.scores.new;
      rows.push({label:builds[k].title,value:fmt(result.tested)+' new identities · '+fmt(result.errors)+' wrong',build:k,ask:'Show source ranking'});
    }
    return {kind:'location',title:'Source ranking with hidden paths',text,rows};
  }
  function pathLearning(name){
    const m=current.pathModel, matched=name&&index.get(name);
    if(!m)return {kind:'unknown',title:'Location learning',text:['No file prediction replay is available.'],rows:[]};
    if(matched?.length===1){
      const row=matched[0], prediction=guess(row);
      if(prediction){
        const text=[prediction.path?'Earlier examples predicted '+prediction.path+'.':
          prediction.voters.length?'The nearest earlier labels disagree. The model abstained.':
          'The earlier builds had no unique resolved example. The model abstained.',
          row[1]?'Verified current location · '+row[1]+':'+row[2]+
              (prediction.path?(prediction.path===row[1]?' · matching file':' · prediction error'):''):
              'The current record has no verified location. Earlier observations cannot establish a location in this build.'];
        const novel=current.newNames?.byModule?.[row[5]]?.[name];
        if(!prediction.voters.length && Array.isArray(novel)){
          const [choice,kind,left,right,accepted]=novel;
          if(choice)text.push('The separate first-seen replay suggested '+choice+' using '+({family:'an earlier compiler family',both:'both link order and the earlier family',neighbors:'neighboring functions'})[kind]+'. '+(accepted?'Prior outcomes allowed this suggestion.':'The reliability filter withheld it.'));
          else text.push('The first-seen replay withheld a conflicting source association.');
          if(left&&right)text.push('Previously known linked neighbors · '+left+' and '+right+'.');
        }
        return {kind:'location',title:name,source:row,text,rows:prediction.voters.map(v=>({label:builds[v.key].title,build:v.key,value:v.path}))};
      }
    }
    const x=m.scores.all, e=m.scores.edited;
    const text=[current.order?
      `With paths hidden, the model predicted ${fmt(x.guessed)} of ${fmt(x.resolved)} eligible function records. ${fmt(x.errors)} predictions were wrong and ${fmt(x.abstained)} were withheld.`:
      'This initial build provided the first verified labels. No earlier examples existed.',
      `Excluded ${fmt(m.duplicate_records)} records with duplicate names in one module and ${fmt(m.no_target)} unique entries without a resolved file.`];
    if(e.resolved)text.push(`In edited files, ${fmt(e.correct)} of ${fmt(e.resolved)} eligible records were predicted correctly, with ${fmt(e.errors)} errors and ${fmt(e.abstained)} abstentions.`);
    text.push('Earlier names in the same module vote by architecture, configuration, size and binding. A tie between files leads to abstention. Many names repeat unchanged. File predictions never supply a source line or replace verified debug data.');
    const rows=data.ids.slice(0,current.order+1).map(k=>builds[k]).filter(b=>b.pathModel).map(b=>{
      const r=b.pathModel.scores.all;
      return {label:b.title,build:b.id,value:b.order?fmt(r.correct)+' correct · '+fmt(r.errors)+' wrong · '+fmt(r.abstained)+' withheld':'First labels'};
    });
    return {kind:'location',title:'Learning source locations',text,rows};
  }
  function sourceAnswer(row) {
    let [name,path,line,size,,mod]=row, mapped=!!path;
    const out={kind:'source',title:name,source:row,text:[mapped ?
      `${path}:${line} is the outermost debug location for the function entry. Its recorded code size is ${fmt(size)} bytes in ${mod || 'vmlinux'}.` :
      'The binary contains this function record, but its source line could not be resolved.'],rows:[]};
    const report=observed(name);
    if (mod) {
      const tag=driverFor(mod),sample=sampleFor(row);
      out.text.push(sample?fmt(sample.calls)+' calls in the separate '+sample.panel+' guest. The guest loaded and removed '+mod+'.':
        tag?'The separate guest loaded and removed this module. No call was unambiguously assigned to this entry.':
            'This module was built. There is no recorded guest load for it in this revision.');
      if(tag)out.rows.push({label:mod,value:'View module trace',ask:'Show '+mod});
      if(sample?.panel==='combined zram'){
        out.rows.push(...Object.entries(sample.hits).map(([id,calls])=>({label:data.joint.plan.labels[id]||id,
          value:fmt(calls)+' calls',ask:'joint results '+id})));
      }
      if(sample?.panel==='zram'){
        out.rows.push(...Object.entries(sample.hits).map(([id,calls])=>({label:data.zram.titles[id],
          value:fmt(calls)+' calls',ask:'zram '+id})));
      }
    }
    else if(report.length && location(name)){
      out.text.push(`${fmt(report.reduce((a,b)=>a+b.calls,0))} hits across ${report.length} profiled cases. These counts measure calls. They do not measure CPU time.`);
      out.rows=report.slice(0,10).map(r=>({label:title(r.id),value:fmt(r.calls)+' calls',job:r.id}));
    } else if(report.length) out.text.push('The observed name cannot be assigned to one entry with confidence.');
    else if (!current.coverage) out.text.push('This revision has no separate function trace.');
    else if (!(data.traceable ? (includesBuild(data.traceable[name],current.bit)) : traceable.has(name))) out.text.push('This name was outside the selected kernel’s traceable set. Execution is unknown.');
    else out.text.push('There was no resolved hit for this name in this run. Other paths may still exercise it.');
    if(!mod && current.storage){
      const extra=sampleFor(row);
      if(extra)out.text.push('The '+extra.panel+' check recorded '+fmt(extra.calls)+' additional calls in a separate guest.');
    }
    if(!mod && location(name) && current.exportTrace?.hits?.[name]){
      const seen=current.exportTrace.hits[name];
      out.text.push('The independent Node Exporter trace on the original x86-64 kernel recorded '+fmt(seen[0])+' network-only, '+fmt(seen[1])+' five-collector and '+fmt(seen[2])+' full-scrape calls.');
    }
    if(!mod && location(name) && current.postgresTrace?.hits?.[name]){
      const t=current.postgresTrace;
      out.text.push('The original kernel’s separate PostgreSQL trace recorded '+t.cases.map((id,i)=>id+' '+fmt(t.hits[name][i])).join(' · ')+' calls.');
    }
    const earlier=current.order?guess(row):null;
    if(mapped&&earlier){
      out.text.push(earlier.path?(earlier.path===path?'Earlier records predicted this file correctly.':'An earlier forecast pointed to '+earlier.path+'. The verified debug location above supersedes it.'):
        'Earlier records could not establish one file prediction.');
    }
    if(mapped)out.text.push('Source SHA-256 '+sourceId(path));
    return out;
  }
  function footprint(path=null,group=null){
    const t=data.tree;
    const out={kind:'inventory',title:path?'Build evidence for '+path:'Release inventory',text:[],rows:[]};
    if(!t){out.text.push('This edition has no release-wide table.');return out}
    if(path){
      if(!emitted.has(path)){out.text.push('This path is outside the recorded Linux release.');return out}
      if(sourceId(path)||releasePath(path))out.path=path;
      const [input,unit,mapped,traced,edited]=t.files[path]||[0,0,0,0,0];
      const hits=data.reach?.byPath[path]?.lines;
      out.text.push('Each row describes the evidence for a revision. A trace requires a uniquely located name with more calls than in its control. A missing hit cannot establish that the code never ran.');
      if(hits)out.text.push(`${data.reach.panels.length} x86-64 recordings reached ${fmt(hits[1])} of ${fmt(hits[0])} measurable lines in the original source bytes.`);
      for(const key of t.keys){
        const b=builds[key], flags=[];
        if(includesBuild(unit,b.bit))flags.push('compiled');
        else if(includesBuild(input,b.bit))flags.push('included');
        if(includesBuild(mapped,b.bit))flags.push('mapped');
        if(includesBuild(traced,b.bit))flags.push('traced');
        if(includesBuild(edited,b.bit))flags.push('edited');
        if(!(includesBuild(t.graphs,b.bit)))flags.push('input graph unavailable');
        if(!(includesBuild(t.profiles,b.bit)))flags.push('no function recording');
        out.rows.push({build:key,label:b.title,value:flags.join(' · ')||'no recorded match'});
      }
      return out;
    }
    const item=t.groups.find(r=>r.group===(group||'*'));
    if(!item){out.text.push('No such top-level directory or architecture in this release inventory.');return out}
    if(group)out.title+=' · '+group;
    out.text.push(
      `${fmt(item.paths)} regular files, including ${fmt(item.code_suffix)} with C, header, assembly or Rust suffixes. Across revisions, ${fmt(item.input)} paths appear in the available compiler input graphs and ${fmt(item.compiled)} were primary inputs.`,
      `Debug information mapped functions to ${fmt(item.mapped)} files. Standard traces recorded above-control calls in ${fmt(item.profiled)} files. The separate x86-64 coverage recordings hit lines in ${fmt(item.line_hit)} files.`,
      'Paths count once. The sets overlap. Select a source path or ask “Which builds compiled mm/memory.c?” to compare revisions.'
    );
    if(t.rv)out.text.push(`Files compiled for one architecture only · x86-64 ${fmt(item.x86_only)} · Arm64 ${fmt(item.arm_only)} · RISC-V ${fmt(item.rv_only)}. Exactly two architectures shared ${fmt(item.both+item.x86_rv+item.arm_rv)} paths. All three shared ${fmt(item.all_three)}.`);
    else if(t.arm)out.text.push(`Of the primary inputs, ${fmt(item.x86_only)} were specific to the x86-64 builds, ${fmt(item.arm_only)} to Arm64 and ${fmt(item.both)} were compiled for both.`);
    if(group){
      out.rows=t.keys.map(key=>{
        const b=builds[key], matches=Object.entries(t.files).filter(([p,v])=>(includesBuild(v[1],b.bit))&&(group==='(root)'?!p.includes('/'):p.startsWith(group+'/')));
        return {label:b.title,build:key,value:fmt(matches.length)+' primary inputs'};
      });
    }else{
      out.rows=t.groups.filter(r=>r.group!=='*').sort((a,b)=>b.paths-a.paths).map(r=>({
        label:r.group,area:r.group,value:`${fmt(r.compiled)} compiled · ${fmt(r.line_hit)} with line hits · ${fmt(r.paths)} files`}));
    }
    return out;
  }
  function fileJobs(path) {
    const score=current.fileJobs?.[path];
    const result={kind:'selection',title:'Workloads for '+path,text:[],rows:[]};
    if(sourceId(path)||releasePath(path))result.path=path;
    if(!score){
      result.text=[current.fileJobs?'No uniquely mapped function trace for this file in the selected build.':'No separate function trace for this build. Select a profiled revision to rank workloads.'];
      return result;
    }
    if(!score.steps.length){
      result.text=['No training workload called a mapped function more often than the idle control. No selection is supported.'];
      if(score.held_only)result.text.push(score.held_only+' names appeared only in the reserved traces.');
      return result;
    }
    result.text=[
      `These ${score.steps.length} training jobs reached ${score.observed} of ${score.eligible} observed function names above the control. They cost an estimated ${score.estimated_pct.toFixed(2)}% of the 25 training jobs on the corresponding baseline, counting kernel and userspace instructions.`,
      'Choose jobs in order of additional log-weighted call activity per event. A job can increase activity for known names without adding a name. Costs omit startup and setup.',
      `The selection reached ${score.held_overlap} of ${score.held} names seen in the ten reserved jobs. Of those ${score.held} names, ${score.held_only} appeared only in reserved jobs. Matching names cannot establish line or branch coverage.`,
      `For comparison, the same number of cheapest active jobs for this file reached ${score.cheap.held_overlap} of ${score.held} reserved names at ${score.cheap.estimated_pct.toFixed(2)}% cost. Those jobs were ${score.cheap.jobs.map(title).join(', ')}.`
    ];
    result.rows=score.steps.map((s,i)=>({job:s.id,label:(i+1)+'. '+title(s.id),
      value:`+${s.new_names} names · ${s.exposure_pct.toFixed(1)}% activity so far · ${s.cost_pct.toFixed(2)}% cost`}));
    return result;
  }
  function fileAnswer(path) {
    const h=sourceId(path);
    if(!h&&graph()?.paths[path]!=null)return dependencies(path);
    if(!h&&releasePath(path))return {kind:'release',title:path,path,text:[
      'This file belongs to the full Linux release. The selected binary has no source mapping to it.',
      'Open it with the included release archive. Its presence in the archive gives no evidence of execution.'
    ],rows:[]};
    if (!h) return {kind:'unknown',title:path,text:[emitted.has(path)?
      'The release contains this path. This build has no compiled source mapping for it. The complete release archive is available with the project.':
      'This path is outside the verified source inventory.'],rows:[]};
    const report=byFile(path);
    return {kind:'source',title:path,path,text:[`${fmt(locations.get(path)?.length || 0)} function entries mapped to this file. ${current.coverage?fmt(report.names)+' uniquely mapped names had '+fmt(report.calls)+' calls in the separate trace.':'No function trace for this build.'}`,
      'Source SHA-256 '+h],rows:report.total.map((n,i)=>({label:title(data.jobs[i].id),job:data.jobs[i].id,value:fmt(n)+' calls',n})).filter(r=>r.n>0).sort((a,b)=>b.n-a.n).slice(0,8)};
  }
  function overview() {
    const b=current, s=b.stats, notes=[];
    if(b.spec.description) notes.push(b.spec.description);
    if(s && b.role!=='baseline') {
      notes.push(`The 35-job panel used ${delta(s.all.change_pp)} kernel instructions. The 21 jobs outside monitoring and system utilities used ${delta(s.non_monitor.change_pp)}. The control is excluded.`);
      notes.push(`${s.repeats} measured boots of this build, ${s.baselines} original boots. The metric counts guest instructions in QEMU. It does not estimate native elapsed time.`);
    } else notes.push(`${fmt(b.functions)} function records and ${fmt(b.mapped)} resolved source locations. ${Object.keys(b.modules).length} modules compiled.`);
    if (b.spec.contract) notes.push(b.spec.contract);
    return {kind:'overview',title:b.title,text:notes,rows:b.changed.map(p=>({label:p,value:'source',path:p}))};
  }
  function results(lower) {
    const b=current, s=b.stats;
    if (!s || b.role==='baseline') return overview();
    const rows=Object.entries(s.workloads).sort((a,b)=>lower?a[1].change_pp-b[1].change_pp:b[1].change_pp-a[1].change_pp)
      .filter(([,r])=>lower?r.change_pp<0:r.change_pp>0).slice(0,12);
    return {kind:'ranking',title:lower?'Workloads with higher counts':'Largest reductions',
      text:['Across the full panel, '+delta(s.all.change_pp)+' kernel instructions. A small difference can reflect variation between boots. Open a job to see the range.'],
      rows:rows.map(([id,r])=>({label:title(id),job:id,value:delta(r.change_pp)}))};
  }
  function driverFor(path) {
    return Object.entries(current.loadable?.loaded||{}).find(([,p])=>p===path)?.[0] ||
        Object.values(current.storage||{}).flatMap(r=>r.drivers).find(v=>v.path===path)?.name ||
        Object.entries(current.ramTrace?.modules||current.jointTrace?.modules||{}).find(([,p])=>p===path)?.[0];
  }
  function sampleFor(row) {
    const [name,path,line,,,mod]=row, sample=current.loadable?.functions[name.slice(0,30)];
    if(sample && sample.name===name && sample.path===path && sample.line===line &&
       current.loadable.loaded[sample.driver]===mod)return {...sample,panel:'RAM disk and network'};
    const j=current.jointTrace?.functions[name.slice(0,30)];
    if(j && j.module===mod && j.name===name && j.path===path && j.line===line)
      return {...j,calls:Object.values(j.hits).reduce((n,x)=>n+x,0),panel:'combined zram'};
    const z=current.ramTrace?.functions[name.slice(0,30)];
    if(z && z.module===mod && z.name===name && z.path===path && z.line===line)
      return {...z,calls:Object.values(z.hits).reduce((n,x)=>n+x,0),panel:'zram'};
    for(const run of Object.values(current.storage||{})){
      const hit=run.traces[name.slice(0,30)];
      if(hit && hit.name===name && hit.path===path && hit.line===line && hit.module===mod)
        return {...hit,panel:run.kind+' storage'};
    }
    return null;
  }
  function storageAnswer(kind){
    const volumes=current.storage||{}, keys=Object.keys(volumes);
    const fallback=data.ids.filter(k=>k!==current.id&&builds[k].storage&&(!kind||builds[k].storage[kind]))
      .sort((a,b)=>Object.keys(builds[b].storage).length-Object.keys(builds[a].storage).length)
      .map(k=>({label:builds[k].title,value:Object.keys(builds[k].storage).join(' · '),build:k,ask:kind?'Show '+kind+' filesystem':'Show filesystem checks'}));
    const panel=kind&&volumes[kind];
    if(!keys.length || (kind&&!panel))return {kind:'storage',title:'Filesystem checks',
      text:['No separate '+(kind||'filesystem')+' storage trace for the selected build. Choose an available revision to inspect its results.'],rows:fallback};
    if(!panel){
      const doc=volumes[keys[0]];
      return {kind:'storage',title:'Git and database readback',text:[
        `Each guest verified ${doc.files} source files and a tar round trip. All produced Git tree ${doc.tree}.`,
        'Writable snapshots hosted Git and SQLite, then remounted read-only. For compressed read-only images the repository was built in temporary storage.',
        'The counts cover filesystem functions with unambiguous traces. These runs include setup and checks. Select a filesystem for source locations.'],
        rows:keys.map(k=>({label:k,value:fmt(volumes[k].functions)+' functions · '+fmt(volumes[k].calls)+' calls',ask:'Show '+k+' filesystem'})).concat(fallback)};
    }
    const hits=Object.values(panel.traces).sort((a,b)=>b.calls-a.calls||a.name.localeCompare(b.name));
    const rows=hits.slice(0,20).map(item=>{
      const source=(index.get(item.name)||[]).find(r=>r[1]===item.path&&r[2]===item.line&&r[5]===item.module);
      if(!source)throw Error('Different storage source mapping');
      return {label:item.name,value:fmt(item.calls)+' calls · '+item.path+':'+item.line,source};
    });
    return {kind:'storage',title:kind+' filesystem',text:[
      `${fmt(panel.calls)} calls to ${fmt(panel.functions)} functions in ${fmt(panel.paths)} files. The top ${rows.length} are listed here.`,
      panel.writable?'After remounting read-only, the guest verified the Git repository, hard link contents and SQLite data, including 1,861 retained rows from the WAL workload.':
        'The guest copied files from the read-only image, verified the packed repository in temporary storage and compared the remounted volume to the restored archive.',
      'Git tree '+panel.tree,panel.drivers.length?'Modules loaded and removed · '+panel.drivers.map(v=>v.name).join(', '):'The tested filesystem is built in.'],rows};
  }
  function moduleRanking(){
    const available=data.ids.filter(k=>builds[k].moduleRank);
    let view=current.moduleRank;
    const rows=available.filter(k=>k!==current.id).map(k=>({
      label:builds[k].moduleRank.cohort,value:fmt(builds[k].moduleRank.scores.tested)+' entries',
      ask:'Show module ranking',build:k}));
    if(!view)return {kind:'location',title:'Module ranking',text:[
      'Select a measured module cohort to see the component and entry-line tests. Each uses the original Kbuild object lists.'],rows};
    const d=view.scores;
    const text=[`${view.cohort} · ${fmt(d.tested)} unique verified entries in ${fmt(view.modules)} modules. The build contained ${fmt(view.objects)} component references. ${fmt(view.unresolved)} had no source link.`,
      `A single definition-shaped match in the full build gave ${fmt(d.unrestricted-d.unrestricted_errors)} correct and ${fmt(d.unrestricted_errors)} wrong. Limiting the search to each module’s compiler inputs gave ${fmt(d.scoped-d.scoped_errors)} correct and ${fmt(d.scoped_errors)} wrong.`,
      `Supplemental predictions added ${fmt(d.extra_right)} correct and ${fmt(d.extra-d.extra_right)} wrong. The final totals were ${fmt(d.correct)} correct, ${fmt(d.errors)} wrong and ${fmt(d.withheld)} withheld.`,
      `Among ${fmt(d.line_covered)} entry-line proposals, the function token matched ${fmt(d.token_exact)} times, the opening brace ${fmt(d.brace_exact)} times and the learned offset ${fmt(d.line_exact)} times. Supplemental guesses receive no line number.`,
      'The pilot held out whole Arm64 modules. The transfer test uses modules absent from earlier builds. Later repeats measure consistency. Only verified locations open source.'];
    return {kind:'location',title:'Module ranking and entry lines',text,rows};
  }
  function hostMixAnswer(input){
    const d=data.hostMix;
    const out={kind:'hostMix',title:'Combined formatter on the native CPU',rows:[],text:[]};
    if(!d){out.text.push('This edition has no native test of the combined edit.');return out}
    const key=input.toLowerCase().replace(/^(show )?native combination\b/,'').replace(/[?!.]+$/,'').trim();
    const pct=x=>(x>0?'+':'')+x.toFixed(3)+'%';
    const change=r=>pct(r.cost_pct)+' · '+r.lower+'/16 lower';
    if(key && !Object.hasOwn(d.rows,key)){
      out.title='Unknown counter sample';
      out.text.push('Try Show native combination '+d.probe+'.');
      return out;
    }
    const counts=key?d.rows[key]:d.totals;
    if(key){
      out.sample=key;
      out.title=key+' · native formatter';
      const category=counts.selected?'First training observation':counts.split==='reserved'?'Reserved sample':
        counts.split==='control'?'Artificial control':'Training sample';
      out.text.push(category+'. Of '+counts.count+' fields, '+counts.fast+' took the paired path and '+
        counts.extra+' more could use the general single-digit path.');
    }else{
      const outcome=d.passed?'cleared':'missed';
      out.text.push('The combined edit '+outcome+' the native timing threshold. It needed savings above '+d.threshold.toFixed(2)+
        '% and a lower median in both layouts. The comparison covers '+d.held_out+' reserved mixes and '+d.fields+' fields.',
        'The model chose '+d.probe+' first. The parent edits had already run on these distributions. Only the timing of their combination was new.');
    }
    out.text.push('The combined routine used '+change(counts.paired)+' relative to the paired write and '+
      change(counts.digits)+' relative to the digit edit. Negative values mean less CPU time.',
      'Combined vs paired write by layout was '+counts.paired.layouts.map(pct).join(' and ')+
        '. The two copies of the paired write differed by a median absolute '+counts.control.median_abs.toFixed(3)+'%.',
      'This measures the C helper with guest counter values on x86-64. Whole applications and the rest of Linux are outside the timed loop.');
    for(const [k,label] of Object.entries(d.methods)){
      out.rows.push({label:label+(key?' forecast':' error'),value:key?
        pct(counts.predictions[k])+' · '+Math.abs(counts.predictions[k]-counts.paired.cost_pct).toFixed(3)+' pp error':
        d.errors[k].toFixed(3)+' pp'});
    }
    if(key){
      out.rows.push({label:'All samples',value:'Show held-out errors',ask:'Show native combination'});
    }else{
      out.text.push('Errors average the absolute differences on the reserved mixes. After scoring, the fit used '+d.updated+' real samples.');
      if(data.mixed)out.rows.push({label:'Whole kernel',value:'Matched guest results',ask:'Show mixed formatter'});
      for(const [name,r] of Object.entries(d.rows)){
        out.rows.push({label:name,value:pct(r.paired.cost_pct)+' · '+(r.selected?'first test':r.split),ask:'Show native combination '+name});
      }
    }
    return out;
  }
  function mixedAnswer(input){
    const d=data.mixed;
    const out={kind:'mixed',title:'Combining two earlier edits',rows:[],text:[]};
    if(!d){out.text.push('This edition has no combined formatter trial.');return out}
    const key=input.toLowerCase().replace(/^(show )?mixed formatter\b/,'').replace(/[?!.]+$/,'').trim();
    const pct=x=>(x<0?'':'+')+x.toFixed(4)+'%';
    const change=r=>pct(r.cost_pct)+' · '+r.below+'/7 lower';
    const back={label:'Summary',ask:'Show mixed formatter',value:'Selection and performance'};
    if(key){
      const n=Object.hasOwn(d.jobs,key)?key:jobFor(key);
      if(!n||!Object.hasOwn(d.jobs,n)){
        out.title='Unknown workload';
        out.text.push('Try Show mixed formatter smaps.');
        return out;
      }
      const j=d.jobs[n],k=j.kernel;
      out.title=j.title+' · combined formatter';
      out.job=n;
      out.text.push((j.reserved?'Reserved for scoring. ':j.primary?'One of four reporting jobs. ':'Training workload. ')+
        (j.selected?'The model chose this workload for its first test. ':'')+
        'Entries per million reference instructions included '+(j.rates[0]*10000).toFixed(2)+' through the wrapper and '+(j.rates[1]*10000).toFixed(2)+' other calls.',
        'Median kernel cost relative to the release was '+change(k.fieldmix)+'. Including userspace it was '+change(j.total.fieldmix)+'.',
        'Relative to the digit edit it was '+change(k.vs_digits)+'. Relative to the separator edit it was '+change(k.vs_pair)+'.',
        'The five forecasts below predict the combined edit relative to the release. Negative values indicate a lower cost.');
      for(const [m,title] of Object.entries(d.names))out.rows.push({label:title,
        value:pct(j.predictions[m])+' · '+Math.abs(j.predictions[m]-k.fieldmix.cost_pct).toFixed(5)+' pp error'});
      for(const [i,value] of k.fieldmix.blocks.entries())out.rows.push({label:'Group '+(i+1),
        value:pct(value)+' kernel · '+pct(j.total.fieldmix.blocks[i])+' total'});
      out.rows.push(back);
      out.rows.push({label:'Source history',value:'Decimal formatter',ask:'Line history for seq_put_decimal_ull_width in vmlinux'});
      return out;
    }
    const verdict=d.decision.review?'Qualified for further review.':'The combination missed the review threshold.';
    const top=d.groups.reporting.kernel, all=d.groups.all;
    out.text.push(verdict+' A model fitted on '+d.train+' jobs per edit chose a separator store for short fields and the general digit edit for other fields. The first paired test used '+d.probe+'.',
      ...d.terms.map((term,i)=>'For '+(i?'other calls':'wrapper calls')+', omitting each training job in turn retained '+d.selected[i]+' in '+d.support[i]+' of '+d.train+' fits.'+
        (d.exceptions[i].length?' The choice changed without '+d.exceptions[i].join(', ')+'.':'')),
      'Four reporting jobs together, relative to the digit edit, gave '+change(top.vs_digits)+'. Relative to the separator edit they gave '+change(top.vs_pair)+'.',
      'Across 35 jobs, kernel cost relative to the release was '+change(all.kernel.fieldmix)+'. The total including userspace was '+change(all.total.fieldmix)+'.',
      'The first rows compare mean absolute error on ten reserved jobs. Select a workload to inspect forecasts and all seven groups.');
    for(const [k,name] of Object.entries(d.names))out.rows.push({label:name,value:d.mae[k].toFixed(5)+' pp'});
    for(const [n,j] of Object.entries(d.jobs))out.rows.push({label:j.title,
      value:change(j.kernel.fieldmix)+(j.reserved?' · reserved':j.primary?' · reporting':''),
      ask:'Show mixed formatter '+n});
    return out;
  }
  function scopeAnswer(input){
    const d=data.entryScope;
    const out={kind:'scope',title:'Which functions should guide testing?',text:[],rows:[]};
    if(!d){out.text.push('This edition has no comparison of C definitions.');return out}
    const key=input.toLowerCase().replace(/^(show )?entry scope\b/,'').replace(/[?!.]+$/,'').trim();
    const pct=x=>(x<0?'':'+')+x.toFixed(4)+'%';
    const label=m=>{
      if(m==='zero')return 'Zero change';
      const [f,p]=m.split('/');
      return (f==='binary'?'Both functions':'Decimal only')+' · '+(p==='binary'?'original tests':'revised tests');
    };
    const details=Object.entries(d.functions);
    if(key){
      const n=Object.hasOwn(d.jobs,key)?key:jobFor(key);
      if(!n||!Object.hasOwn(d.jobs,n)){
        out.title='Unknown workload';
        out.text.push('Try Show entry scope pidstat.');
        return out;
      }
      const j=d.jobs[n];
      out.job=n;
      out.title=j.title+' · choosing evidence';
      const sets=Object.keys(d.probes).filter(k=>d.probes[k].includes(n));
      const kind=j.reserved?'One of the ten reserved workloads.':j.remaining?
        'Outside both calibration sets.':(sets.length===2?'Measured in both calibration sets.':
        'Measured in the '+(sets[0]==='binary'?'original':'revised')+' calibration set.');
      out.text.push(kind+' The original trace recorded '+j.calls[0].toLocaleString('en-US')+' decimal and '+
                    j.calls[1].toLocaleString('en-US')+' hexadecimal entries.',
        'The kernel instruction count changed by '+pct(j.actual)+' in the median of seven pairs against the release. Negative values mean fewer instructions.',
        'Each row gives the prediction and its absolute error in percentage points. The first term names the features, the second the test selection.');
      for(const k of d.models)out.rows.push({label:label(k),
        value:pct(j.predicted[k])+' · '+j.absolute[k].toFixed(5)+' pp'+(k==='zero'?'':' · '+j.status[k])});
      out.rows.push({label:'All 35 jobs',value:'Both selections and their errors',ask:'Show entry scope'});
      out.rows.push({label:'Compare builds',value:'Three variants and the release',ask:'Compare formatters '+n});
      return out;
    }
    out.text.push('An edit to the decimal formatter changed the compiled size of a second routine. We tested whether including the hexadecimal routine improved predictions for the same later measurements.',
      details.map(([name,v])=>name+' went from '+v.size[0]+' to '+v.size[1]+' bytes. Its C definition '+(v.changed?'changed.':'stayed identical.')).join(' '),
      ...['binary','direct'].map(k=>(k==='binary'?'Original':'Revised')+' tests, chosen using '+d.arms[k].toLowerCase()+'. '+d.probes[k].join(', ')+'. Both guests used '+d.events[k].toLocaleString('en-US')+' instructions in those intervals.'),
      'Mean absolute errors appear in percentage points. The first score covers ten reserved jobs. The second covers all '+d.remaining+' jobs outside both selections. Lower is better.');
    for(const k of d.models)out.rows.push({label:label(k),value:d.errors.reserved[k].toFixed(5)+' pp · '+d.errors.remaining[k].toFixed(5)+' pp'});
    const jobs=Object.entries(d.jobs).sort(([,a],[,b])=>Number(b.reserved)-Number(a.reserved)||Math.abs(b.actual)-Math.abs(a.actual));
    for(const [n,j] of jobs)out.rows.push({label:j.title,value:pct(j.actual)+' observed · '+(j.reserved?'reserved':j.remaining?'other':'calibration'),ask:'Show entry scope '+n});
    return out;
  }
  function scraperTransfer(input){
    const d=data.collector;
    const out={kind:'collectors',title:'Formatter costs in Node Exporter',text:[],rows:[]};
    if(!d){out.text.push('This edition has no collector transfer experiment.');return out}
    const key=input.toLowerCase().replace(/^(show )?collector transfer\b/,'').replace(/[?!.]+$/,'').trim();
    const pct=v=>(v<0?'':'+')+v.toFixed(3)+'%';
    const home={label:'All six combinations',value:'Two contexts and three collection modes',ask:'Show collector transfer'};
    if(key){
      if(!Object.hasOwn(d.items,key)){
        out.title='Unknown collector combination';
        out.text.push('Try combined/netprobe or isolated/hostprobe.');
        out.rows.push(home);
        return out;
      }
      const v=d.items[key],est=v.predictions;
      out.title=v.title+' · '+d.contexts[v.context];
      out.key=key;
      out.text.push(v.test?'This was the first test. It is excluded from both prediction scores.':
        v.new_job?'This mode was not part of the first test in either build pair.':'The first test used this mode in the other context.',
        `The paired write cost ${pct(v.measured)} in kernel instructions. It reduced counts in ${v.lower}/7 groups. Including userspace, cost changed by ${pct(v.total)}.`,
        `The first 25 observations predicted ${pct(est.early)}. With 60 observations the forecast was ${pct(est.prior)}. The new test gave ${pct(est.one)} and the agreement check gave ${pct(est.guarded)}.`,
        v.skipped?'The agreement check withheld an update because omitting one earlier workload changed its sign.':
          'The agreement check uses the smallest correction supported by all the refits.');
      out.rows.push(home,{label:'Compare both contexts',value:v.title,ask:'Compare scrape costs '+v.job});
      return out;
    }
    const job=d.items[d.selected], e=d.errors;
    out.text.push('A Prometheus Node Exporter in each guest answered local HTTP requests. Four kernels tested the same formatter substitution with and without the network and mapping edits. Negative means fewer guest instructions.',
      `First paired test · ${job.title} · ${d.contexts[job.context]}. The prediction was ${pct(job.predictions.prior)} and the test measured ${pct(d.measured)}. The two intervals used ${fmt(d.events)} instructions.`,
      `On five untested combinations absolute error averaged ${e.remaining.prior.toFixed(4)} percentage points before the test, ${e.remaining.one.toFixed(4)} after the test and ${e.remaining.guarded.toFixed(4)} after the agreement check. Predicting zero gave ${e.remaining.zero.toFixed(4)}.`,
      `Removing the same collector mode from both contexts left four cases. Error with the agreement check was ${e.different_job.guarded.toFixed(4)} percentage points. The final update used ${d.refit} observations.`);
    for(const k of d.order){
      const v=d.items[k];
      out.rows.push({label:v.title+' · '+v.context,value:pct(v.measured)+' · '+v.lower+'/7 lower'+(v.test?' · first test':''),ask:'Show collector transfer '+k});
    }
    out.rows.push({label:'Earlier workloads',value:'35 jobs per kernel',ask:'Show formatter transfer'});
    return out;
  }
  function formatterTransfer(input){
    const d=data.formatter;
    const out={kind:'substitution',title:'Changing the formatter in a running kernel',rows:[],text:[]};
    if(!d){out.text.push('This edition has no five-kernel comparison.');return out}
    const key=input.toLowerCase().replace(/^(show )?(formatter transfer|kernel formatter)\b/,'').replace(/[?!.]+$/,'').trim();
    const name=Object.hasOwn(d.jobs,key)?key:jobFor(key);
    const pct=v=>(v<0?'':'+')+v.toFixed(3)+'%';
    const back={label:'All five kernels',value:'Seven groups of 35 workloads',ask:'Show formatter transfer'};
    if(key&&(!name||!Object.hasOwn(d.jobs,name))){
      out.title='Unknown workload';
      out.text.push('Try a workload name such as netstat, redis or copy.');
      out.rows.push(back);
      return out;
    }
    if(name){
      const r=d.jobs[name];
      out.job=name;
      out.title='Formatter transfer · '+r.title;
      out.text.push(`${r.selected?'First paired test':r.split==='holdout'?'Reserved for testing':'Training workload'} · replacing the digit edit while keeping the network and mapping changes fixed.`,
        `Kernel cost changed by ${pct(r.kernel.combined)}. It fell in ${r.below} of seven groups. With userspace included the change was ${pct(r.total)}.`,
        `The earlier trace recorded ${(r.rates[0]*10000).toFixed(1)} wrapper calls and ${(r.rates[1]*10000).toFixed(1)} other calls per million kernel instructions.`,
        `Before the probe the model predicted ${pct(r.estimates.prior)}. With one test it predicted ${pct(r.estimates.one)}. The agreement check gave ${pct(r.estimates.guarded)}.`,
        r.withheld?'Leaving out one training workload changed the sign of the update. The agreement check kept the original estimate.':
          `The smallest and largest proposed corrections were ${r.correction[0].toFixed(4)} and ${r.correction[1].toFixed(4)} percentage points.`,
        `On the release kernel the same substitution cost ${pct(r.kernel.replacement)}. The interaction was ${r.kernel.interaction.toFixed(3)} percentage points of release cost.`);
      out.rows.push(back,{label:'Compare the measured substitution',value:'Both contexts',ask:'Compare substitution '+name});
      if(builds.reportpair)out.rows.push({label:'See the combined source change',value:'fs/seq_file.c',build:'reportpair',ask:'Where is seq_put_decimal_ull_width?'});
      return out;
    }
    const m=d.groups.all.kernel, e=d.errors.reserved;
    const a=d.jobs[d.job];
    const ratio=100*d.events/d.comparisonEvents;
    out.text.push(`The paired store alone changed kernel instruction cost by ${pct(m.pairwrite.cost_pct)} against the release. With the two other edits it changed cost by ${pct(m.reportpair.cost_pct)} against the release.`,
      `Swapping just the formatter in the three-file patch changed cost by ${pct(m.combined.cost_pct)} (${m.combined.below}/7 lower). With userspace included the change was ${pct(d.groups.all.total.combined.cost_pct)}. Negative means fewer instructions in the guest.`,
      `The first test was ${a.title} (${d.job}). It used ${fmt(d.events)} instructions across two intervals, ${ratio.toFixed(3)}% of the seven complete pairs. This excludes boot, earlier runs, compilation and tracing.`,
      `On ten reserved jobs mean absolute error was ${e.zero.toFixed(4)} percentage points for zero change, ${e.prior.toFixed(4)} before the test, ${e.one.toFixed(4)} after it and ${e.guarded.toFixed(4)} with the agreement check.`,
      `The model refit on ${d.count} observations after scoring. The forecasts shown here remain frozen. Select any job for its original predictions.`);
    out.rows.push({label:'First paired test · '+d.job,value:pct(a.estimates.prior)+' predicted · '+pct(d.measured)+' observed',ask:'Show formatter transfer '+d.job});
    if(data.mixed)out.rows.push({label:'Combining two edits',value:'Four kernels and seven groups',ask:'Show mixed formatter'});
    if(data.entryScope)out.rows.push({label:'Which functions guide testing?',value:'Two choices of four workloads',ask:'Show entry scope'});
    if(data.collector)out.rows.push({label:'Node Exporter',value:'Six new combinations',ask:'Show collector transfer'});
    if(data.counters)out.rows.push({label:'Isolated C helper',value:'Native CPU measurements',ask:'Show native counters'});
    const jobs=Object.entries(d.jobs).sort(([ka,a],[kb,b])=>Math.abs(b.kernel.combined)-Math.abs(a.kernel.combined)||ka.localeCompare(kb));
    for(const [k,r] of jobs)out.rows.push({label:r.title,value:pct(r.kernel.combined)+' · '+(r.split==='holdout'?'reserved':r.selected?'probe':'training'),ask:'Show formatter transfer '+k});
    return out;
  }
  function formatterAnswer(input) {
    const d=data.counters;
    const out={kind:'formatter',title:'Native CPU time for decimal fields',rows:[],text:[]};
    if(!d){out.text.push('No native formatter measurements in this edition.');return out}
    const example='Estimate formatter 0 0 0 2 1 0 3 5 341 10294';
    const label={digits:'Single digit',pairwrite:'Paired store'};
    const signed=v=>(v>0?'+':'')+v.toFixed(2)+'%';
    const estimate=input.match(/^estimate formatter(?:\s+(padded|spaced))?(?:\s+(.*))?$/i);
    const summary=d.totals.reserved;
    const asRows=()=>[
      {label:'See the original routine',value:'fs/seq_file.c',build:'base',ask:'Where is seq_put_decimal_ull_width?'},
      {label:'Inspect the digit edit',value:'fs/seq_file.c',build:'digits',ask:'Where is seq_put_decimal_ull_width?'}
    ];
    if(estimate){
      const raw=(estimate[2]||'').trim();
      const tokens=raw.split(/[\s,]+/);
      out.title='Estimate for a new counter mix';
      if(!raw||tokens.length>8192||tokens.some(s=>!/^(0|[1-9][0-9]{0,19})$/.test(s)||BigInt(s)>18446744073709551615n)){
        out.text.push('Supply 1 to 8,192 unsigned 64-bit decimal integers. Separate them with spaces or commas.',
                      'Use padded after formatter to model width eight with a memory label. The default uses a one-byte separator.');
        out.rows.push({label:'Try a counter mix',value:'10 fields',ask:example});
        return out;
      }
      const padded=estimate[1]?.toLowerCase()==='padded',n=tokens.length;
      const one=tokens.filter(s=>s.length===1).length,extra=tokens.reduce((sum,s)=>sum+s.length-1,0);
      const x=[1,padded?0:one/n,padded?one/n:0,padded?1:0,extra/n/6];
      const distances=Object.entries(d.features).filter(([,v])=>v[3]===x[3]).map(([id,v])=>({
        id,distance:Math.max(...v.map((w,i)=>Math.abs(w-x[i])))
      })).sort((a,b)=>a.distance-b.distance||a.id.localeCompare(b.id));
      const nearest=distances[0],supported=!!nearest&&nearest.distance<=0.10+1e-12;
      out.input={count:n,single:one,padded,features:x,nearest:nearest||null,supported};
      out.text.push(`${fmt(n)} fields, ${fmt(one)} single digits. ${padded?'Width eight with a memory label. No field uses the paired store.':'One space before each number, no padding.'}`);
      if(supported){
        const prediction=Object.fromEntries(Object.entries(d.model.weights).map(([key,w])=>[key,w.reduce((s,v,i)=>s+v*x[i],0)]));
        out.estimatedCostPct=prediction;
        out.text.push(`Estimated CPU cost against the original helper in this lab. Single digit ${signed(prediction.digits)}, paired store ${signed(prediction.pairwrite)}. Negative means lower cost.`,
          `The updated fit uses ${d.model.train.length} guest mixes. It excludes the four synthetic controls. This estimate is unmeasured. It cannot predict a full kernel or application speedup.`);
        const localNoise=d.metrics[nearest.id].control.median_abs_pct;
        if(Math.abs(prediction.pairwrite)<=localNoise||padded)
          out.text.push(`Caution for the paired store. The closest sample had a ${pp(localNoise)} absolute difference between two copies of the original code.${padded?' Padded fields bypass the new branch.':''}`);
      }else{
        out.title='Estimate withheld';
        out.text.push('No observed mix with the same padding is close enough. At least one feature differs by more than 0.10. The distance limit curbs extrapolation. It makes no probabilistic guarantee.');
      }
      if(nearest)out.rows.push({label:'Closest observed mix',value:nearest.id+' · distance '+nearest.distance.toFixed(3),ask:'Native counters '+nearest.id});
      out.rows.push({label:'Review the measurements',value:'28 reserved mixes',ask:'Show native counters'});
      return out;
    }
    const suffix=input.toLowerCase().match(/\bnative counters\s+([a-z0-9_/]+)\??$/)?.[1];
    const name=suffix&&Object.hasOwn(d.subjects,suffix)?suffix:null;
    if(suffix?.includes('/')&&!name){
      out.title='Unknown counter mix';
      out.text.push('Choose a recorded configuration, stage and counter group.');
      out.rows.push({label:'See the recorded groups',value:'Native helper timings',ask:'Show native counters'});
      return out;
    }
    if(name){
      const g=d.subjects[name],r=d.metrics[name],prior=d.locked[name];
      out.title='Counter mix · '+name;
      out.text.push(`${g.split} · ${fmt(g.count)} fields. ${g.small} single digits, ${g.padded} with padding, ${g.fast} eligible for a paired store.`);
      for(const k of ['digits','pairwrite']){
        const forecast=prior?'frozen estimate '+signed(prior[k]):'used for training';
        out.text.push(`${label[k]} · ${forecast}. Measured CPU cost ${signed(r[k].cost_pct)}. Lower in ${r[k].lower}/16 sweeps.`);
      }
      out.text.push(`The two original copies differed by ${pp(r.control.median_abs_pct)} in absolute terms at the median. Timing covers only this formatting loop.`);
      out.rows.push({label:'Back to all samples',value:'Native measurements',ask:'Show native counters'});
      return out;
    }
    out.text.push(`Two guests supplied ${fmt(d.totals.all_samples.fields)} counter values. The model trained on ${d.training} mixes and predicted the other ${summary.cases} before timing them.`,
      `Reserved mixes · single digit ${signed(summary.digits.cost_pct)}, paired store ${signed(summary.pairwrite.cost_pct)}. The original copies differed by ${pp(summary.control.median_abs_pct)} in absolute terms at the median.`,
      `Paired store prediction error averaged ${d.score.pairwrite.mae_pp.toFixed(2)} percentage points. The training mean missed by ${d.score.pairwrite.mean_pp.toFixed(2)} and zero by ${d.score.pairwrite.zero_pp.toFixed(2)}.`,
      'These are CPU costs for isolated C helpers on one x86-64 machine. Negative values mean less CPU time. Network fields follow the edited IPv4 formatter.');
    out.rows.push({label:'Estimate a new mix',value:'Use the updated model',ask:example});
    if(data.formatter)out.rows.push({label:'Inside the kernel',value:'Five builds, seven groups',ask:'Show formatter transfer'});
    for(const key of ['netstat','snmp','memory','stat','vmstat']){
      const id='broadbase/network/'+key;
      out.rows.push({label:d.labels[key],value:signed(d.metrics[id].pairwrite.cost_pct)+' · wider guest after network jobs',ask:'Native counters '+id});
    }
    out.rows.push(...asRows());
    if(builds.pairwrite)out.rows.push({label:'Open the paired store',value:'fs/seq_file.c',build:'pairwrite',ask:'Where is seq_put_decimal_ull_width?'});
    return out;
  }
  function combinedDrive(q=''){
    const doc=data.joint,m=doc.observed,expected=doc.prediction.forecasts.model;
    const id=(q.match(/[a-z_]+/g)||[]).find(k=>Object.hasOwn(m.cases,k));
    const selected=id?m.cases[id]:m.groups.all, pair=selected.pairs;
    const out={kind:'joint',title:id?selected.title:'Optimized kernel and zram together',text:[],rows:[],evidence:doc};
    out.text.push(`Across ${m.n} groups with four fresh boots each, the combination used ${delta(pair.combined.kernel.change_pp)} kernel instructions and ${delta(pair.combined.total.change_pp)} including userspace. Each guest ran the same read-only remount checks.`);
    out.text.push(`Changing only the kernel gave ${delta(pair.kernel.kernel.change_pp)} kernel instructions. Changing only the driver gave ${delta(pair.driver.kernel.change_pp)}. On the optimized kernel the driver gave ${delta(pair.driver_on_kernel.kernel.change_pp)}.`);
    out.text.push(`The interaction was ${selected.interaction.kernel.cost_pp.toFixed(3)} percentage points of the original cost. A positive value means the combination cost more than adding the two separate effects predicted.`);
    if(id){
      out.text.push(Object.hasOwn(expected,id)?`The model forecast ${delta(expected[id])} kernel instructions before any combined measurement. The absolute error was ${Math.abs(pair.combined.kernel.change_pp-expected[id]).toFixed(3)} percentage points.`:
        'Git ran and passed its checks. Generated Git objects were unknown, so there was no forecast.');
      out.rows.push({label:'All five operations',value:'Combined measurements',ask:'joint results'});
      const entries=Object.values(builds.joint.jointTrace?.functions||{}).filter(v=>v.hits[id]).sort((a,b)=>b.hits[id]-a.hits[id]);
      out.rows.push(...entries.slice(0,6).map(v=>({label:v.name,value:fmt(v.hits[id])+' traced calls',ask:'Where is '+v.name+' in '+v.module+'?',build:'joint'})));
    } else {
      out.text.push(`Mean error was ${m.mae_pp.model.toFixed(3)} percentage points across four known jobs in this new combination. Using the kernel change alone gave ${m.mae_pp.kernel_only.toFixed(3)}. After evaluation the driver fit grew from 16 to ${doc.updated.order.length} labels.`);
      for(const [name,row] of Object.entries(m.cases))
        out.rows.push({label:row.title,value:delta(row.pairs.combined.kernel.change_pp)+' kernel instructions',ask:'joint results '+name});
    }
    out.rows.push({label:'Inspect the module experiment',value:'Original kernel',ask:'zram mounted',build:'zpages'});
    return out;
  }
  function compressedRam(q=''){
    const doc=data.zram;
    if(!doc)return {kind:'zram',title:'Compressed RAM',text:['No paired zram results in this edition.'],rows:[]};
    const s=doc.outcomes, proof=doc.module;
    const words=q.toLowerCase().match(/[a-z_]+/g)||[];
    const k=words.find(w=>Object.hasOwn(s.cases,w));
    const out={kind:'zram',title:'Zram · direct transfers',text:[],rows:[]};
    if(doc.mounted&&words.some(w=>['mounted','ext4','applications','application'].includes(w))){
      const m=doc.mounted, trials=m.observed, found=words.find(w=>Object.hasOwn(trials.cases,w));
      const tab=found?trials.cases[found]:trials.groups.all;
      const noise=tab.control.kernel.runs.map(Math.abs).sort((a,b)=>a-b)[Math.floor(trials.pairs/2)];
      out.title=found?tab.title:'Zram · applications on Ext4';
      out.text.push(`Across ${trials.pairs} groups, this took ${delta(tab.kernel.change_pp)} kernel instructions and ${delta(tab.total.change_pp)} with userspace. The same original module in two fresh guests differed by a median absolute ${pp(noise)} in kernel counts.`);
      if(found){
        const p=m.prediction.forecasts;
        out.text.push(Object.hasOwn(p.updated,found)?
          `Four generated patterns predicted ${delta(p.patterns[found])} kernel instructions. Adding direct transfers predicted ${delta(p.updated[found])}. The model counted ${fmt(m.plan.fields[found].pages)} file payload pages.`:
          'The model withheld its forecast. It could not see the new Git object files before the repack.');
        for(let i=0;i<trials.pairs;i++)out.rows.push({label:'Group '+(i+1),value:fmt(tab.kernel.before[i])+' → '+fmt(tab.kernel.after[i])+' · original repeated '+fmt(tab.control.kernel.after[i])});
        if(current.ramTrace){
          const trace=trials.traces[current.id].functions;
          for(const v of Object.values(trace).filter(r=>r.hits[found]&&r.module===doc.path).sort((a,b)=>b.hits[found]-a.hits[found]).slice(0,5)){
            const source=table.find(r=>r[0]===v.name&&r[1]===v.path&&r[2]===v.line&&r[5]===v.module);
            if(source)out.rows.push({label:v.name,value:fmt(v.hits[found])+' calls in a separate trace',source});
          }
        }
        out.rows.push({label:'All five operations',value:'Mounted drive',ask:'zram mounted'});
      }else{
        const e=trials.mae_pp;
        out.text.push(`Excluding the full image copy gave ${delta(trials.groups.other.kernel.change_pp)} kernel instructions. Both writes produced the same bytes after remount. SQLite and Git passed independent integrity checks.`);
        out.text.push(`Mean absolute error on four new operations with reused data was ${e.patterns.toFixed(3)} points from the calibration patterns, ${e.updated.toFixed(3)} after learning the direct transfers, and ${e.zero.toFixed(3)} for no change. Git had no prediction.`);
        for(const [name,row] of Object.entries(trials.cases))out.rows.push({label:row.title,value:delta(row.kernel.change_pp)+' kernel instructions',ask:'zram mounted '+name});
      }
      out.evidence=m;
    }else if(doc.native&&words.some(w=>['native','host','classifier'].includes(w))){
      const change=p=>Math.abs(p)<.005?'≈ 0%':(p<0?'−':'+')+pp(p);
      out.title='Zram classifier · host CPU time';
      out.text.push('This userspace experiment times only the extracted C classifier. It excludes compression, the block layer and virtual machines. Negative changes mean less thread CPU time.');
      for(const v of Object.values(doc.native)){
        const g=v.groups,c=g.real;
        out.text.push(`With ${v.condition}, the classifier changed by ${change(c.cost_pct)} across six real inputs. It used less CPU in ${c.faster} of ${c.paired} pairs. Identical code varied by a median absolute ${pp(c.absolute_control_pct)}.`);
        out.rows.push({label:v.condition+' · excluding Ext4',value:change(g.without_volume.cost_pct)},
                      {label:v.condition+' · no uniform pages',value:change(g.no_uniform.cost_pct)},
                      {label:v.condition+' · forecast error',value:`${v.error_ns_page.toFixed(2)} ns/page vs ${v.zero_ns_page.toFixed(2)} for no change`});
      }
      out.text.push('Small effects near the equal-code variation are inconclusive. Use the direct transfers for the kernel result.');
      out.evidence=doc.native;
      out.rows.push({label:'Open driver comparison',value:'Direct writes and reads',build:'zpages',ask:'zram results'});
    }else if(k){
      const a=s.cases[k], c=a.write.kernel;
      out.title=a.title+' · '+a.codec;
      out.text.push(`${fmt(a.same)} of ${fmt(a.pages)} pages contained one repeated word. ${a.control?'This is a synthetic control.':'This image is in the primary group.'} All bytes matched after direct readback.`);
      out.text.push(`The model predicted ${delta(a.predicted_pp)} for kernel writes before testing. We measured ${delta(c.change_pp)} for writes and ${delta(a.read.kernel.change_pp)} for reads.`);
      for(let i=0;i<c.before.length;i++)out.rows.push({label:'Write pair '+(i+1),value:fmt(c.before[i])+' → '+fmt(c.after[i])+' · '+delta(c.runs[i])});
      if(current.ramTrace){
        const trace=Object.values(current.ramTrace.functions).filter(r=>r.hits[k]&&r.module===doc.path).sort((a,b)=>b.hits[k]-a.hits[k]);
        for(const v of trace.slice(0,5)){
          const row=table.find(r=>r[0]===v.name&&r[1]===v.path&&r[2]===v.line&&r[5]===v.module);
          if(row)out.rows.push({label:v.name,value:fmt(v.hits[k])+' calls in a separate trace',source:row});
        }
      }
    }else{
      const a=s.groups.real, w=a.write.kernel,d=s.groups.dense.write.kernel;
      out.text.push(`Same boot file and ${fmt(proof.unchanged)} identical modules. Only zram.ko changed. A SHA-256 of the boot image alone matches both versions.`);
      out.text.push(`The six real images changed kernel write cost by ${delta(w.change_pp)} across ${s.pairs} pairs. Images without uniform pages changed it by ${delta(d.change_pp)}. Excluding the mostly empty Ext4 volume gave ${delta(s.groups.without_volume.write.kernel.change_pp)}.`);
      out.text.push(`Four training conditions predicted the six real write effects with ${s.mae_pp.toFixed(3)} percentage points of mean absolute error. Predicting zero gave ${s.zero_mae_pp.toFixed(3)}. The updated model has ${doc.model.order.length} labels.`);
      if(data.joint)out.rows.push({label:'Run both changes',value:'Four combinations on Ext4',ask:'joint results',build:'joint'});
      if(doc.mounted)out.rows.push({label:'Applications on Ext4',value:'File copies, SQLite and Git',ask:'zram mounted'});
      if(doc.native)out.rows.push({label:'Isolated classifier',value:'Host CPU time and controls',ask:'zram native'});
      for(const key of doc.model.order.slice(doc.forecast.order.length)){
        const r=s.cases[key];
        out.rows.push({label:r.title,value:delta(r.write.kernel.change_pp)+' kernel writes'+(r.control?' · control':''),ask:'zram '+key});
      }
    }
    out.rows.push({label:'Read the changed source',value:doc.source,path:doc.source,build:'zpages'},
                  {label:'Changed driver',value:proof.candidate.sha256.slice(0,16),build:'zpages',ask:'Show '+doc.path},
                  {label:'Original driver',value:proof.baseline.sha256.slice(0,16),build:'broadbase',ask:'Show '+doc.path});
    return out;
  }
  function moduleEvidence(){
    const info=current.loadable, all=Object.entries(current.modules), count=fmt(all.length);
    const ram=Object.entries(current.ramTrace?.modules||current.jointTrace?.modules||{}).map(([name,p])=>({
      label:p,value:name==='zram'?'Compressed memory':'Zram dependency',ask:'Show '+p}));
    if(!info&&ram.length)return {kind:'modules',title:'Compressed RAM modules',text:[
      count+' modules were built. These '+ram.length+' were loaded and removed in the zram guest. Select a module for its trace.'],rows:ram};
    if(!info){
      const other=data.ids.filter(k=>builds[k].loadable||builds[k].ramTrace);
      const rows=other.map(k=>({label:builds[k].title,value:'See loaded modules',build:k,ask:'Which modules ran?'}));
      return {kind:'modules',title:'Loadable modules',text:[
        count+' modules were built separately. This revision has no recorded module workload.',
        (other.length?'The wider configurations have module traces. Select a revision below. ':'')+
        (all.length>32?'Showing the first 32 module files. Search for any .ko by name.':'Select a module file to inspect its source.')],
        rows:rows.concat(all.slice(0,32).map(([p,m])=>({label:p,value:m.sha256.slice(0,12),ask:'Show '+p})))};
    }
    const loaded=Object.entries(info.loaded);
    const extra=new Map(Object.values(current.storage||{}).flatMap(v=>v.drivers.map(d=>[d.path,d.name])));
    const otherRows=[...extra].filter(([p])=>!loaded.some(([,v])=>v===p)).map(([p,k])=>({
      label:p,value:current.storage[k]?fmt(current.storage[k].calls)+' calls':'Storage dependency',ask:'Show '+p}));
    for(const row of ram)if(!extra.has(row.label)&&!loaded.some(([,v])=>v===row.label))otherRows.push(row);
    return {kind:'modules',title:'Modules loaded in the guest',text:[
      `${count} built, ${loaded.length} loaded and removed in this separate boot. We traced ${fmt(info.observed)} unambiguous function entries in ${fmt(info.paths)} source files.`,
      `The guest checked ${info.files} files through CramFS, Minix and BFS on RAM disks. It also checked ${info.devices} dummy interfaces in ${info.snapshots} network snapshots. MTD was a CramFS dependency.`,
      (otherRows.length?otherRows.length+' additional modules loaded in separate storage checks. ':'')+'Call counts exclude ambiguous names. Search for any compiled .ko by name.'],
      rows:loaded.map(([id,path])=>({label:path,value:fmt(info.calls[id])+' calls',ask:'Show '+path})).concat(otherRows)};
  }
  function generatedInputs(){
    const group=data.componentInputs?.[current.componentId];
    if(!group)return {kind:'modules',title:'Generated module inputs',text:['No saved component list for this build.'],rows:[]};
    const rows=[];
    for(const [driver,list] of Object.entries(group)){
      for(const [obj,path] of list)if(Object.hasOwn(current.generated,path))
        rows.push({label:path,path,value:driver+' · '+obj});
    }
    return {kind:'modules',title:'Generated module inputs',text:[
        `The link lists contain ${fmt(current.partCount)} object references in ${fmt(Object.keys(group).length)} modules. ${rows.length} references name generated inputs. Each source was retained with its compiler record and object.`,
        `${current.extraPaths.length} files were missing from the original function and compiler index. The extra evidence does not change the recorded model scores or establish that a module ran.`],rows};
  }
  function moduleDetails(name,inputs=false){
    const exact=s=>s.replaceAll('-','_').toLowerCase(), query=exact(name);
    const modules=Object.entries(current.modules).filter(([p])=>exact(p)===query||exact(p).endsWith('/'+query));
    if(modules.length!==1)return {kind:'modules',title:name,
      text:[modules.length?'Multiple modules share this name. Use the full path.':'This module was not built for the selected image.'],
      rows:modules.map(([p,m])=>({label:p,value:m.sha256.slice(0,16),ask:'Show '+p}))};
    const [p,mod]=modules[0], matches=table.filter(r=>r[5]===p), resolved=matches.filter(r=>r[1]);
    const group=data.componentInputs?.[current.componentId]?.[p];
    if(inputs){
      if(!group)return {kind:'modules',title:p,text:['No saved component list for this build.'],rows:[]};
      return {kind:'modules',title:p,text:[
        `Kbuild linked ${fmt(group.length)} primary objects into this module. The rows give their compiler inputs. Generated files have an @build prefix.`,
        'These are the component inputs before module metadata is added. They can include data tables without a callable symbol.'],
        evidence:group,rows:group.map(([obj,path])=>({label:obj,value:path,path}))};
    }
    const files=new Set(resolved.map(r=>r[1])),tag=driverFor(p);
    const seen=tag?resolved.filter(r=>sampleFor(r)).sort((x,y)=>sampleFor(y).calls-sampleFor(x).calls):[];
    return {kind:'modules',title:p,text:[
      fmt(matches.length)+' function records, '+fmt(resolved.length)+' linked to '+fmt(files.size)+' source files.',
      tag?'The guest loaded and removed this module. '+fmt(seen.reduce((n,r)=>n+sampleFor(r).calls,0))+' calls resolved to '+fmt(seen.length)+' functions in the separate workload.':
          'Compiled for this build. We have no guest load record for this module.',
      'Build ID '+mod.build_id, 'SHA-256 '+mod.sha256,
      seen.length?'Showing up to 24 of the most frequently called entries. Select one to see its verified source.':
        'Listed below are up to 24 resolved entries. Select one to see its verified source.'],
      rows:(group?[{label:'View module inputs',value:fmt(group.length)+' object references',ask:'Show inputs for '+p}]:[]).concat((seen.length?seen:resolved).slice(0,24).map(r=>({label:r[0],
        value:(seen.length?fmt(sampleFor(r).calls)+' calls · ':'')+r[1]+':'+r[2],source:r})))};
  }
  function procSchema(){
    const proof=data.procSchema;
    const rows=proof.additions.map(x=>({label:'/proc/'+x.path+' · '+(x.columns===75?'MPTcpExt':x.keys.join(', ')),
      value:x.config+' · '+x.file+':'+x.line,build:'broadbase',path:x.file}));
    return {kind:'configuration',title:'Configuration and /proc fields',rows,evidence:proof,text:[
      `The first reference has ${proof.original_rows} ordered entries. The wider reference has ${proof.wide_rows}. All original entries remain in order. One new Multipath TCP header contains 75 fields. The other eight entries describe memory.`,
      'Independent boots reproduced the two original fingerprints. Only comparisons between these reference configurations allow this exact projection. Edited kernels must match the layout of their own reference.',
      'The rules came from checking an observed mismatch against Linux source. Select a row to open the file that prints the fields.']};
  }
  function diagnosticControl(){
    const d=data.diagnostics;
    const text=[
      'The first 35-job coverage pilot ran with optional IOMMU diagnostics. The next run had those interfaces disabled. Their training recordings used the same 25 workloads. Only the second training recording informed the compiler.',
      `The two kernels returned the same checked outputs. Kconfig changed ${Object.keys(d.settings).length} settings, removing ${d.dropped.length} compiled objects. No device-tree startup tests ran in these measurements.`,
      `The pilot hit ${fmt(d.pilot.hit_lines)} of ${fmt(d.pilot.lines)} measurable lines. The final run hit ${fmt(d.final.hit_lines)} of ${fmt(d.final.lines)}. They shared ${fmt(d.common)} hit lines. Each line is identified by its source path and line number.`,
      'These are separate instrumented runs. A difference in coverage does not establish a speedup.'];
    if(d.attempt)text.push('An earlier, separate boot failed one optional device-tree test and was excluded before collecting workloads.');
    if(d.attempt?.arm64)text.push('With the endpoint described, the independent Arm64 test reported 388 passes and zero failures. The auxiliary checker still flagged differences in the diagnostic messages.');
    const rows=[{label:'Diagnostic pilot',value:fmt(d.only_pilot)+' lines reached only here',build:'broadpilot',ask:'Show total coverage'},
                {label:'Final training kernel',value:fmt(d.only_final)+' lines reached only here',build:'broadcov',ask:'Show total coverage'}];
    for(const [name] of Object.entries(d.settings))rows.push({label:name,value:'Enabled → inactive',build:'broadpilot',ask:name});
    return {kind:'coverage',title:'IOMMU diagnostic control',text,rows,evidence:d};
  }
  function coverageFor(path=null,area=null){
    const pilot=current.id==='broadpilot',key=pilot?'broadpilot':'broadcov';
    const wider=pilot?data.pilotLines:data.wideLines;
    if(current.reference==='broadbase'&&wider){
      const c=builds[key].lineCoverage;
      const entries=Object.entries(wider).filter(([p])=>path?p===path:!area||p.split('/')[0]===area);
      const totals=entries.reduce(([seen,n],[p,r])=>[seen+r[2],n+r[3]],[0,0]);
      const text=[totals[1]?fmt(totals[0])+' of '+fmt(totals[1])+' measurable lines recorded a hit in the 35-job wide panel.':'No measurable lines here in the wide built-in coverage run.'];
      text.push('These counts come from '+key+'. They exclude loadable modules and belong to the original source. The six-panel union uses a different build.');
      if(!path&&!area)text.push(fmt(c.hit_edges)+' of '+fmt(c.edges)+' compiler edges were reached.');
      return {kind:'coverage',title:path||area||'Wider x86-64 coverage',path:path&&entries.length?path:null,text,
        rows:entries.filter(([p,r])=>r[2]).sort((a,b)=>b[1][2]-a[1][2]).slice(0,12).map(([p,r])=>({path:p,label:p,value:fmt(r[2])+' lines'}))};
    }
    const x=data.reach;
    if(!x)return evidence();
    const detail=path?x.byPath[path]:area?x.byArea[area]:null;
    if((path||area)&&!detail)return {kind:'coverage',title:path||area,text:['No measured coverage for this path or subsystem in the instrumented x86-64 build.'],rows:[]};
    const columns=['measurable','union',...x.panels],titles=['Main panel','Device jobs','Boot and setup','Node Exporter','Other applications','PostgreSQL'];
    const metrics=detail?Object.fromEntries(Object.entries(detail).map(([name,arr])=>[name,Object.fromEntries(arr.map((v,i)=>[columns[i],v]))])):x.total;
    const text=[];
    if(path)text.push('These counts belong to the original x86-64 instrumented source. A changed version has its own mapping and cannot inherit these line counts.');
    else if(!area)text.push(fmt(x.reached)+' of '+fmt(x.files)+' instrumented files reached across '+x.panels.length+' recordings on one x86-64 kernel.');
    for(const [key,label] of [['lines','Distinct source lines'],['branches','Branch edges'],['functions','Compiler function instances']]){
      const m=metrics[key];
      text.push(label+' · '+fmt(m.union)+' of '+fmt(m.measurable)+(m.measurable?' ('+(100*m.union/m.measurable).toFixed(2)+'%)':''));
    }
    text.push('Lines count once per path. Branches and function instances count per compiler unit. These recordings include collection activity. The individual panels below overlap.');
    return {kind:'coverage',title:path||area||x.panels.length+' coverage recordings',
       path:path && (sourceId(path)||releasePath(path))?path:null,text,
       rows:x.panels.map((name,i)=>({label:titles[i],value:fmt(metrics.lines[name])+' lines · '+fmt(metrics.branches[name])+' edges'}))};
  }
  function evidence(){
    const b=current, cov=b.coverage, wide=b.reference==='broadbase',lines=wide?builds[b.id==='broadpilot'?'broadpilot':'broadcov']?.lineCoverage:builds.coverage?.lineCoverage;
    const text=[`${fmt(b.objects)} compiled objects with upstream sources. ${fmt(b.mapped)} of ${fmt(b.functions)} function records have locations. ${Object.keys(b.modules).length} loadable modules were built separately.`];
    if(cov) text.push(`The function trace resolved ${fmt(cov.seen_names)} names. ${fmt(cov.mapped_names)} mapped to ${fmt(cov.mapped_files)} source files. ${fmt(cov.unresolved_calls)} ambiguous hits stayed unassigned.`);
    if(b.deps)text.push(fmt(b.deps.paths)+' distinct release files have Kbuild dependencies in '+fmt(b.deps.units)+' objects, with '+fmt(b.deps.edges)+' recorded file-to-object relationships.');
    if(lines) text.push(`Separate ${wide?'wide x86-64 built-in':'x86-64'} instrumentation of the original code recorded ${fmt(lines.hit_lines)} of ${fmt(lines.lines)} measurable lines. It includes the collection path. The inventory spans ${fmt(data.inventory.length)} release entries.`);
    if(data.reach&&!wide)text.push('Across all '+data.reach.panels.length+' coverage recordings, '+fmt(data.reach.total.lines.union)+' source lines were reached. Ask for combined coverage to compare with compiler branches and function instances.');
    if(b.exportTrace)text.push('The independent Node Exporter workload reached '+fmt(b.exportTrace.new.length)+' additional mapped names in a trace covering '+fmt(b.exportTrace.addedFiles.length)+' previously unseen files.');
    if (b.unit) text.push(`KUnit passed ${b.unit.leaves_passed} leaf tests across ${b.unit.suites.length} top-level suites. ${b.unit.skipped.length} skipped.`);
    return {kind:'coverage',title:'Evidence for '+b.title,text,rows:Object.entries(cov?.by_subsystem||{})
      .sort((a,b)=>b[1].names-a[1].names).map(([name,x])=>({label:name+'/',value:fmt(x.names)+' names · '+fmt(x.files)+' files'}))};
  }
  function differences() {
    const d=current.differences;
    if(!d)return {kind:'binary',title:'Compiler comparison',text:['No same-configuration comparison is registered for this build.'],rows:[]};
    const s=d.summary, notes=[fmt(s.resized||0)+' uniquely mapped entries changed size, '+fmt(s.added||0)+' appeared and '+fmt(s.absent||0)+' lost their standalone records. Inlining can account for entries disappearing.'];
    if(current.functionSizes){
      const old=builds[current.reference];
      notes.push('The sum of kernel function sizes went from '+fmt(old.functionSizes)+' to '+fmt(current.functionSizes)+' bytes. The aligned .text section went from '+fmt(old.text_bytes)+' to '+fmt(current.text_bytes)+' bytes. Individual symbols may overlap.');
    }
    if(d.selected.length)notes.push('The automatic feature selection used original training call counts and size changes. It selected '+d.selected.map(x=>x.symbol).join(', ')+'.');
    notes.push('Sizes come from the compiled function records. A matching size cannot establish identical instructions. The list shows up to 50 entries.');
    const rows=d.entries.map(e=>({label:e.name,value:(e.before??'—')+' → '+(e.after??'—')+' bytes',
      source:[e.name,e.path,e.new_line||e.old_line,e.after??e.before,'',''],build:e.after?current.id:current.reference}));
    return {kind:'binary',title:'Changes in the compiled kernel',text:notes,rows};
  }
  function exporterTrace(name){
    const ext=builds.base.exportTrace;
    if(!ext)return exporter();
    const rows=[];
    const text=['These calls come from the separate x86-64 baseline trace. The three scrape modes reached '+fmt(ext.new.length)+' additional mapped names and '+fmt(ext.addedFiles.length)+' files absent from the original workload profiles.'];
    let keys=ext.new.slice(0,14);
    if(name) {
      keys=ext.hits[name]?[name]:[];
      if(!keys.length)text.push('No unambiguous call was attributed to '+name+' in this sample.');
      else text.push('Network-only, five-collector and full scrapes respectively recorded '+ext.hits[name].map(fmt).join(', ')+' calls to '+name+'.');
    }else text.push('Most frequent additional names appear below. Open a row to inspect its original source.');
    for(const fn of keys){
      const r=data.symbols.filter(x=>x[0]===fn && x[1] && !x[5] && (includesBuild(x[6],builds.base.bit)));
      if(r.length===1)rows.push({label:fn,build:'base',source:r[0],value:fmt(ext.hits[fn].reduce((a,b)=>a+b,0))+' calls'});
    }
    return {kind:'extra',title:'Prometheus function coverage',text,rows};
  }
  function exporter(){
    const key=current.exporter?current.id:'stack';
    const scores=builds[key]?.exporter;
    if(!scores)return {kind:'extra',title:'Prometheus Node Exporter',text:['No completed independent scrape panel in this catalog.'],rows:[]};
    const notes=['These extra jobs ran on '+builds[key].title+' (x86-64). The model had original-kernel service traces before measuring this build. Each scenario has '+scores.pairs+' fresh pairs.'];
    if(scores.trained)notes.push('Learning from the seven extra applications changed mean absolute error from '+scores.main_only_mae_pp.toFixed(3)+' to '+scores.mae_pp.toFixed(3)+' percentage points. The next fit includes all '+scores.released+' labels.');
    for(const [key,r] of Object.entries(scores.cases)){
      notes.push(r.title+' · '+r.requests+' requests per run. Forecast of '+delta(r.predicted_pp)+' kernel instructions. Measured '+delta(r.change_pp)+' in the kernel and '+delta(r.combined_pp)+' across kernel and userspace. '+r.lower_count+' of '+scores.pairs+' pairs favored the change.'+(r.flags.length?' Caution — '+r.flags.join(', ')+'.':''));
    }
    notes.push('Mean absolute error was '+scores.mae_pp.toFixed(3)+' percentage points. Assuming no change gave '+scores.zero_mae_pp.toFixed(3)+' points.');
    return {kind:'extra',title:'Prometheus Node Exporter',text:notes,rows:[{label:builds[key].title,value:'x86-64',build:key}]};
  }
  function controlApplications(q){
    const wide=(current.id==='broadopt'||/\b(broadopt|wide|wider)\b/.test(q))&&!/without (entry |function.entry )?tracing|entry hooks (off|disabled)|no tracing|plainopt/.test(q);
    const candidate=wide?'broadopt':'plainopt', ref=wide?'broadbase':'plainbase';
    const extra=builds[candidate]?.controlApps;
    const result={kind:'apps',title:wide?'Applications on the wider kernel':'Applications without function-entry tracing',text:[],rows:[]};
    if(!extra){result.text.push('No independent application results for the alternate configuration in this edition.');return result}
    const one=/(exporter|prometheus|netprobe|hostprobe|fullprobe)/.test(q)?'exporter':
              /(postgres|pgbench|pgread|pgwrite|pggroup|pgbackup|pg_dump|pg_restore)/.test(q)?'postgres':
              /(nginx|uring|fio|repack|kbuild|hackbench)/.test(q)?'applications':null;
    for(const [name,doc] of Object.entries(extra)){
      if(one&&name!==one)continue;
      const label=name==='applications'?'Development and service panel':name==='postgres'?'PostgreSQL':'Node Exporter';
      result.text.push(`${label} · ${doc.pairs} new pairs on ${ref} and ${candidate}. ${wide?"With extra drivers":"With tracing disabled"}, we measured ${delta(doc.all.change_pp)} kernel events and ${delta(doc.all.combined_pp)} events including userspace.`);
      result.text.push(`Using ${doc.trained} observations to transfer the difference between configurations gave ${doc.mae_pp.toFixed(3)} points of error. Copying effects from the original configuration gave ${doc.teacher_mae_pp.toFixed(3)} and predicting zero gave ${doc.zero_mae_pp.toFixed(3)}.`);
      for(const r of Object.values(doc.cases)){
        result.rows.push({label:r.title,value:`${delta(r.change_pp)} kernel · forecast ${delta(r.predicted_pp)} · ${delta(r.combined_pp)} total`});
      }
    }
    if(!result.rows.length)result.text.push('This comparison has no completed matched panel yet.');
    return result;
  }
  function compareMatched(q){
    const suite=/scrape costs/.test(q)?'collectors':
        /substitution|replace.*digit|digit replacement/.test(q)?'substitution':
        /formatter variants?|formatters|paired stores?/.test(q)?'formatters':
        /postgres|pgbench|pgread|pgwrite|pggroup|pgbackup/.test(q)?'postgres':
        /exporter|prometheus|fullprobe|netprobe|hostprobe/.test(q)?'exporter':
        /applications|nginx|fio|io_uring|hackbench|repack|kbuild/.test(q)?'applications':'standard';
    const sheet=data.matched,panels=sheet?.comparisons.filter(d=>d.panel===suite)||[];
    const out={kind:'matched',title:'Matched comparisons',rows:[],text:[]};
    if(!panels.length){out.text.push('No complete pairs in that panel.');return out}
    const words=q.match(/[a-z_]+/g)||[];
    const aliases={nginx:'keepalive',io_uring:'ring',hackbench:'threads',reads:'pgread',commits:'pgwrite',backup:'pgbackup'};
    const group=/held.out|holdout/.test(q)?'holdout':/outside reporting|non.monitor/.test(q)?'non_monitor':/training/.test(q)?'train':null;
    const k=['standard','formatters','substitution'].includes(suite)?group||jobFor(q):words.find(n=>Object.hasOwn(panels[0].jobs,n))||
              words.map(n=>Object.hasOwn(aliases,n)?aliases[n]:null).find(n=>n&&Object.hasOwn(panels[0].jobs,n));
    const label=panels[0].jobs[k]?.title||({non_monitor:'Outside reporting',train:'Training',holdout:'Held out'})[k]||'All jobs';
    out.title=sheet.panels[suite]+' · '+label;
    out.text.push('Medians use fresh, matched guests. A negative cost means fewer instructions. The total includes userspace. These measurements are specific to the guest, configuration and workload.');
    for(const d of panels){
      const v=d.jobs[k]||d.groups[k]||d.estimates;
      out.rows.push({label:d.build+' / '+d.reference,build:d.build,value:delta(-v.kernel.cost_pct)+' kernel · '+delta(-v.total.cost_pct)+' total · '+v.kernel.lower+' of '+d.pairs+' pairs lower in kernel'});
    }
    for(const d of sheet.directions.filter(r=>r.panel===suite&&r.metric==='kernel')){
      if(k&&d.lower.concat(d.higher,d.mixed).includes(k)){
        const state=d.lower.includes(k)?'lower on every build':d.higher.includes(k)?'higher on every build':'mixed or tied';
        out.text.push(d.title+' · '+state+' across '+d.builds.join(', ')+'.');
      }else if(!k)out.text.push(d.title+' · '+d.lower.length+' of '+d.size+' jobs saw lower kernel counts on each of '+d.builds.join(', ')+'.');
    }
    out.text.push('Open Compare to see every pair and switch workloads. Very small effects can vary across runs.');
    return out;
  }
  function postgres(q='',symbol) {
    const base=builds.base,trace=base.postgresTrace,text=[],rows=[];
    const choices=data.ids.filter(id=>builds[id].postgres);
    const key=choices.find(id=>q.split(/\W+/).includes(id))||choices.find(id=>id===current.id)||
              choices.find(id=>id==='tuned')||choices[0];
    const report=builds[key]?.postgres;
    const rules=[/\b(pgread|lookups?|reads?)\b/,/\b(pgwrite|commits?|updates?|writes?)\b/,
                 /\b(pggroup|aggregates?|groups?|grouped)\b/,/\b(pgbackup|backup|dump|restore|pg_dump|pg_restore)\b/];
    const job=rules.findIndex(rule=>rule.test(q));
    if(trace && (symbol || /\b(trace|calls?|source|functions?|coverage|files?|additional|reach|reached)\b/.test(q))){
      text.push(`The original x86-64 guest recorded calls to ${fmt(Object.keys(trace.hits).length)} unambiguous function names from ${fmt(trace.mappedFiles)} source files across four PostgreSQL jobs.`);
      text.push(`Compared with the 45 earlier jobs, ${fmt(trace.new.length)} names and ${fmt(trace.addedFiles.length)} files were additional. These separate counts include kernel activity during the workload and its result checks.`);
      if(symbol){
        const hits=trace.hits[symbol];
        if(hits)trace.cases.forEach((n,i)=>rows.push({label:trace.titles[i],value:fmt(hits[i])+' calls to '+symbol}));
        else text.push('There is no resolved PostgreSQL count for '+symbol+'.');
      }else{
        const count=name=>job<0?trace.hits[name].reduce((a,b)=>a+b,0):trace.hits[name][job];
        const selection=/\b(new|extra|additional)\b/.test(q)?trace.new:Object.keys(trace.hits);
        const keys=selection.filter(n=>count(n)>0).sort((a,b)=>count(b)-count(a)||a.localeCompare(b)).slice(0,14);
        const records=new Map(keys.map(n=>[n,[]]));
        for(const r of data.symbols)if(records.has(r[0])&&r[1]&&!r[5]&&(includesBuild(r[6],base.bit)))records.get(r[0]).push(r);
        for(const [label,found] of records)if(found.length===1)rows.push({label,build:'base',source:found[0],value:fmt(count(label))+' calls'});
      }
      return {kind:'postgres',title:job<0?'PostgreSQL function trace':trace.titles[job]+' trace',text,rows};
    }
    if(!report)return {kind:'postgres',title:'PostgreSQL',text:['No complete comparison in this edition.'],rows};
    text.push(`${builds[key].title} · ${report.pairs} matched groups. Kernel instructions changed by ${delta(report.all.change_pp)} and the total with userspace by ${delta(report.combined.change_pp)}. Each group shares one original guest across four comparisons.`);
    text.push(`Mean absolute forecast error was ${report.main_only_mae_pp.toFixed(3)} points after 35 jobs, ${report.mae_pp.toFixed(3)} after 45 and ${report.zero_mae_pp.toFixed(3)} for a zero forecast. Each fit learned all ${report.released} labels only after evaluation.`);
    if(job>=0){
      const r=report.cases[trace.cases[job]];
      text.push(`${r.title} · predicted ${delta(r.predicted_pp)}, measured ${delta(r.change_pp)} kernel and ${delta(r.combined_pp)} total. Verified ${r.check}. Lower kernel cost in ${r.lower_count} of ${report.pairs} groups.`);
      text.push('Closest earlier trace · '+r.nearest+' ('+(100*r.overlap).toFixed(1)+'% affinity).'+(r.flags.length?' Model notes · '+r.flags.join(', ')+'.':''));
      if(r.donors.length)text.push('Largest signed model weights · '+r.donors.map(([name,w])=>name+' '+w.toFixed(3)).join(', ')+'.');
      for(const [i,v] of r.runs.entries())rows.push({label:'Group '+(i+1),value:fmt(r.before[i])+' → '+fmt(r.after[i])+' · '+delta(v)});
      rows.push({label:'Open original trace',value:r.title,ask:'PostgreSQL '+trace.cases[job]+' trace'});
    }else if(/\b(vs|direct|impact|compare|added|refresh|difference)\b/.test(q)){
      text.push('Each contrast uses both counts in the same group. Negative cost changes mean fewer instructions.');
      for(const item of base.databaseComparisons)rows.push({label:item.build+' vs '+item.reference,build:item.build,value:delta(item.all.change_pp)+' kernel · '+delta(item.combined.change_pp)+' total'});
    }else{
      for(const n of trace.cases){
        const v=report.cases[n];
        rows.push({label:v.title,value:delta(v.change_pp)+' kernel · '+delta(v.combined_pp)+' total',ask:'PostgreSQL '+key+' '+n});
      }
      rows.push({label:'Which changes helped?',value:'Direct comparisons',ask:'Compare PostgreSQL builds'});
    }
    return {kind:'postgres',title:'PostgreSQL 17.12',text,rows};
  }
  function applications(q='',name) {
    const ext=builds.base.appTrace;
    const ids=data.ids.filter(k=>builds[k].applications);
    const k=ids.includes(current.id)?current.id:ids.includes('stack')?'stack':ids[0];
    const summary=builds[k]?.applications;
    const text=[],rows=[];
    if (ext && (name || /\b(reach|trace|functions?|source|files|extra calls|calls?)\b/.test(q))) {
      text.push(`The additional application panel on the original x86-64 build reached ${fmt(ext.new.length)} more mapped names and ${fmt(ext.addedFiles.length)} more source files than its main panel.`);
      const cols=ext.cases.map((n,i)=>[n,ext.titles[i],i]);
      if(name) {
        const hits=ext.hits[name];
        if(!hits)text.push('No unambiguous baseline count was recorded for '+name+'.');
        else for(const [n,title,i] of cols)rows.push({label:title,value:fmt(hits[i])+' calls to '+name});
      }else{
        for(const sym of ext.new.slice(0,14)){
          const r=data.symbols.filter(x=>x[0]===sym&&x[1]&&!x[5]&&(includesBuild(x[6],builds.base.bit)));
          if(r.length===1)rows.push({label:sym,build:'base',source:r[0],value:fmt(ext.hits[sym].reduce((a,b)=>a+b,0))+' calls'});
        }
      }
      return {kind:'apps',title:'Additional application traces',text,rows};
    }
    if(!summary)return {kind:'apps',title:'Additional application tests',text:['No completed independent application comparisons in this edition.'],rows:[]};
    text.push(`${builds[k].title} · ${summary.pairs} x86-64 pairs with seven new application jobs. The median was ${delta(summary.all.change_pp)} kernel events and ${delta(summary.combined.change_pp)} for the complete guest intervals.`);
    const tests={kbuild:/kbuild|module build/,repack:/git repack|fsck|repack/,aio:/\baio\b|libaio|\bfio\b/,ring:/uring|\bring\b|\bfio\b/,
                 keepalive:/nginx|keep.?alive/,connect:/nginx|new connections?/,threads:/hackbench|threaded/};
    const focus=Object.keys(tests).filter(n=>tests[n].test(q)||q===n);
    for(const n of focus.length?focus:Object.keys(tests)){
      const v=summary.cases[n];
      text.push(`${v.title} · predicted ${delta(v.predicted_pp)}, measured ${delta(v.change_pp)} kernel events. In ${v.lower_count} of ${summary.pairs} pairs this build used fewer. Including userspace gave ${delta(v.combined_pp)}.${v.flags.length?' Model caution — '+v.flags.join(', ')+'.':''}`);
      if(focus.length)text.push('Checked output · '+v.check);
    }
    text.push(`The model used ${summary.donor_count} prior jobs and reached a mean absolute error of ${summary.mae_pp.toFixed(3)} percentage points. The zero-change error was ${summary.zero_mae_pp.toFixed(3)}. After scoring, it had ${summary.labels} labels.`);
    for(const id of ids)rows.push({label:builds[id].title,build:id,value:delta(builds[id].applications.all.change_pp)});
    return {kind:'apps',title:'Independent applications',text,rows};
  }
  function hardware(name) {
    const h=builds.base.deviceTrace, view=current.devices, rows=[];
    const t=[`The private x86-64 guest used SATA, USB storage, Virtio SCSI and two virtual Ethernet adapters. No host drive or host network was attached.`];
    if(view)for(const id of ['sata','usb','scsi','adapter'])t.push(id+' · '+view.checks[id]);
    else t.push('This build has no device validation record. The coverage figures, where available, use the instrumented x86-64 image.');
    if(h){
      const m=h.merged,d=h.drivers;
      t.push(`Main jobs reached ${fmt(m.panel)} lines. The device tasks added ${fmt(m.additional_device_lines)}. Boot and setup added another ${fmt(m.further_boot_lines)}. The union covers ${fmt(m.union)} of ${fmt(m.measurable)} measurable lines on this image.`);
      t.push(`Driver coverage went from ${fmt(d.panel)} to ${fmt(d.union)} of ${fmt(d.measurable)} lines. In the source view use the coverage selector to switch between the three runs.`);
      if(name){
        if(h.hits[name])h.hits[name].forEach((n,i)=>rows.push({label:h.titles[i],value:fmt(n)+' calls to '+name}));
        else t.push('No resolved device trace count was recorded for '+name+'.');
      }else for(const fn of h.new.slice(0,16)){
        const r=data.symbols.filter(x=>x[0]===fn&&x[1]&&!x[5]&&(includesBuild(x[6],builds.base.bit)));
        if(r.length===1)rows.push({label:fn,value:fmt(h.hits[fn].reduce((a,b)=>a+b,0))+' calls',build:'base',source:r[0]});
      }
    }
    return {kind:'apps',title:'Virtual device checks',text:t,rows};
  }
  function probes(){
    const b=current, rows=data.summary?.probes||[];
    const own=rows.find(x=>x.build===b.id);
    if(!own){
      const text=[b.stats?.members?.length?'The combination used earlier training fits to predict the effect before validating it with full pairs. Its individual experiments are listed below.':'This image has no active paired probe plan. Choose an experiment below.'];
      return {kind:'learning',title:'Active test selection',text,
        rows:rows.map(x=>({build:x.build,label:builds[x.build].title,value:x.jobs+' jobs · '+x.fraction_pct.toFixed(2)+'% of a full pair'}))};
    }
    const order=b.models.plan.selected;
    return {kind:'learning',title:'First tests for '+b.title,text:[
      `The model chose ${own.jobs} jobs from the 25 training jobs. It ranked each next job by expected reduction of uncertainty divided by its estimated execution cost.`,
      `These two guest runs used ${fmt(own.probe_pair_events)} kernel and userspace events, or ${own.fraction_pct.toFixed(2)}% of the reference full pair. Counts exclude boot, setup, tracing and validation. Full runs followed for evaluation.`,
      `The first estimates missed by ${own.early_mae_pp.toFixed(3)} percentage points on average. With 25 jobs the error was ${own.training_mae_pp.toFixed(3)}. Predicting no change gave ${own.zero_mae_pp.toFixed(3)}.`,
      'The remaining uncertainty is a model estimate. It gives no guarantee of accuracy.'],
      rows:order.map((x,i)=>({job:x.case,label:(i+1)+'. '+title(x.case),value:(100*x.remaining_proxy).toFixed(1)+'% uncertainty left'}))};
  }
  function resume(item){
    if(item.build!==current.id)select(item.build);
    previous=item;
    return item;
  }
  function reused(){
    const b=current, h=b.history;
    if(!h)return learning();
    const p=h.prior,t=h.scores.before;
    const text=[h.frozen_before_counts?'Recorded before this revision’s performance runs.':'Retrospective replay in the original revision order.',
      `${fmt(p.observed)} mapped function size transitions had baseline training calls. Earlier changes covered ${(p.support*100).toFixed(1)}% of the weighted transition evidence. Matching sizes cannot prove that two functions behave identically.`,
      `Error on ten held-out jobs before measuring this change was ${t.mae_pp.toFixed(3)} percentage points. The zero-change reference gave ${t.zero_mae_pp.toFixed(3)}.`];
    if(h.scores.early)text.push(`Updating the historical prediction with the active probes gave ${h.scores.early.mae_pp.toFixed(3)} points of error. The same probes alone gave ${b.stats.early.mae_pp.toFixed(3)}.`);
    const rows=p.history.filter(x=>x.coefficient>.0001).sort((a,b)=>b.coefficient-a.coefficient).map(r=>({label:builds[r.build].title,value:'weight '+r.coefficient.toFixed(4),build:r.build}));
    if(!rows.length)text.push('No earlier build supplied a matching signal. The initial model stayed at zero change.');
    return {kind:'learning',title:'Learning from earlier changes',text,rows};
  }
  function oneTest(){
    const available=data.ids.filter(k=>builds[k].oneTest);
    const more=available.filter(k=>k!==current.id).map(k=>({build:k,ask:'Show one test',label:builds[k].title,value:'One-test prediction'}));
    if(!current.oneTest)return {kind:'learning',title:'One new test',text:['Choose a build with a prospective one-job forecast.'],rows:more};
    const {study:d,plan:p}=current.oneTest, i=p.order.indexOf(p.selected);
    const scores=d.holdout.scores;
    const weights=p.donors.map(k=>k+' '+(p.weights[k][i]*100).toFixed(1)+'%');
    const text=[
      `The model chose ${title(d.selected)} from the 25 training jobs. It used disagreement across earlier results, execution overlap and the original cost of the job.`,
      `For this job, matching function sizes before and after the edits gave these weights · ${weights.join(' · ')}. The measured kernel count was ${delta(d.observed)} relative to ${d.reference}. ${d.clipped?'The correction reached its limit.':'The correction stayed within its limit.'}`,
      `One test used ${fmt(d.events)} events including user code. The usual ${d.conventional.length} used ${fmt(d.conventional_events)}. Counts exclude control, boot and setup. Both methods used two guests.`,
      'Prediction error covers the same ten jobs on this new build. Previous builds already ran them. A forecast does not verify program output.'
    ];
    const labels={one:'One new test',before:'Binary weights only',equal:'Equal donor weights',teacher:'Original x86 model',standard:'Usual tests',zero:'Assume no change'};
    const rows=Object.keys(labels).map(k=>({label:labels[k],value:scores[k].mae_pp.toFixed(3)+' pp mean error'}));
    if(current.oneTest.guard){
      const g=current.oneTest.guard;
      const s=g.reserved;
      text.push(`Removing each earlier build in turn tested whether one observation should change other forecasts. Of ten reserved jobs, ${s.suppressed} adjustments were dropped, ${s.reduced} reduced and ${s.unchanged} unchanged. This check uses no extra guest runs.`);
      rows.push({label:'One test with donor check',value:g.holdout.scores.guarded.mae_pp.toFixed(3)+' pp mean error'});
    }
    for(const n of d.holdout_ids){
      const c=d.cases[n];
      rows.push({label:title(n),job:n,value:delta(c.one)+' predicted · '+delta(c.actual)+' measured'});
    }
    return {kind:'learning',title:'One new test · '+current.id,text,rows:rows.concat(more),evidence:current.oneTest};
  }
  function replayBudget(n=4){
    const g=current.budget;
    if(!g)return {kind:'learning',title:'Workload budget replay',text:['Choose an x86-64 performance change to explore the 25 calibration jobs.'],rows:data.ids.filter(k=>builds[k].budget).map(k=>({label:builds[k].title,build:k,value:k}))};
    if(!Number.isInteger(n)||n<0||n>=g.rows.length)return {kind:'learning',title:'Budget outside the panel',text:['Choose 0 through 25 training jobs.'],rows:[]};
    const r=g.rows[n], list=g.rows.slice(1,n+1);
    return {kind:'learning',title:'Workload budget replay',text:[
      `After ${n} training jobs, the active order gave ${r.active_mae_pp.toFixed(3)} percentage points of error on the ten held-out jobs. Cost was ${r.active_cost_pct.toFixed(2)}% of a baseline panel.`,
      `The cheapest order gave ${r.cheap_mae_pp.toFixed(3)} points of error at ${r.cheap_cost_pct.toFixed(2)}% of panel cost. The median over ${g.random_orders} random orders was ${r.random_mae_pp.toFixed(3)} points at ${r.random_cost_pct.toFixed(2)}% median cost.`,
      'This is a replay using the saved full-run job medians, starting from the '+g.prior+'. Cost includes guest userspace and excludes boot, setup and profiling. Physical probe results are separate.'],
      rows:list.map((step,i)=>({job:step.chosen,label:(i+1)+'. '+title(step.chosen),value:step.active_mae_pp.toFixed(3)+' pp'}))};
  }
  function componentEvidence(){
    const s=builds.tuned?.stats, c=s?.components;
    if(!c)return {kind:'learning',title:'Isolating the changes',text:['There is no completed comparison with a separate compiler-only build in this version.'],rows:[]};
    const a=c.compiler_change;
    const text=[`Across ${a.repeats} groups, the combined build used ${delta(a.all.change_pp)} kernel instructions relative to the compiler-only build. Outside reporting, the difference was ${delta(a.non_monitor.change_pp)}.`,
      'The combined build withheld old profiles for edited files. This comparison captures the source edits and that feedback change together.'];
    if(s.interactions?.all){
      const i=s.interactions.all;
      text.push(`Relative to the sum of the two individual effects, the extra kernel cost was ${i.median.toFixed(3)} percentage points, ranging from ${i.minimum.toFixed(3)} to ${i.maximum.toFixed(3)}. A positive value means fewer savings than expected.`);
    }
    return {kind:'learning',title:'Isolating the changes',text,rows:Object.values(c).map(v=>({
      label:v.reference+' → '+v.build,value:delta(v.all.change_pp),build:v.build}))};
  }
  function refreshEvidence(){
    const b=builds.adapted,t=b?.trainingControl;
    if(!t)return {kind:'learning',title:'Retraining after edits',text:['No matched comparison of updated compiler feedback is registered.'],rows:[]};
    return {kind:'learning',title:'Retraining after edits',text:[
      `GCC accepted new profiles for ${fmt(Object.keys(b.retrained.units).length)} edited units. ${fmt(b.retrained.untouched)} other source-linked compiler objects retained identical hashes. The boot offsets changed in ${fmt(b.retrained.regenerated.length)} objects.`,
      `In ${t.repeats} fresh groups, the refreshed image used ${delta(t.all.change_pp)} kernel instructions than the first combined kernel. Outside reporting it used ${delta(t.non_monitor.change_pp)}. Including guest userspace, the difference was ${delta(t.kernel_plus_user.change_pp)}.`,
      'The two images share the same C edits. This comparison measures the change from refreshing the branch profiles. Each group also included a fresh original guest.'],
      rows:[{label:'Refreshed build',build:'adapted',value:b.image.slice(0,14)},{label:'Earlier combination',build:'tuned',value:builds.tuned.image.slice(0,14)}]};
  }
  function compiler(){
    const b=current,c=b.compiler,l=b.inline;
    if(!c)return {kind:'compiler',title:'Profile feedback',text:['Select a compiler experiment to inspect per-object feedback.'],rows:data.ids.filter(k=>builds[k].compiler).map(k=>({label:builds[k].title,value:fmt(builds[k].compiler.applied)+' units',build:k}))};
    const text=[`GCC confirmed ${fmt(c.confirmed_arcs)} edge counts in ${fmt(c.applied)} objects. ${fmt(c.fallback)} used ordinary settings and ${c.unused.length} profiles were unused. The counts came only from the original 25 training jobs.`];
    if(b.wide){
      const {proof:p,comparisons:c}=b.wide;
      text.push(`Against the same source edits with normal compiler settings, adding fresh profile feedback and the inlining policy changed kernel instructions by ${delta(c.compiler_on_edits.all.change_pp)} and combined instructions by ${delta(c.compiler_on_edits.kernel_plus_user.change_pp)}.`);
      text.push(`In the same groups, the source edits alone changed kernel instructions by ${delta(c.edits_alone.all.change_pp)}. All ${fmt(p.modules)} loadable module binaries matched exactly. The 35-job coverage panel supplied no training counts.`);
    }
    if(l)text.push(`A separate inlining budget was applied to ${l.accepted} active C files. The rows show baseline training calls in those files.`);
    const rows=Object.values(l?.units||{}).sort((a,b)=>b.training_calls-a.training_calls).map(u=>({label:u.source,path:u.source,value:fmt(u.training_calls)+' calls'}));
    return {kind:'compiler',title:'Measured compiler inputs',text,rows};
  }
  function learning() {
    const b=current, e=b.stats?.early || b.stats?.forecast, t=b.stats?.training;
    const notes=[`Ledger update ${b.order} · ${b.ledger.slice(0,16)}. Each build is linked to its binary, source versions and checked observations.`];
    if (b.models.plan?.selected?.length) notes.push('Calibration jobs were '+b.models.plan.selected.map(x=>x.case).join(', ')+'.');
    if (e) notes.push(`The early prediction missed by ${e.mae_pp.toFixed(3)} percentage points on average across ${e.n} held-out jobs. Predicting no change missed by ${e.zero_mae_pp.toFixed(3)} points.`);
    if (t) notes.push(`With all 25 training jobs, the mean absolute error was ${t.mae_pp.toFixed(3)} points. The final memory adds the held-out measurements after scoring.`);
    if(b.differences?.retrospective)notes.push('In a retrospective check, the model using automatic function selection and 25 labels missed by '+b.differences.retrospective.mae_pp.toFixed(3)+' percentage points. The same data were already available when that check was designed.');
    if(b.role==='configuration')notes.push('The control pair ran without entry hooks. The starting predictions came from the corresponding profiled configuration. Its original call features are a proxy for this fit.');
    if(b.role==='transfer')notes.push('Before calibration on '+(b.arch==='arm64'?'Arm64':b.arch==='riscv64'?'RISC-V':'the wider x86-64 build')+', the x86-64 estimate missed by '+b.stats.forecast.mae_pp.toFixed(3)+' percentage points on average. Each comparison uses a baseline with the same architecture and configuration.');
    if(b.stats?.additive)notes.push('Adding the independent predictions without adjusting for extra decimal calls gave a held-out error of '+b.stats.additive.mae_pp.toFixed(3)+' percentage points.');
    if(b.compiler) notes.push(`GCC confirmed profile use for ${fmt(b.compiler.applied)} translation units and ${fmt(b.compiler.confirmed_functions)} functions.`);
    const rows=Object.entries(e?.forecasts||{}).sort((a,b)=>Math.abs(b[1].predicted_pp-b[1].actual_pp)-Math.abs(a[1].predicted_pp-a[1].actual_pp))
      .map(([n,x])=>({label:title(n),job:n,value:`${Math.abs(x.predicted_pp-x.actual_pp).toFixed(2)} pp error`}));
    return {kind:'learning',title:'Learning history',text:notes,rows};
  }
  function answer(input) {
    const q=input.trim(), lower=q.toLowerCase(), tokens=q.match(/[a-zA-Z_][a-zA-Z0-9_.$]*/g)||[];
    if(/^(?:show )?confidence audit\b/.test(lower)){
      const result=confidenceAudit(q);
      result.build=current.id;
      previous=result;
      return result;
    }
    if(/^(?:(?:show )?first appearances|first entry for)\b/.test(lower)){
      const result=firstAppearance(q);
      result.build=current.id;
      previous=result;
      return result;
    }
    if(/^(?:show )?(entry scope|mixed formatter|native combination)\b/.test(lower)){
      const result=lower.includes('native combination')?hostMixAnswer(q):
        lower.includes('mixed formatter')?mixedAnswer(q):scopeAnswer(q);
      result.build=current.id;
      previous=result;
      return result;
    }
    if(/^(?:(?:show )?collector transfer|compare (?:scrape costs|substitution|formatters))\b/.test(lower)){
      const result=lower.startsWith('compare ')?compareMatched(lower):scraperTransfer(q);
      result.build=current.id;
      previous=result;
      return result;
    }
    const kernelFormatter=/^(?:show )?(?:formatter transfer|kernel formatter)\b/.test(lower);
    if(kernelFormatter||/^(?:estimate formatter|(?:show )?native counters)\b/.test(lower)){
      const result=kernelFormatter?formatterTransfer(q):formatterAnswer(q);
      result.build=current.id;
      previous=result;
      return result;
    }
    const hashes=lower.match(/\b[a-f0-9]{64}\b/g);
    if(hashes)return identifyAnswer(hashes);
    const hash=lower.match(/\b([a-f0-9]{40})\b/);
    if (hash) {
      const matches=identify(hash[0]);
      return {kind:'identity',title:matches.length?'Registered artifact':'Unrecognized identity',text:[hash[0]],
        rows:matches.map(m=>({label:builds[m.id].title,value:m.part,build:m.id}))};
    }
    const lineQuery=q.match(/^(?:(?:show|trace|follow) )?(?:(?:source |entry )?line history|line predictions?) (?:for |of )?([a-zA-Z_][\w.$]*?)(?: in (vmlinux|(?:[\w.+-]+\/)*[\w.+-]+\.ko))?[?.]?$/i);
    if(lineQuery||/^(?:show )?(?:source |entry )?line (?:transfer|predictions|model|history)[?.]?$/i.test(q)){
      const part=lineQuery?.[2];
      const answer=lineQuery?lineHistory(lineQuery[1],part?.toLowerCase()==='vmlinux'?'':part??null):lineSummary();
      answer.build=current.id;
      previous=answer;
      return answer;
    }
    const trace=historyRequest(q);
    if(trace){trace.build=current.id;previous=trace;return trace}
    const treeQuery=/\b(release inventory|whole tree|whole kernel|tree inventory|release footprint|build evidence|which (kernels|builds|versions|revisions) (compiled|included|used|mapped|ran|contain))\b/.test(lower);
    const bk=treeQuery?null:buildFor(q);
    if (bk && current.id!==bk) select(bk);
    const follow=previous && /(\bit\b|\bits\b|\bthe same\b|\bthis\b|\bthat\b|\bthere\b|^compare|^and |^what about|^which (jobs|tests|workloads)|^why|^how (did|accurate)|^any (changes|regressions))/.test(lower);
    const compare=/\b(compar\w*|history|differ\w*|across|versions?|revisions?|vs|versus|against|changes?|changed)\b/.test(lower);
    const multi=/\b(all|builds|kernels|versions|revisions|history|arm64|arm|x86|risc[ -]?v(64)?|rv64|architectures|across)\b/.test(lower);
    const prediction=/(forecast|why|expect|prediction|predict|donor|error|model|learn|estimate|miss|weight|evidence|accuracy|accurate)/.test(lower);
    const named=tokens.filter(w=>index.has(w) && (w.includes('_') || w.length>=4 && !Object.hasOwn(job,w)
        && !['show','open','read','name','file','data','page','list','test','swap','time','work','code','more','slow','faster','what','changed','start','trace','check','compare','status','help','owner','next','calls','count','miss','history','answer','cost','where','test','kernel','base','baseline','image','through','model','error','memory','before','after','stats','first','load','update','summary'].includes(w.toLowerCase())));
    const path=q.match(/(?:@build\/)?(?:[\w.-]+\/)+[\w.+-]+\.(?:c|S|h|rs|py|txt|rst)\b/);
    const n=jobFor(q);
    let out;
    const exactPath=q.trim().replace(/^(?:(?:please )?(?:open|show|read|find)(?: me)?(?: the)?(?: file| source)?)\s+/i,'').replace(/\?$/,'');
    const opt=q.match(/\bCONFIG_[a-zA-Z0-9_]+\b/i), obj=q.match(/(?:[\w.+-]+\/)+[\w.+-]+\.o\b/);
    const wantsReaders=/\b(objects?|depend\w*|consum\w*|includ\w*|use[sd]?|rebuild\w*|readers?|references?)\b/.test(lower);
    const supplied=opt && (setting(opt[0])!==null?opt[0]:opt[0].toUpperCase());
    const coverageQuery=/\b(coverage|covered|reach|reached|which lines|executed|branch edges)\b/.test(lower);
    const scope=lower.match(/\b(?:in|under|for|of|within|subsystem)\s+([a-z0-9_-]+)\/?\b/);
    const modulePath=q.match(/(?:[\w.+-]+\/)*[\w.+-]+\.ko\b/);
    const count=lower.match(/\b(\d+)[ -](?:calibration |training |active |selected )?(?:probes?|tests?|jobs?|workloads?)\b/);
    const targetFile=path?.[0]||(follow&&/\b(file|that path|this path|that source|there|cover (it|that))\b/.test(lower)&&(previous.path||previous.source?.[1]));
    const filePanel=targetFile&&/\b(workloads?|jobs?|performance tests?|which tests|replay)\b/.test(lower)&&!coverageQuery&&!jobFor(q.replace(path?.[0]||'',''));
    if(!path&&(/\b(native counters|decimal (formatter|counter) (costs?|timings?)|formatter (study|timings?|results))\b/.test(lower)))out=formatterAnswer(q);
    else if(treeQuery)out=footprint(path?.[0],q.match(/\b(?:in|for|under)\s+([(\w).-]+(?:\/[\w.-]+)?)/i)?.[1]);
    else if(!path&&/\b(compiler probes?|source probes?|preprocessing (budget|requests?)|macro expansion)\b/.test(lower)){
      const size=lower.match(/\b(\d+)\b/);
      out=compilerProbes(size?Number(size[1]):32);
    }
    else if(!path&&/\b(one|single)[ -](new )?(test|job|probe)( experiment| study| forecast)?\b/.test(lower)&&!count)out=oneTest();
    else if(modulePath)out=moduleDetails(modulePath[0],/\b(inputs?|constituents?|linked objects?|components?) (?:for|of|in)\b/.test(lower));
    else if(!path&&/\b(generated (?:module )?(?:sources|inputs)|module generators)\b/.test(lower))out=generatedInputs();
    else if(data.joint&&!path&&!opt&&(/\b(joint results|combined zram|driver interaction|both changes|four[- ]way)\b/.test(lower)||
            current.jointTrace&&/\b(zram|joint|interaction|combined results)\b/.test(lower)&&!/\b(native|direct|source ranking|path history)\b/.test(lower)))
      out=combinedDrive(lower);
    else if(!path&&!opt&&/\b(zram|compressed ram)\b/.test(lower)&&!/\b(source ranking|path history)\b/.test(lower))out=compressedRam(lower);
    else if(!path&&!opt&&/\b(matched (comparisons?|effects|results|builds)|compare (all |matched )?(builds|configurations|kernels|substitution|formatters)|which (changes|builds) helped|where did the changes help)\b/.test(lower))
      out=compareMatched(lower);
    else if(!path && !opt && /\b(postgres(?:ql)?|pgbench|pgread|pgwrite|pggroup|pgbackup|pg_dump|pg_restore)\b/.test(lower))
      out=(/without (entry |function.entry )?tracing|entry hooks (off|disabled)|no tracing|plainopt/.test(lower)||
           (current.controlApps&&!/\b(trace|source|functions?|compare|coverage|calls?|reached|additional)\b/.test(lower)))?
        controlApplications(lower):postgres(lower,named.find(n=>n.includes('_') && !['pg_dump','pg_restore'].includes(n)));
    else if(!path && !opt && /\b(filesystem checks?|storage (tests?|traces?|checks?|workloads?|profiles?)|git and database|database readback|(?:ext4|xfs|f2fs|erofs|squashfs|btrfs) (?:storage|filesystem|calls|profile))\b/.test(lower))
      out=storageAnswer(lower.match(/\b(ext4|xfs|btrfs|f2fs|squashfs|erofs)\b/)?.[1]);
    else if(/(module ranking|entry.lines?|line (model|predictions?)|component (model|files)|predict(ed)? (an? |the )?(line|entry line))/.test(lower))out=moduleRanking();
    else if(/\bmodules\b/.test(lower)&&/\b(ran|actually|loaded|used|unloaded|executed|traced|loadable|list|show)\b/.test(lower))out=moduleEvidence();
    else if(/(review order|file review|source review|which (file |source )?(assignments|proposals|guesses) (to|should|need)|missed (file|source) (errors|mistakes))/.test(lower))out=reviewOrder(/\b5\s*%/.test(lower)?5:1);
    else if(data.procSchema&&!path&&/\b(proc schema|schema changes|field names|proc fingerprint|field layout)\b/.test(lower))out=procSchema();
    else if(data.diagnostics&&!path&&/\b(diagnostic control|compare (the )?(coverage )?pilot|iommu diagnostics|diagnostic pilot|pilot comparison)\b/.test(lower))out=diagnosticControl();
    else if(filePanel)out=fileJobs(targetFile);
    else if(/(retrain|refresh(ed|ing)? (the )?(compiler|feedback|profiles?))/.test(lower))out=refreshEvidence();
    else if(/(budget replay|replay budget|workload budget|random order|cheapest (jobs|order))/.test(lower)||count&&/(replay|calibrat|select|budget|predict|just |only )/.test(lower))
      out=replayBudget(count?Number(count[1]):4);
    else if(/(compiler.only|isolate (the )?(gains|changes)|source edits add|source changes add|interaction cost|component (effects|comparison))/.test(lower))out=current.wide?compiler():componentEvidence();
    else if(/(residual|uncertaint(y|ies)|confidence|how sure|error (band|range)|prediction interval|forecast (error|range)|wrong direction|unexpected results)/.test(lower))out=errorBands();
    else if(/(source ranking|file rank(er|ing)|hidden (paths|files|labels)|source.assisted|unfamiliar functions|without (debug|dwarf)|definition.shaped)/.test(lower))out=sourceRanking();
    else if(/(first[ -]seen|new (function|name|symbol)s?|unseen (name|symbol|function)s?|link[ -]order|wrong (path|file)|location (filter|error)|withheld (path|guess))/.test(lower))out=firstSeen();
    else if(obj)out=objectAnswer(obj[0]);
    else if(data.reach && path && coverageQuery)out=coverageFor(path[0]);
    else if(data.reach && coverageQuery && scope && Object.hasOwn(data.reach.byArea,scope[1]))out=coverageFor(null,scope[1]);
    else if(data.reach && /(coverage union|combined coverage|all (?:five|six|6) (recordings|panels)|total coverage|branch coverage|how much of (the )?(linux )?kernel|overall coverage)/.test(lower))out=coverageFor();
    else if(supplied)out=wantsReaders&&!multi?dependencies(supplied):configAnswer(supplied,multi||compare);
    else if(wantsReaders && (path||follow && previous.path))out=dependencies(path?.[0]||previous.path);
    else if(emitted.has(exactPath) || sourceId(exactPath))out=fileAnswer(exactPath);
    else if(path) out=fileAnswer(path[0]);
    else if (/(source (associations?|model|learning|predict\w*)|location (learning|model|predictions?)|path (model|learning|predictions?)|predict\w* (the )?(source |file )?(path|location)|which file did .*predict|learn\w* source (files|locations))/.test(lower))
      out=pathLearning(named.find(w=>w.includes('_')));
    else if (/\b(hardware panel|devices?|drivers?|virtual hardware|driver coverage|virtual adapters?|sata|ahci|usb|scsi|fat32|e1000|boot coverage)\b/.test(lower)&&!/\b(device counters|device statistics|network device|device report)\b/.test(lower))out=hardware(named.find(w=>w.includes('_')));
    else if (/(probe|active (test|select)|which (tests|jobs) (first|next|to run)|execution budget|test budget|test selection|how much execution|what (tests|jobs) (first|next))/.test(lower) && !/(netprobe|hostprobe|fullprobe)/.test(lower))out=probes();
    else if (/\b(histor(y|ical) prior|earlier (builds|changes)|prior (builds|changes)|reuse|reused|cross.change|change memory)\b/.test(lower))out=reused();
    else if (/(compiler feedback|compiler inputs?|gcc profiles?|inlining budget|profile.guided optim|wide compiler|compiler add|^pgo$)/.test(lower))out=compiler();
    else if ((current.controlApps||/(without (entry |function.entry )?tracing|entry hooks (off|disabled)|no tracing|plainopt)/.test(lower))&&
             /\b(apps|applications|extra jobs|fio|nginx|libaio|aio|io_uring|hackbench|repack|prometheus|exporter|kbuild|netprobe|hostprobe|fullprobe)\b/.test(lower))
      out=controlApplications(lower);
    else if (/\b(fio|nginx|kbuild|libaio|aio|io_uring|hackbench|repack|fsck|keep.alive|application panel|independent applications|additional applications|additional apps|apps|module builds?)\b/.test(lower))
      out=applications(lower,named.find(w=>w.includes('_')&&w!=='io_uring'));
    else if (/(prometheus|exporter|netprobe|hostprobe|fullprobe)/.test(lower))
      out=named.length || /(coverage|trace|call|reach|exercise|function|additional|files)/.test(lower)?exporterTrace(named.find(w=>w.includes('_'))):exporter();
    else if (/(binary changes|changed functions|compiled changes|binary diff|compiled (kernel|code)|automatic features|size changes)/.test(lower))out=differences();
    else if (index.has(q) || named.length) {
      const sym=index.has(q)?q:named.sort((a,b)=>b.length-a.length)[0];
      const rows=index.get(sym);
      if(rows.length===1) out=compare?history(rows[0],multi):n?focused(rows[0],n):sourceAnswer(rows[0]);
      else out={kind:'matches',title:'Multiple entries for '+sym,
        text:['Choose a compiled location. A shared name alone cannot identify one function.'],
        rows:rows.slice(0,16).map(r=>({label:r[1]||r[0],value:r[1]?'line '+r[2]:'unmapped',source:r}))};
    } else if(/\b(diff|patch|edits)\b/.test(lower)&&current.patch)
      out={...overview(),kind:'patch',patch:current.patch};
    else if (follow && previous.source && !(prediction && n) && !tokens.some(t=>t.includes('_')))
      out=compare?history(previous.source,multi):n?focused(previous.source,n):sourceAnswer(previous.source);
    else if (n && !/^(coverage|learning|kunit|modules)\b/.test(lower))
      out=compare && multi ? jobHistory(n) : prediction ? explain(n) : workload(n);
    else if (follow && previous.id && job[previous.id] && !tokens.some(t=>t.includes('_')))
      out=prediction?explain(previous.id):compare?jobHistory(previous.id):workload(previous.id);
    else if (follow && previous.path && !tokens.some(t=>t.includes('_'))) out=fileAnswer(previous.path);
    else if(/(learn|model|held.out|forecast|prediction|accuracy|error|evidence shar|donor)/.test(lower))out=learning();
    else if (/\bmodules?\b|\.ko\b/.test(lower)) out=moduleEvidence();
    else if (/(coverage|covered|kunit|tested|exercise|reach|trace|how much|subsystems?)/.test(lower))out=evidence();
    else if (/(slow|worse|regress|cost more|higher|increas)/.test(lower)) out=results(true);
    else if (/(help|improv|fast|reduction|best|less|benefit)/.test(lower))out=results(false);
    else if (/(changed|changes|summary|overview|version|what ran|built|baseline|build|compare|revisions?|what did|linux kernel)/.test(lower))
      out=overview();
    else if (previous && /^(and )?(it|that|this|why|which jobs)/.test(lower)) out=previous;
    else {
      const query=tokens.find(t=>t.includes('_'))||q;
      const found=rank(query);
      const prior=data.symbols.find(r=>r[0]===query && !(includesBuild(r[6],current.bit)) && r[1]);
      if(prior){
        const others=data.ids.filter(key=>includesBuild(prior[6],builds[key].bit));
        const inlined=current.spec.inlined?.includes(query) || (query==='smaps_page_accumulate' && current.changed.includes('fs/proc/task_mmu.c')) ||
          (query==='next_uptodate_folio' && current.changed.includes('mm/filemap.c'));
        out={kind:'missing',title:query,text:[inlined?
          'This build inlined the helper. Its logic is present in the caller and a standalone record is absent.':
          'No standalone record in this build. Other registered builds contain that symbol.'],
          path:sourceId(prior[1])?prior[1]:null,rows:others.map(key=>({label:builds[key].title,value:prior[1],build:key}))};
      }else if (found.length===1 && found[0].row) out=sourceAnswer(found[0].row);
      else out={kind:'matches',title:found.length?'Source matches':'No measured answer',
        text:[found.length?'Choose a symbol or file.':'Try a function, source path, workload name, or a question about changes, regressions or predictions. Only registered Linux builds have evidence here.'],
        rows:found.map(x=>({label:x.row?.[0]||x.path,value:x.row?.[1]||'file',source:x.row,path:x.path}))};
    }
    if(out.path) {
      const ref=q.match(/(?::(?:L)?|#L|\bline\s+)([1-9][0-9]{0,7})\b/i);
      if(ref)out.line=Number(ref[1]);
    }
    out.build=current.id;
    previous=out;
    return out;
  }
  select(data.default);
  return {data,job,fmt,delta,pp,title,select,identify,identifySet,identifyAnswer,commonSources,compareSources,rank,sourceId,releasePath,occurrences:observed,
          includesBuild,graph,readers,setting,dependencies,configAnswer,objectAnswer,guess,pathLearning,pathHistory,lineHistory,lineChoice,lineSummary,sourceRanking,reviewOrder,compilerProbes,firstSeen,errorBands,coverageFor,moduleDetails,compressedRam,replayBudget,refreshEvidence,componentEvidence,
          hits,hot,byFile,location,answer,workload,overview,evidence,learning,differences,exporter,applications,reused,compiler,probes,hardware,resume,sourceAnswer,fileAnswer,fileJobs,footprint,
          get b(){return current},get paths(){return paths},get symbols(){return table}};
});
