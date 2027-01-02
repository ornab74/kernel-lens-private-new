'use strict';
const byId = x=>document.getElementById(x);
const DB=JSON.parse(byId('dataset').textContent);
const num=n=>n.toLocaleString('en-US');
const safe=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const svg=id=>`<svg class="ico" aria-hidden="true"><use href="#i-${id}"/></svg>`;
const title=x=>DB.titles[x][0], category=x=>DB.titles[x][1];
const toText=bytes=>new TextDecoder('utf-8',{ignoreBOM:true}).decode(bytes);
const encode=str=>new TextEncoder().encode(str);
const ms=ns=>ns<1e6?(ns/1e3).toFixed(1)+' μs':ns<1e9?(ns/1e6).toFixed(2)+' ms':ns<60e9?(ns/1e9).toFixed(2)+' s':(ns/60e9).toFixed(1)+' min';
const bytes=x=>num(x)+' B';
const mode={assistant:'Coding assistant',original:'Local model',autonomous:'Local model',paraphrase:'Rephrased prompt',interactive:'Interactive model',search:'Edited model'};
const author=a=>a.source==='dialect'?'Translated loop':a.source==='search'?'Edited · '+a.policies.join(' + ')+(a.original.endsWith('-again')?' · rephrased':''):
  a.source==='interactive'?(a.method==='model'?'Local model':'Local model · '+a.method):mode[a.source];
const groups={original:'Original requests',paraphrase:'Rephrasings',negative:'Clarify or decline',autonomous:'Additional requests',interactive:'Interactive requests'};
const tabs={try:'Try input',model:'Model answer',bytes:'Machine code',source:'Recovered C',measure:'Measurements'};
const state={app:null,screen:'try',source:'readable',ticket:0,ready:false,program:null};
let toast;
function notify(text){
  const box=byId('notice');
  clearTimeout(toast);box.textContent=text;box.classList.add('show');
  toast=setTimeout(()=>box.classList.remove('show'),2600);
}
async function copy(text){
  try {await navigator.clipboard.writeText(text);notify('Copied');}
  catch {dialog('Copy text',`<pre class="shell">${safe(text)}</pre>`);}
}
function download(name,data,type='application/octet-stream'){
  if(!state.ready)return;
  const address=URL.createObjectURL(new Blob([data],{type}));
  const anchor=document.createElement('a');
  anchor.href=address;anchor.download=name;document.body.appendChild(anchor);anchor.click();anchor.remove();
  setTimeout(()=>URL.revokeObjectURL(address),15000);
}
function dialog(title,body){
  byId('modal-content').innerHTML=`<h2 id="dialog-title">${safe(title)}</h2>`+body;
  if(!byId('modal').open) byId('modal').showModal();
}
function ownPrompt(){
  const cmd=`python3 -B model.py fetch "$HOME/.cache/proof-model"
python3 -B model.py serve "$HOME/.cache/proof-model"`;
  const ask=`python3 -B proof.py ask \\
  'Read space-separated integers and print the sum of the positive ones with a newline.' \\
  my-program --socket "$HOME/.cache/proof-model/proof.sock" \\
  --attempts 3 --case input expected`;
  dialog('Create a program from your own prompt',`
  <p>This offline file rebuilds saved answers. New text requests use the local 9B model on Linux x86-64. The browser never uploads your data.</p>
  <h3>1. Start the model</h3><p>From <code>binary-first/natural</code> use Python 3.12 and a private model directory. The first command downloads about 5.3 GiB.</p>
  <pre class="shell">${safe(cmd)}</pre>
  <h3>2. Check an example</h3>
  <p>In another terminal in the same directory, supply two previously unused filenames for test data. Give a new output directory for each run.</p>
  <pre class="shell">printf '5 -2 7\\n' &gt; input
printf '12\\n' &gt; expected
${safe(ask)}</pre>
  <p>Accepts bounded standard input and output. No GUI, file access or network operations. Include an input format, output format and important edge cases. Check the generated program with independent examples before use.</p>
  <p class="note">For complete installation and additional instructions see the README in the distribution.</p>`);
}
function drawer(open){
  byId('drawer').classList.toggle('open',open);
  byId('mobile').setAttribute('aria-expanded',String(open));
  if(open)byId('search').focus();
}
function setView(report){
  document.body.classList.toggle('report',report);
  byId('programs').classList.toggle('active',!report);byId('results').classList.toggle('active',report);
  byId('content').scrollTop=0;
  drawer(false);
}
function library(){
  const q=byId('search').value.trim().toLowerCase();
  const all=Object.keys(DB.titles), sections=['Interactive','Data tools','Linux & logs','Media','Text','Algorithms'];
  byId('app-count').textContent=all.length;
  let html='',i=0;
  for(const c of sections){
    let rows='';
    for(const id of all.filter(id=>category(id)===c)) {
      const terms=[title(id),c,id,...DB.apps.filter(a=>a.target===id).map(x=>x.prompt)].join(' ').toLowerCase();
      i++; if(!terms.includes(q))continue;
      rows+=`<button data-app="${id}" class="${id===state.app.target?'active':''}"><span class="step-no">${String(i).padStart(2,'0')}</span>${safe(title(id))}</button>`;
    }
    if(rows) html+=`<div class="section">${c}</div>`+rows;
  }
  byId('library').innerHTML=html||'<p class="hint">No saved programs match this search.</p>';
  for(const btn of document.querySelectorAll('[data-app]'))btn.onclick=()=>choose(DB.apps.find(x=>x.target===btn.dataset.app));
}
function showsources(a){
  const alternatives=DB.apps.filter(x=>x.target===a.target);
  return alternatives.length===1?`<span class="badge">${safe(author(a))}</span>`:
    `<label class="variant">Program by <select aria-label="Program version" id="variant">${alternatives.map(x=>`<option value="${x.key}" ${x===a?'selected':''}>${safe(author(x))}</option>`).join('')}</select></label>`;
}
function banner(a,p){
  const slices=[
    ['Header & data',512+p.literals,'#91bbca'],
    ['Program',p.text-p.stub,'#b7f69c'],
    ['Shared code',p.service+p.stub,'#4dcbb4'],
    ['Alignment',p.image.length-p.text-p.service-512-p.literals,'#598078']
  ];
  return `<section class="hero">
    <div class="between hero-main"><div><div class="sub">Linux executable · x86-64</div>
      <div class="large">${num(p.image.length)} <span>bytes</span></div></div>
      <div class="actions"><button class="ghost" id="c-download" disabled>${svg('code')}Download C</button>
      <button class="lime" id="download" disabled>${svg('download')}Download ELF</button></div>
    </div>
    <div class="barcode" aria-hidden="true">${slices.map(q=>`<div style="--swatch:${q[2]};flex:${q[1]}"></div>`).join('')}</div>
    <div class="legend">${slices.map(([k,n,h])=>`<span><i style="--swatch:${h}"></i>${k}<strong>${num(n)} B</strong></span>`).join('')}</div>
    <div class="between hero-foot"><span class="status" id="verify" role="status">Verifying generated bytes…</span>
    <button id="sha" class="sha" title="Copy full SHA-256">SHA-256 ${a.sha.slice(0,12)}…${a.sha.slice(-6)} ${svg('copy')}</button></div>
  </section>`;
}
async function choose(a){
  if(!a)return;
  const current=++state.ticket;
  setView(false);state.ready=false;state.app=a;
  library();
  const main=byId('main');
  try{
    const packed=ProofBytes.from64(a.plan), p=ProofBytes.assemble(DB.spec,packed);
    state.program=p;
    const wording=({routesum:'Spanish',footprint:'French',linediff:'German',bootgap:'Chinese',meter:'Spanish',median:'French'}[a.target]||'English');
    main.innerHTML=`<div class="eyebrow">${category(a.target)} &nbsp; / &nbsp; ${wording} request</div>
      <div class="between title"><h1>${safe(title(a.target))}</h1><div class="tagbar">${showsources(a)}</div></div>
      <div class="request"><p id="request" class="fold">${safe(a.prompt)}</p><button id="expand" aria-expanded="false" class="link">Full request</button></div>
      ${banner(a,p)}
      <div class="tabs" aria-label="Program details">${Object.entries(tabs).map(([k,name])=>`<button data-tab="${k}">${name}</button>`).join('')}</div>
      <section id="pane"></section>`;
    const text=byId('request'), expand=byId('expand');
    expand.hidden=text.scrollHeight<=text.clientHeight+1;
    expand.onclick=()=>{
      const small=text.classList.toggle('fold');
      expand.setAttribute('aria-expanded',String(!small));expand.textContent=small?'Full request':'Show less';
    };
    if(byId('variant'))byId('variant').onchange=e=>choose(DB.apps.find(x=>x.key===e.target.value));
    byId('sha').onclick=()=>copy(a.sha);
    for(const b of document.querySelectorAll('[data-tab]'))b.onclick=()=>changeTab(b.dataset.tab);
    changeTab(state.screen);
    const [native,readable,plain,plan]=await Promise.all([ProofBytes.hash(p.image),ProofBytes.hash(encode(source(a,'readable'))),ProofBytes.hash(encode(source(a,'recovered'))),ProofBytes.hash(packed)]);
    if(current!==state.ticket)return;
    if(native!==a.sha||readable!==a.files.readable.sha||plain!==a.files.recovered.sha||plan!==a.plan_sha||p.live!==!!a.live)throw Error('A file differs from the archived evidence.');
    state.ready=true;
    byId('verify').textContent='ELF rebuilt locally · SHA-256 matched';
    byId('download').disabled=false;byId('c-download').disabled=false;
    byId('download').onclick=()=>download(a.name,p.image);
    byId('c-download').onclick=()=>download(a.name+'-readable.c',source(a,'readable'),'text/plain');
    if(byId('source-file'))byId('source-file').disabled=false;
    if(byId('plan-file'))byId('plan-file').disabled=false;
  }catch(e){
    if(current!==state.ticket)return;
    main.innerHTML=`<h1>Verification stopped</h1><p class="hint">${safe(e.message)} Use a recent browser with Web Crypto enabled. No files are available for download.</p>`;
  }
}
function source(a,kind){return DB.cPrefix[a.live?'live':'batch']+a.files[kind].text;}
function changeTab(which){
  state.screen=which;
  for(const b of document.querySelectorAll('[data-tab]')){b.classList.toggle('active',b.dataset.tab===which);b.setAttribute('aria-pressed',String(b.dataset.tab===which));}
  const f={try:inputPane,model:answerPane,bytes:bytePane,source:sourcePane,measure:timingPane}[which];
  f(byId('pane'),state.app,state.program);
}
function inputPane(pane,a,p){
  const binary=a.target==='grayturn'||a.target==='blur'||a.target==='runs';
  pane.innerHTML=`<div class="pane">
    <div class="panel-head between"><h3>${a.live?'Command session':'Input simulator'}</h3><div class="actions">
      <select id="example" aria-label="Input example"><option value="0">Example 1</option><option value="1">Example 2</option></select>
      <button id="simulate" class="solid">${svg('play')}Run preview</button>
    </div></div>
    <div class="inputs"><div class="stream"><div class="between"><label for="stdin" class="code-head">Input${binary?' · Hex':''}</label>
      <button class="plain" id="reset">Reset</button></div>
      <textarea id="stdin" rows="6" spellcheck="false" autocomplete="off"></textarea></div>
    <div class="stream"><div class="between"><span class="code-head">Output${a.target==='blur'||a.target==='grayturn'?' · Hex':''}</span>
      <button class="plain" id="copy-output" aria-label="Copy output">${svg('copy')}</button></div>
      <pre id="stdout" aria-live="polite"></pre></div></div>
    ${a.live?`<form id="send-command" class="command"><button type="button" class="plain" id="empty">Clear session</button>
      <input id="command" aria-label="Next command" maxlength="4096" type="text" autocomplete="off" spellcheck="false" required>
      <button type="submit" class="solid">Send</button></form>`:''}
    <div id="preview-result" class="test-result" role="status"></div>
    </div>
    <p class="hint">${a.live?'Send a command to extend the session, or clear it to start over. The browser replays the commands from the beginning and stops at the next read.':'The preview interprets the saved actions in this browser.'} It never executes the ELF. Linux checks used <b>${num(a.cases)} ${a.live?'sessions':'inputs'}</b> and both C versions with GCC and TinyCC.</p>
    <button id="linux" class="link">How to run on Linux ${svg('arrow')}</button>`;
  const input=byId('stdin'), out=byId('stdout'), picker=byId('example'), note=byId('preview-result');
  const format=(buf,hex)=>hex?Array.from(buf,ProofBytes.hex).join(' '):toText(buf);
  let edited=false;
  const original=()=>ProofBytes.from64(a.sample[Number(picker.value)][0]);
  function run(){
    try {
      let data;
      if(!edited)data=original();
      else if(binary) {
        const cleaned=input.value.replace(/\s/g,'');
        if(!/^(?:[a-fA-F0-9]{2})*$/.test(cleaned))throw Error('Enter pairs of hexadecimal digits for each byte.');
        data=Uint8Array.from(cleaned.match(/../g)||[],s=>parseInt(s,16));
      }else data=encode(input.value);
      if(a.live && edited && data.length && data.at(-1)!==10)data=encode(input.value+'\n');
      const result=ProofPreview.run(p,data,!!a.live);
      out.textContent=format(result.data,a.target==='grayturn'||a.target==='blur');out.classList.remove('err');
      const check=ProofBytes.from64(a.sample[Number(picker.value)][1]);
      const same=check.length===result.data.length&&check.every((x,i)=>result.data[i]===x);
      const status=!edited?(same?`<b>${svg('check')}Matches reference</b>`:'<span class="fail-text">Reference mismatch</span>'):'Custom input · no reference';
      note.innerHTML=`${status} <span>·</span> ${num(result.steps)} actions <span>·</span> ${num(result.data.length)} output bytes`;
      if(!edited&&!binary&&data.includes(13))note.append(' · Saved CR bytes preserved');
      if(a.live)note.append(result.waiting?' · Waiting for input':' · Program exited');
    }catch(e){out.classList.add('err');out.textContent=e.message;note.textContent='Preview stopped';}
  }
  const load=()=>{edited=false;input.value=format(original(),binary);run();};
  input.oninput=()=>{edited=true;note.textContent='Input changed. Run the preview to refresh the output.';out.textContent='';};
  picker.onchange=load;byId('reset').onclick=load;byId('simulate').onclick=run;
  if(a.live){
    const field=byId('command');
    field.placeholder='Try '+toText(original()).split(/\r?\n/)[0];
    byId('empty').onclick=()=>{edited=true;field.value='';input.value='';run();field.focus();};
    byId('send-command').onsubmit=e=>{
      e.preventDefault();
      const prefix=input.value&& !input.value.endsWith('\n')?input.value+'\n':input.value;
      const next=prefix+field.value+'\n';
      if(encode(next).length>16384){notify('Clear the session to start again.');return;}
      edited=true;input.value=next;field.value='';run();field.focus();
      input.scrollTop=input.scrollHeight;out.scrollTop=out.scrollHeight;
    };
  }
  byId('copy-output').onclick=()=>copy(out.textContent);
  byId('linux').onclick=()=>dialog('Run the verified file on Linux',`<p>Save the ELF and verify its SHA-256 against the trusted repository copy. Use x86-64 Linux, an unprivileged account, and a new directory. ${a.live?'Run ./'+a.name+' in a terminal to type commands one at a time. Use Ctrl+D on an empty line to exit.':'The file reads stdin through EOF.'}</p>
   <pre class="shell">sha256sum ${a.name}
# ${a.sha}
chmod 700 ${a.name}
./${a.name} &lt; input &gt; output</pre><p>The C download contains the recovered program and its support functions. Rebuild with GCC to compare.</p>
   <pre class="shell">gcc -std=c11 -O2 ${a.name}-readable.c -o rebuilt
./rebuilt &lt; input | cmp - output</pre>`);
  load();
}

function codeBox(text, language){
  const spans = line=>{
    const pattern=/(\/\*.*?\*\/|\/\/.*$)|("(?:[^"\\]|\\.)*"|(?<!\w)\d+[uUL]*\b)|\b(while|for|if|else|break|continue|return|static|const|void|goto|unsigned|long|int|true|false|I|U8|U32|U64|END|PROGRAM|stop|jump|print|emit|put|nl)\b/g;
    let index=0, out='';
    for(const m of line.matchAll(pattern)){
      out+=safe(line.slice(index,m.index))+`<span class="${m[1]?'cm':m[2]?'lit':'kw'}">${safe(m[0])}</span>`;
      index=m.index+m[0].length;
    }
    return out+safe(line.slice(index));
  };
  return `<pre class="source" aria-label="${language}">${text.trimEnd().split('\n').map(l=>`<span class="line">${spans(l)}</span>`).join('')}</pre>`;
}
function answerPane(pane,a,p){
  pane.innerHTML=`<div class="pane"><div class="panel-head between">
    <div><h3>${safe(author(a))}</h3><p class="caption">${num(p.actions.length)} normalized actions · ${num(ProofBytes.from64(a.plan).length)} B typed plan</p></div>
    <div class="actions"><button class="outline" id="copy-answer">${svg('copy')}Copy</button><button class="outline" id="plan-file" ${state.ready?'':'disabled'}>${svg('download')}Plan</button></div>
    </div>${codeBox(a.answer,'Program answer')}</div>
    <p class="hint">${a.source==='assistant'?'The coding assistant chose these operations in a separate track. This does not count as an autonomous success.':a.source==='dialect'?'An optional translator converted inclusive loops from the first model answer. This was a selected development example.':a.source==='search'||(a.live&&a.method!=='model')?'Local search modified a response using only the two visible examples. See Model results for the original answers.':'This is the unedited answer that passed the full Linux suite. All earlier attempts remain in Model results.'} The binary model predicts byte intervals from the typed actions. Use ${a.live?'live/emit':'portable/emit'} with this plan.</p>`;
  byId('copy-answer').onclick=()=>copy(a.answer);
  byId('plan-file').onclick=()=>download(a.name+(a.live?'.liv':'.act'),ProofBytes.from64(a.plan));
}
function bytePane(pane,a,p){
  const word=x=>x.toString(16).padStart(6,'0');
  const body=p.actions.map((step,i)=>`<tr id="row-${i}">
    <td class="mono">L${i}</td><td class="mono">${word(step.address)}</td>
    <td class="mono">${safe([step.op,...step.args].join(' '))} ${step.label===null?'':`<button class="link" data-target="${step.label}" aria-label="Jump to L${step.label}">↗</button>`}</td>
    <td class="raw">${step.bytes.map(ProofBytes.hex).join(' ')}</td></tr>`).join('');
  pane.innerHTML=`<div class="pane"><div class="panel-head between"><h3>Native instructions</h3>
    <span class="note">${num(p.actions.length)} actions · ${num(p.text-p.stub)} predicted bytes</span></div>
    <div class="scroll"><table><thead><tr><th>ID</th><th>Address</th><th>Action</th><th>x86-64 bytes</th></tr></thead>
    <tbody>${body}</tbody></table></div></div>
    <p class="hint">Relative virtual addresses in hexadecimal. The fixed ${p.stub}-byte startup is omitted. The CPU uses native jumps and calls. Click a branch arrow to inspect its destination.</p>`;
  for(const el of pane.querySelectorAll('[data-target]'))el.onclick=()=>{
    pane.querySelectorAll('tr.selected').forEach(row=>row.classList.remove('selected'));
    const dest=byId('row-'+el.dataset.target);dest.classList.add('selected');dest.scrollIntoView({block:'center'});
  };
}
function sourcePane(pane,a){
  let whole=false;
  function render(){
    const kind=state.source, text=source(a,kind);
    const body=whole?text:'int main(void)'+text.split('int main(void)').at(-1);
    pane.innerHTML=`<div class="pane"><div class="panel-head between">
      <select id="source-mode" aria-label="Recovered C form"><option value="readable">Structured C</option><option value="recovered">Labelled C</option></select>
      <div class="actions"><button class="plain" id="whole">${whole?'Show main only':'Show full file'}</button>
      <button class="outline" id="source-file" ${state.ready?'':'disabled'}>${svg('download')}C file</button></div>
      </div>${codeBox(body,'Recovered C')}</div>
      <p class="hint">The download always includes the support library. Both forms were recovered from the ELF with the known ABI and built with GCC and TinyCC. Names in structured C are inferred from local uses.</p>`;
    byId('source-mode').value=kind;
    byId('source-mode').onchange=e=>{state.source=e.target.value;render();};
    byId('whole').onclick=()=>{whole=!whole;render();};
    byId('source-file').onclick=()=>download(a.name+'-'+kind+'.c',text,'text/plain');
  }
  render();
}
const stat=(label,value,caption='')=>`<div class="surface"><div class="sub">${label}</div><h2>${value}</h2>${caption?`<p class="caption">${caption}</p>`:''}</div>`;
function timingPane(pane,a){
  const n=a.time?.median_ns;
  const metrics=DB.results.find(q=>q.name===a.name&&q.track===a.source);
  const cost=a.model_ns??metrics?.attempts.reduce((s,r)=>s+r.ns,0);
  let html=`<div class="paired">
    ${stat(a.live?'Command sessions':'Native checks',a.cases+' / '+a.cases,'Exact bytes and successful exit')}
    ${stat('C comparisons',num(a.cases*4),'Two C forms × two compilers')}
    ${stat('Workload',bytes(a.workload.size),'Input to each execution')}
    </div>`;
  if(n){
    const phase=[['Direct x86-64',n.run_direct],['Recovered C · GCC',n.run_gcc],['Recovered C · TinyCC',n.run_tcc]];
    const max=Math.max(...phase.map(q=>q[1]));
    html+=`<div class="pane"><div class="panel-head between"><h3>Running the application</h3><span class="note">Median of 24 runs · Lower is faster</span></div>
      <div class="scroll"><table><tbody>${phase.map(([s,v])=>`<tr><td>${s}</td><td style="width:50%"><div class="progress"><div style="width:${100*v/max}%"></div></div></td><td class="num mono">${ms(v)}</td></tr>`).join('')}</tbody></table></div></div>`;
    const ratio=a.time.ratios.native_over_gcc;
    html+=`<p class="hint">The median paired native/GCC elapsed-time ratio was <b>${ratio.estimate.toFixed(3)}×</b> (95% bootstrap interval ${ratio.low.toFixed(3)} to ${ratio.high.toFixed(3)}). Values below one favor the direct image. Both process launch and I/O are included.</p>`;
    if(a.live){
      const stats=[['First reply','first'],['Typical reply · p50','p50'],['p95','p95'],['p99','p99']];
      html+=`<div class="pane"><div class="panel-head"><h3>Response latency with stdin open</h3></div>
        <div class="scroll"><table><thead><tr><th>Reply</th><th>Direct</th><th>GCC</th><th>TinyCC</th></tr></thead><tbody>
        ${stats.map(([s,k])=>`<tr><td>${s}</td>${['direct','gcc','tcc'].map(t=>`<td class="mono">${ms(n[k+'_'+t])}</td>`).join('')}</tr>`).join('')}
        </tbody></table></div></div>
        <p class="hint">Medians across 24 sessions of ${num(a.workload.commands)} commands each. The percentiles exclude the first reply. These times include both ends of the pipe and scheduler delays.</p>`;
    }
    const timings=[[a.calls?'Local language model · '+a.calls+' call(s)':'Local language model, all attempts',cost],['Parse answer',n.parse],['Predict code bytes',n.predict],['Write and check ELF from answer',n.write_direct],
      ['Decode ELF',n.decode],['Recover C from ELF',n.recover],['Rebuild C with GCC',n.build_gcc],['Rebuild C with TinyCC',n.build_tcc]];
    if(a.search_ns) timings.splice(1,0,['Time searching edits · '+a.policies[0]+' policy',a.search_ns]);
    html+=`<div class="pane"><div class="panel-head"><h3>Program creation and recovery</h3></div>
      <div class="scroll"><table><tbody>${timings.map(([s,v])=>`<tr><td>${s}</td><td class="num mono">${v?ms(v):'Assistant track'}</td></tr>`).join('')}</tbody></table></div></div>
      <p class="hint">Model and search costs use the recorded attempts. ${a.source==='search'?'The model call time is the sum for the '+a.policies[0]+' policy. ':''}Other durations are medians on one pinned CPU. Several measurements overlap. The writer reuses a prebuilt support library while C rebuilds include the library.</p>`;
  }else html+='<p class="hint">Development preview. The timing panel appears after measurement.</p>';
  pane.innerHTML=html;
}
function detail(row){
  const attempts=row.attempts.map((r,i)=>{
    const observed=r.message?`<p class="note">${safe(r.message)}</p>`:r.failure?`<p class="note">First failed case · ${safe(r.failure)}</p>`:'';
    const count=r.assigned?` · ${r.passed}/${r.assigned} tests`:'';
    return `<h3>Attempt ${i+1} · ${r.solved?'Passed':r.decision}${count} · ${ms(r.ns)}</h3>${observed}<pre class="shell">${safe(r.answer||'(empty answer)')}</pre>`;
  }).join('');
  const programs=DB.apps.filter(x=>(x.name===row.name&&x.source===row.track)||(x.original&&x.original===row.name));
  let policies='';
  if(row.edits) policies='<h3>Automatic edits</h3>'+['early','late'].map(k=>{
    const p=row.edits[k];
    const verdict=p.solved?'passed':p.overfit?'failed withheld tests':'no match';
    return `<p>${k==='early'?'Before retrying':'After retries'} · ${p.calls} model call(s) · ${safe(p.method)} · ${verdict}</p>`;
  }).join('');
  if(row.selected) policies=`<h3>Selected program</h3><p>${safe(row.selected.method)} · ${row.selected.passed}/${row.selected.assigned} sessions</p>`;
  if(row.translation) policies+=`<h3>Loop translation</h3><p>${row.translation.passed}/${row.translation.assigned} tests on a separate development example using the first response.</p>`;
  dialog(row.track==='negative'?row.target:title(row.target),`<p>${safe(row.request)}</p>
    <div class="actions">${programs.map((p,i)=>`<button data-program="${i}" class="solid">Open · ${safe(author(p))}</button>`).join('')}</div>${policies}${attempts}`);
  for(const link of byId('modal').querySelectorAll('[data-program]')) link.onclick=()=>{
    byId('modal').close();state.screen='try';choose(programs[Number(link.dataset.program)]);
  };
}
function checks(){
  ++state.ticket;setView(true);
  let text=`<div class="eyebrow">Autonomous study</div><h1>Model results</h1>
     <p class="hint">The tables score the local 9B model's unedited replies. Only two examples could trigger feedback. Success required all assigned cases, including withheld inputs. Open a request to see its answers and any automatic edits. Programs written by the coding assistant are excluded.</p>`;
  if(DB.demo)text+='<div class="surface">Development preview. The autonomous study is still running.</div>';
  for(const [key,label] of Object.entries(groups)){
    const rows=DB.results.filter(q=>q.track===key);
    if(!rows.length)continue;
    const first=rows.filter(r=>r.attempts[0].solved).length;
    const final=rows.filter(r=>r.attempts.at(-1).solved).length;
    const valid=rows.filter(r=>r.attempts.at(-1).assigned&&r.attempts.at(-1).decision==='MATCH'&&!r.attempts.at(-1).solved).length;
    const edit=key==='negative'?'':key==='interactive'?` ${rows.filter(r=>r.selected.solved).length} passed with edit selection.`:
      ` Passed with automatic edits · ${rows.filter(r=>r.edits.early.solved).length} before retrying, ${rows.filter(r=>r.edits.late.solved).length} after retries.`;
    text+=`<div class="between subheading"><h2>${label}</h2><span class="badge">${final} of ${rows.length} passed unedited</span></div>
       <p class="caption">${first} passed on the first response.${key==='negative'?' Exact decision required. No execution.':` ${valid} passed the examples but failed another test.`}${edit}</p>
       <div class="pane summary"><div class="scroll"><table><thead><tr><th>Request</th><th>First</th><th>Last raw</th><th class="num">Answers</th><th class="num">Model time</th></tr></thead><tbody>`;
    const cell=q=>`<span class="badge ${q.solved?'':'warn'}">${q.solved?'Passed':q.decision==='MATCH'?'Hidden failure':q.decision.toLowerCase()}</span>`;
    for(const r of rows){
      text+=`<tr><td><button class="link" data-observation="${DB.results.indexOf(r)}">${safe(r.track==='negative'?r.name:title(r.target))} ${svg('arrow')}</button></td>
        <td>${cell(r.attempts[0])}</td><td>${cell(r.attempts.at(-1))}</td><td class="num">${r.attempts.length}</td><td class="num">${ms(r.attempts.reduce((s,a)=>s+a.ns,0))}</td></tr>`;
    }
    text+='</tbody></table></div></div>';
  }
  text+='<p class="hint">The prompts were written for this project. A small, single-host panel cannot measure performance for arbitrary software. Model times overlap because the server processed concurrent requests.</p>';
  byId('main').innerHTML=text;
  for(const e of document.querySelectorAll('[data-observation]'))e.onclick=()=>detail(DB.results[Number(e.dataset.observation)]);
}
byId('programs').onclick=()=>choose(state.app);
byId('results').onclick=checks;
byId('close').onclick=()=>byId('modal').close();
byId('try').onclick=ownPrompt;
byId('try').setAttribute('aria-label','Use a new prompt');
byId('search').oninput=library;
byId('mobile').onclick=()=>drawer(!byId('drawer').classList.contains('open'));
byId('close-drawer').onclick=()=>{drawer(false);byId('mobile').focus();};
window.addEventListener('resize',()=>{
  const text=byId('request');
  if(text?.classList.contains('fold'))byId('expand').hidden=text.scrollHeight<=text.clientHeight+1;
  if(window.innerWidth>875)drawer(false);
});
document.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&byId('drawer').classList.contains('open'))byId('close-drawer').click();
});
document.addEventListener('pointerdown',event=>{
  if(!event.target.closest('aside')&&!event.target.closest('#mobile'))drawer(false);
});
const selected=DB.apps.find(a=>a.key===location.hash.slice(1))||DB.apps.find(a=>a.target==='transact')||DB.apps[0];
choose(selected);
