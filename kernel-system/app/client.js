// SPDX-License-Identifier: GPL-2.0-only
(async () => {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const decode = raw => new TextDecoder().decode(raw);
  async function inflate(s) {
    if(!window.DecompressionStream) throw new Error('Requires a browser with gzip decompression. The Node command line is included as well.');
    let bin;
    if(Uint8Array.fromBase64)bin=Uint8Array.fromBase64(s);
    else{const raw=atob(s);bin=new Uint8Array(raw.length);for(let i=0;i<raw.length;i++)bin[i]=raw.charCodeAt(i)}
    return new Uint8Array(await new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
  }
  async function sha(raw){
    if(!crypto.subtle)throw new Error('This browser requires a secure context for file hashing. Open the saved HTML locally in a current browser.');
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),n=>n.toString(16).padStart(2,'0')).join('');
  }
  const data=JSON.parse(decode(await inflate($('data').textContent)));
  if(data.compact)document.querySelector('.brand small').textContent='LINUX · COMPACT';
  const app=KernelLens(data);
  const {job,fmt,delta,title}=app;
  $('platforms').textContent=[...new Set(data.ids.map(k=>({x86_64:'x86-64',arm64:'Arm64',riscv64:'RISC-V'})[data.builds[k].arch]||'x86-64'))].join(' · ');
  let tab='overview', currentJob='netstat', currentGroup='all', sort='gain', codePath='', currentLine=0, diff=false, epoch=0;
  let sources, lines, code, selectedKey, displayAll=false, pendingRows=[], releaseArchive, lineSet=1;
  function notify(message, warning=false) {
    $('alert').hidden=!message;
    $('alert').dataset.warn=String(warning);
    $('alert').textContent=message;
  }
  const signed = n => Math.abs(n)<.005?'≈ 0%':(n>0?'−':'+')+Math.abs(n).toFixed(2)+'%';
  const color = n => Math.abs(n)<.005?'gray':n>0?'good':'down';
  const human = n=> n>=1e6?(n/1e6).toFixed(2)+'M':n>=1e3?(n/1e3).toFixed(1)+'k':fmt(n);
  const amount = n=>`<span class="${color(n)}">${signed(n)}</span>`;
  const stat = (v,label,cls='')=>`<div class="stat ${cls}"><strong>${v}</strong><small>${esc(label)}</small></div>`;
  const panel = (label,body)=>`<div class="panel"><div class="kicker">${esc(label)}</div>${body}</div>`;
  const button = (label,type,value,cls='')=>`<button class="${cls}" data-${type}="${esc(value)}">${esc(label)}</button>`;
  const block = (label,value,type,key)=>type?
    `<button class="linkrow" data-${type}="${esc(key)}"><span>${esc(label)}</span><small>${esc(value)}</small></button>`:
    `<div class="linkrow static"><span>${esc(label)}</span><small>${esc(value)}</small></div>`;
  const empty = text=>`<p>${esc(text)}</p>`;
  const option = (v,label,choice)=>`<option value="${esc(v)}" ${v===choice?'selected':''}>${esc(label)}</option>`;
  function updateHeader(){
    const b=app.b;
    $('build').value=b.id;
    $('build').title=b.title+' ('+b.id+')';
    $('identity').innerHTML=`<i class="dot"></i>Linux 6.12.123 · ${b.arch==='arm64'?'Arm64':b.arch==='riscv64'?'RISC-V':'x86-64'} · <span class="mono">${esc(b.image.slice(0,14))}…</span>`;
    $('inspect-body').innerHTML=`<strong>${esc(b.title)} · SHA-256</strong><div class="mono">${b.bootFile||'bzImage'} &nbsp; ${b.image}<br>vmlinux &nbsp;${b.elf}<br>Build ID &nbsp;${b.buildID}<br>.config &nbsp; ${b.config}<br>Ledger &nbsp; &nbsp;${b.ledger}</div>
      <p>${b.arch!=='x86_64'?'Recreated the raw '+(b.arch==='arm64'?'Arm64':'RISC-V')+' boot image from this debug ELF and verified every byte.':'Matched the kernel’s extracted executable text and build ID to the debug ELF.'} The source view uses the release files and the source versions saved with this build.</p>`;
  }
  function choose(key){
    if(!Object.hasOwn(data.builds,key))return;
    app.select(key);
    code=null; currentLine=0; codePath=''; diff=false; displayAll=false;
    updateHeader();
    $('response').hidden=true;
    $('inspect-body').hidden=true;
    notify('');
    render();
  }
  function revisions() {
    return panel('Build history',`<h2>Measured changes</h2>`+data.ids.map(k=>{
      const b=data.builds[k], s=b.stats;
      return `<button class="rev ${b===app.b?'active':''}" data-revision="${k}"><b>${String(b.order).padStart(2,'0')}</b>
        <span>${esc(b.title)}<small>${b.role==='baseline'?'Reference kernel':b.role==='coverage'?'Instrumentation only':b.role==='module'?'One loadable module':b.stats?.paired?'Paired confirmation':b.stats?.gate===false?'Retained for comparison':b.changed.length?esc(b.changed.length+' source file'+(b.changed.length===1?'':'s')):'Compiler experiment'}</small></span>
        <em>${b.role==='baseline'?'Base':s?amount(s.all.change_pp):'—'}</em></button>`;
    }).join('')+`<p class="footnote">Each percentage compares the 35-job panel with its own architecture’s original kernel. Select a build to inspect its evidence.</p>`);
  }
  function chart(entries) {
    const pos=Math.max(.05,...entries.map(x=>x.v)), neg=Math.max(.05,...entries.map(x=>-x.v));
    const scale=Math.max(pos/.82,neg/.16);
    return `<div class="chart">`+entries.map(r=>{
      const width=Math.abs(r.v)*100/scale, start=r.v>0?17:17-width;
      return `<button class="plot" data-${r.type}="${esc(r.key)}"><span>${esc(r.label)}</span>
        <i><b style="left:${start}%;width:${width}%" class="${r.v>=0?'':'neg'}"></b></i>${amount(r.v)}</button>`;
    }).join('')+`</div><div class="legend"><span><i></i>Fewer instructions</span><span><i class="red"></i>More instructions</span></div>`;
  }
  function evidence() {
    const c=app.b.coverage, d=app.b, line=data.builds.coverage?.lineCoverage;
    return panel('Evidence limits',`<h2>What ran</h2>
      <div class="stats plain">${stat(fmt(d.mapped),'Mapped entries') + stat(c?fmt(c.seen_names):'—','Profiled names') + stat(c?fmt(c.mapped_files):'—','Files reached')}</div>
      <p class="footnote">${c?`${fmt(c.unresolved_calls)} calls had ambiguous names. The trace excludes functions outside Linux’s tracing interface.`:d.lineCoverage?'This build supplied aggregate coverage only.':'This build has no separate function profile.'}</p>
      ${line?`<p>Separate x86-64 instrumentation recorded ${fmt(line.hit_lines)} of ${fmt(line.lines)} measurable source lines. This includes collection overhead.</p>`:''}
      <div class="actions">${button('Coverage by subsystem','ask','Show coverage')+(data.tree?button('Release inventory','ask','Show release inventory'):'')+button('Modules','ask','List modules')+(data.ids.some(k=>data.builds[k].storage)?button('Filesystem checks','ask','Show filesystem checks'):'')}</div>`);
  }
  let comparisonPanel='standard',comparisonJob='all',comparisonMetric='kernel',comparisonKey='';
  function compare(){
    const m=data.matched;
    if(!m?.comparisons?.length)return panel('Matched tests','<p>No completed matched groups in this edition.</p>');
    const all=m.comparisons, available=[...new Set(['standard','applications','exporter','postgres','formatters','substitution',...Object.keys(m.panels)])]
      .filter(k=>m.panels[k]&&all.some(d=>d.panel===k));
    if(!available.includes(comparisonPanel))comparisonPanel=available[0];
    const records=all.filter(d=>d.panel===comparisonPanel);
    const first=records[0],chosen=records.find(d=>d.build===(comparisonKey||app.b.id))||
                 records.find(d=>d.build==='tuned')||first;
    const jobs=Object.entries(first.jobs);
    const options=[['all','All '+first.size+' jobs']];
    if(['standard','formatters','substitution'].includes(comparisonPanel))options.push(['non_monitor','Outside reporting · 21'],['train','Training · 25'],['holdout','Held out · 10']);
    options.push(...jobs.map(([n,v])=>[n,v.title]));
    if(!options.some(([n])=>n===comparisonJob))comparisonJob='all';
    const info=d=>comparisonJob==='all'?d.estimates:d.groups[comparisonJob]||d.jobs[comparisonJob];
    const value=d=>info(d)[comparisonMetric];
    const pct=v=>(v<-.0005?'−':v>.0005?'+':'')+Math.abs(v).toFixed(3)+'%';
    const colorOf=v=>Math.abs(v)<.0005?'gray':v<0?'good':'down';
    const captions={stack:'Three edits · x86-64',armstack:'Three edits · Arm64',armplusstack:'Three edits · wider Arm64',rvstack:'Three edits · RISC-V',broadstack:'Three edits · wide x86-64',broadopt:'Edits and compiler · wide x86-64',
                    locality:'Compiler only',tuned:'Edits and compiler',adapted:'Refreshed profiles',plainopt:'Without entry tracing'};
    const rowTitles=d=>captions[d.build]||data.builds[d.build].title;
    const max=Math.max(.01,...records.flatMap(d=>value(d).runs.map(Math.abs)));
    const bound=Math.ceil(max*10)/10, scale=x=>50+49*x/bound;
    const chart=d=>{
      const r=value(d),left=scale(r.low_pct),right=scale(r.high_pct);
      return `<button class="pairline" aria-pressed="${d===chosen}" data-pair="${d.build}">
        <span class="pairname">${esc(rowTitles(d))}<small>${esc(d.build)} / ${esc(d.reference)}</small></span>
        <span class="pairrange" aria-hidden="true"><i style="left:${left}%;width:${right-left}%"></i>
          ${r.runs.map(n=>`<em style="left:${scale(n)}%"></em>`).join('')}
          <strong class="${colorOf(r.cost_pct)}" style="left:${scale(r.cost_pct)}%"></strong></span>
        <span class="paircost ${colorOf(r.cost_pct)}">${pct(r.cost_pct)}<small>${r.lower} / ${d.pairs} lower</small></span>
      </button>`;
    };
    const label=comparisonMetric==='kernel'?'Kernel instructions':'Kernel and userspace';
    const form=panel('Matched comparisons',`<h1>Where did the changes help?</h1>
      <p>Compare each build with its matching original. Negative values mean fewer instructions. Each panel uses fresh guests and counts the same work on both sides.</p>
      <div class="pairfilters">
       <label>Panel<select id="cohort">${available.map(k=>option(k,m.panels[k],comparisonPanel)).join('')}</select></label>
       <label>Workload<select id="pairjob">${options.map(([k,title])=>option(k,title,comparisonJob)).join('')}</select></label>
       <label>Count<select id="pairmetric">${option('kernel','Kernel instructions',comparisonMetric)+option('total','Kernel and userspace',comparisonMetric)}</select></label>
      </div>`);
    const chartPanel=panel('Cost change · '+m.panels[comparisonPanel],`<h2>${esc(label)}</h2>
      <p class="note">Each dot represents a pair. The large circle marks the median. Select a build to see its raw counts.</p>
      <div class="pairchart">
       <div class="pairscale"><span>Build / original</span><div><span>−${bound.toFixed(1)}%</span><span>0</span><span>+${bound.toFixed(1)}%</span></div><span>Median</span></div>
       ${records.map(chart).join('')}
      </div><p class="footnote">The line spans the full range. The central rule marks no change. These are guest instruction counts under QEMU.</p>`);
    const v=value(chosen);
    const detail=panel('Selected comparison',`<div class="line"><h2>${esc(rowTitles(chosen))}</h2><span class="pill">${chosen.pairs} pairs</span></div>
       <p>${esc(options.find(o=>o[0]===comparisonJob)[1])} · ${esc(label)}</p>
       <div class="stats plain">${stat(pct(v.cost_pct),'Median change',colorOf(v.cost_pct))+stat(v.lower+' / '+chosen.pairs,'Pairs lower')}</div>
       <div class="tablebox"><table id="paircounts"><thead><tr><th>Pair</th><th>${esc(chosen.reference)}</th><th>${esc(chosen.build)}</th><th>Cost</th></tr></thead><tbody>
       ${v.runs.map((n,i)=>`<tr><td>${i+1}</td><td>${fmt(v.before[i])}</td><td>${fmt(v.after[i])}</td><td class="${colorOf(n)}">${pct(n)}</td></tr>`).join('')}
       </tbody></table></div>
       <p class="note">Kernel median ${pct(info(chosen).kernel.cost_pct)} · with userspace ${pct(info(chosen).total.cost_pct)}. The group totals come from summing raw job counts inside each pair.</p>
       <div class="actions">${button('Open build','revision',chosen.build)+button('Save comparison','savepair',chosen.build)}</div>`);
    const directions=m.directions.filter(d=>d.panel===comparisonPanel&&d.metric===comparisonMetric);
    const note=panel('Reading the results',`<h2>Across configurations</h2>
       ${directions.map(d=>`<p><strong>${esc(d.title)}</strong> · ${d.lower.length} of ${d.size} jobs had lower median counts on every listed build. ${d.higher.length} had higher counts across those builds. ${d.mixed.length} were mixed or tied.</p><p class="footnote">${esc(d.builds.join(' · '))}</p>`).join('')}
       <p class="note">Directions include very small changes. Compare only within the same architecture and configuration. Results from shared controls are related. The display keeps the panels separate.</p>`);
    return `<div class="stack">${form}<div class="grid pairgrid"><div class="stack">${chartPanel+note}</div><div class="stack">${detail}</div></div></div>`;
  }
  function database(b){
    const s=b.postgres;
    if(!s)return '';
    const trace=data.builds.base.postgresTrace;
    const row=(n)=>{
      const r=s.cases[n];
      return `<tr><td>${button(r.title,'ask','PostgreSQL '+b.id+' '+n)}
        <small>${r.lower_count} of ${s.pairs} groups lower</small></td><td>${amount(r.predicted_pp)}</td>
        <td>${amount(r.change_pp)}</td><td>${amount(r.combined_pp)}</td></tr>`;
    };
    return panel('Database · matched groups',`<div class="line"><h2>PostgreSQL 17.12</h2><span class="pill">${s.pairs} groups</span></div>
      <p>Each group used five fresh guests and a common baseline. The server used a local socket on ext4 with synchronous commits.</p>
      <div class="stats plain">${stat(signed(s.all.change_pp),'Kernel instructions')+stat(signed(s.combined.change_pp),'With userspace')+stat(s.all.lower_count+' / '+s.pairs,'Kernel cost lower')}</div>
      <div class="tablebox"><table><thead><tr><th>Test</th><th>Forecast</th><th>Kernel</th><th>All</th></tr></thead><tbody>
      ${trace.cases.map(row).join('')}</tbody></table></div>
      <p class="note">Models trained on 35 and 45 earlier jobs had mean errors of ${s.main_only_mae_pp.toFixed(3)} and ${s.mae_pp.toFixed(3)} percentage points. A zero forecast had ${s.zero_mae_pp.toFixed(3)}. The model learned all four outcomes after scoring.</p>
      <p class="note">Select a test to inspect the seven groups, output check and signed model weights.</p>
      <div class="actions">${button('Compare builds','ask','Compare PostgreSQL builds')+button('Explore calls','ask','PostgreSQL trace')}</div>`);
  }
  function extra(b) {
    const report=b.exporter;
    if(!report)return '';
    const jobs=Object.values(report.cases);
    return panel('Independent application',`<div class="line"><h2>Prometheus Node Exporter</h2><span class="pill">${report.pairs} pairs</span></div>
      <p>The same code under a running service. These three scrape scenarios were outside the 35-job panel.</p>
      <div class="tablebox" style="margin-top:15px"><table><thead><tr><th>Collectors</th><th>Predicted</th><th>Kernel</th><th>All</th></tr></thead><tbody>
      ${jobs.map(r=>`<tr><td>${esc(r.title)}<small>${r.requests} requests</small></td><td>${amount(r.predicted_pp)}</td><td>${amount(r.change_pp)}</td><td>${amount(r.combined_pp)}</td></tr>`).join('')}</tbody></table></div>
      <p class="note">The last column includes the client and server in userspace.</p>
      ${report.trained?`<p>After the seven other application results, prediction error on these scrapes changed from ${report.main_only_mae_pp.toFixed(3)} to ${report.mae_pp.toFixed(3)} percentage points. Scoring came before the model learned the three new outcomes.</p>`:''}
      <div class="actions">${button('Read model check','ask','Prometheus evidence')+button('Explore extra calls','ask','Which functions did Prometheus reach?')}</div>`);
  }
  function deviceChecks(b){
    const h=data.builds.base.deviceTrace;
    if(!h)return '';
    const m=h.merged,d=h.drivers;
    const coverageRow=(label,n)=>`<div class="line"><span>${label}</span><strong>${fmt(n)}</strong></div>`;
    if(data.reach){
      const r=data.reach.total, a=r.lines;
      return panel('Line coverage · x86-64',`<h2>${(100*a.union/a.measurable).toFixed(2)}% of instrumented lines</h2>
        <p>Distinct hits on a single instrumented kernel. Each row adds only lines that previous rows did not cover.</p><br>
        ${coverageRow('Main panel',a.main)+coverageRow('Added by devices',a.new_devices)+coverageRow('Boot and setup',a.new_startup)+coverageRow('Node Exporter',a.new_exporter)+coverageRow('Other applications',a.new_applications)+(a.new_postgres!=null?coverageRow('PostgreSQL',a.new_postgres):'')+coverageRow('Distinct lines',a.union)}
        <p>${fmt(r.branches.union)} of ${fmt(r.branches.measurable)} instrumented branch edges ran across ${data.reach.panels.length} recordings.</p>
        <p class="footnote">${b.devices?'The selected x86-64 image passed the four separate device checks.':'Device recordings belong to the x86-64 experiment.'}</p>
        <div class="actions">${button('Coverage details','ask','Show combined coverage')+button('Device checks','ask','Show driver coverage')}</div>`);
    }
    return panel('Line coverage · x86-64',`<h2>${(100*m.union/m.measurable).toFixed(2)}% of instrumented lines</h2>
      <p>Each line counts once across three separate recordings. Only the first workload group supplied the training split.</p>
      <br>${coverageRow('Main panel',m.panel)+coverageRow('Additional device lines',m.additional_device_lines)+coverageRow('Additional boot and setup',m.further_boot_lines)+coverageRow('Total distinct lines',m.union)}
      <p>Driver code went from ${fmt(d.panel)} to ${fmt(d.union)} observed lines out of ${fmt(d.measurable)}.</p>
      <p class="footnote">${b.devices?'This kernel passed transfers over SATA, USB, SCSI and the guest-only Ethernet link.':'The device results use the x86-64 experiment.'}</p>
      <div class="actions">${button('Inspect device coverage','ask','Show driver coverage')}</div>`);
  }
  function appSummary(b) {
    const s=b.applications;
    if(!s)return '';
    return panel('Independent jobs',`<div class="line"><h2>Seven additional workloads</h2><span class="pill">${s.pairs} pairs</span></div>
      <p>Kbuild, Git, fio, NGINX and hackbench ran separately from the main panel.</p>
      <div class="stats plain">${stat(signed(s.all.change_pp),'Kernel events')+stat(signed(s.combined.change_pp),'With userspace')+stat(s.mae_pp.toFixed(3),'Error · pp')}</div>
      <div class="actions">${button('Inspect applications','tab','apps')}</div>`);
  }
  function apps(){
    const records=data.ids.map(k=>data.builds[k]).filter(b=>b.applications||b.exporter||b.controlApps);
    const view=records.find(b=>b.id===app.b.id)||records.find(b=>b.id==='stack')||records[0];
    if(!view)return panel('Separate trials','<h2>No additional application trials in this edition.</h2>');
    const choices=records.map(b=>button(b.title,'appbuild',b.id,b.id===view.id?'primary':'')).join('');
    const header=panel('Independent trials',`<h1>${esc(view.title)}</h1>
      <p>Each pair uses a fresh guest on both sides and compares with ${view.id==='broadopt'?'the wider x86-64 reference with the same driver selection':view.controlApps?'the matching x86-64 reference with function-entry tracing disabled':'the original x86-64 image'}. These jobs are outside the 35 used for the first evaluation. Negative values mean fewer events.</p>
      <div class="actions">${choices}</div>`);
    if(view.controlApps){
      const sections=Object.entries(view.controlApps).map(([name,c])=>panel(name==='applications'?'Development and services':name==='postgres'?'PostgreSQL':'Node Exporter',`<h2>${c.pairs} matched pairs</h2>
        <div class="stats plain">${stat(signed(c.all.change_pp),'Kernel events')+stat(signed(c.all.combined_pp),'With userspace')+stat(c.all.lower_count+' / '+c.pairs,'Kernel cost lower')}</div>
        <div class="tablebox"><table><thead><tr><th>Test</th><th>Forecast</th><th>Kernel</th><th>All</th></tr></thead><tbody>
        ${Object.values(c.cases).map(r=>`<tr><td>${esc(r.title)}<small>${r.lower_count} of ${c.pairs} pairs lower</small></td><td>${amount(r.predicted_pp)}</td><td>${amount(r.change_pp)}</td><td>${amount(r.combined_pp)}</td></tr>`).join('')}
        </tbody></table></div><p class="note">After ${c.trained} jobs, mean absolute error was ${c.mae_pp.toFixed(3)} points. Copying the original effects alone gave ${c.teacher_mae_pp.toFixed(3)}. A zero forecast gave ${c.zero_mae_pp.toFixed(3)}.</p>`)).join('');
      const info=view.id==='broadopt'?panel('Configuration transfer',`<h2>Additional drivers and fresh profiles</h2><p>Each forecast starts from the same job on the original combined build. The model adds a correction learned from earlier comparisons on this wider configuration. All 14 extra jobs stay out of compiler training.</p><div class="actions">${button('Inspect predictions','ask','Wide combined apps')}</div>`):panel('Configuration transfer',`<h2>No function-entry tracing</h2><p>The model started with outcomes from the same edits on a traced kernel. Its recorded weights transferred the differences observed on earlier jobs in the alternate configuration. There are no new per-function traces in this control.</p><div class="actions">${button('Inspect predictions','ask','Extra apps without tracing')}</div>`);
      return `<div class="grid"><div class="stack">${header+sections}</div><div class="stack">${info+deviceChecks(view)}</div></div>`;
    }
    const s=view.applications, t=data.builds.base.appTrace;
    let visible='';
    if(s){
      const row=([k,r])=>`<tr><td>${button(r.title,'ask',({aio:'libaio',ring:'io_uring',keepalive:'keep-alive',connect:'NGINX new connections',threads:'hackbench'})[k]||k)}
         <small>${r.lower_count} of ${s.pairs} pairs lower</small></td><td>${amount(r.predicted_pp)}</td>
         <td>${amount(r.change_pp)}</td><td>${amount(r.combined_pp)}</td></tr>`;
      visible=panel('Development, storage and services',`<h2>${s.pairs} matched pairs</h2>
       <div class="stats plain">${stat(signed(s.all.change_pp),'Kernel events')+stat(signed(s.combined.change_pp),'With userspace')+stat(s.all.lower_count+' / '+s.pairs,'Lower kernel cost')}</div>
       <div class="tablebox"><table><thead><tr><th>Test</th><th>Predicted</th><th>Kernel</th><th>All</th></tr></thead>
       <tbody>${Object.entries(s.cases).map(row).join('')}</tbody></table></div>
       <p class="note">Select a test to inspect its output check. The final column includes applications and the driver process.</p>`);
    }
    const transfer=s?panel('From earlier observations',`<h2>${s.donor_count} → ${s.labels} jobs</h2>
      <p>The model used only original-kernel traces and costs from the new jobs. It added their measured effects after scoring.</p>
      <p>Mean absolute forecast error was <strong>${s.mae_pp.toFixed(3)} pp</strong>. Predicting no change gave ${s.zero_mae_pp.toFixed(3)} pp.</p>
      <p class="note">The app totals use measured event counts. The two panels have different inputs and remain separate.</p>`):'';
    const reach=t?panel('Separate x86-64 profile',`<h2>${fmt(t.new.length)} more names</h2>
      <p>These applications reached ${fmt(t.addedFiles.length)} mapped files outside the first profile. This counts original-kernel function calls.</p>
      <div class="actions">${button('Explore additional calls','ask','What functions did the application panel reach?')}</div>`):'';
    const left=header+visible+database(view)+extra(view),right=transfer+reach+deviceChecks(view)+panel('Checks',`<h2>What ran</h2>
      <p>Kbuild produced the same two sample modules. Git verified a repacked repository. fio wrote and read 8 MiB through Linux AIO and io_uring. NGINX returned checked response bodies on persistent and new connections. hackbench exercised communication between 32 threads.</p>
      <p>Node Exporter ran three separate collection modes. Every server and client ran on guest loopback.</p>`);
    return `<div class="grid"><div class="stack">${left}</div><div class="stack">${right}</div></div>`;
  }
  function binaryChanges(b){
    const d=b.differences;
    if(!d)return '';
    const rows=d.entries.slice(0,5).map(x=>block(x.name,fmt(x.before||0)+' → '+(x.after?fmt(x.after)+' B':'inlined or absent'),'ask','Compare '+x.name+' with baseline')).join('');
    return panel('Binary evidence',`<h2>Compiled functions</h2><p>${fmt(d.summary.resized||0)} resized · ${fmt(d.summary.added||0)} added · ${fmt(d.summary.absent||0)} no longer separate</p>
      ${rows}<div class="actions">${button('Explore changes','ask','Show binary changes')}</div>
      <p class="footnote">Each comparison uses independently mapped function records from the same kernel configuration. Inlining can remove a standalone entry.</p>`);
  }
  function ramStudy(b){
    const doc=data.zram;
    if(!doc)return '';
    if(data.joint&&b.jointTrace){
      const report=data.joint.observed,group=report.groups.all,pair=group.pairs;
      return panel('Four matched systems',`<h2>Do both changes help together?</h2>
        <p>The optimized image matches ${button('broadopt','revision','broadopt','link')}. All ${fmt(data.joint.proof.modules)} module files match ${button('zpages','revision','zpages','link')}. The guest mounted a journaled Ext4 drive on compressed RAM.</p>
        <div class="stats">${stat(signed(pair.combined.kernel.change_pp),'Kernel instructions',color(pair.combined.kernel.change_pp))}
          ${stat(signed(pair.combined.total.change_pp),'With userspace',color(pair.combined.total.change_pp))}
          ${stat(report.mae_pp.model.toFixed(3)+' pp','Forecast error · 4 jobs')}</div>
        <p>Each column shows the median change against the same original system. Negative means fewer instructions. The final column isolates the driver effect on the optimized image.</p>
        <div class="tablebox"><table id="joint-jobs"><thead><tr><th>Operation</th><th>Image</th><th>Driver</th><th>Both</th><th>Driver on optimized</th></tr></thead><tbody>
        ${Object.entries(report.cases).map(([k,v])=>`<tr><td>${button(v.title,'ask','joint results '+k,'link')}</td>${['kernel','driver','combined','driver_on_kernel'].map(s=>`<td>${amount(v.pairs[s].kernel.change_pp)}</td>`).join('')}</tr>`).join('')}
        </tbody></table></div>
        <p class="note">Across ${report.n} matched groups, the interaction was ${group.interaction.kernel.cost_pp.toFixed(3)} pp. A positive number means the combined cost exceeded the sum of separate changes from baseline. The model used earlier workloads. Only their combination was held back.</p>
        <div class="actions">${button('See predictions','ask','joint results') }${button('Inspect driver','ask','Show '+doc.path)}${button('Open source','file',doc.source)}${button('Save evidence','savejoint','1')}</div>`);
    }
    if(!b.ramTrace)return b.id===data.default?panel('Driver comparison',`<h2>What changed in zram?</h2>
      <p>One driver changed while the boot image stayed the same. Inspect six file and database images, direct readback and two controls.</p>
      <div class="actions">${button('Open zram results','revision','zpages')}${data.joint?button('Both changes','revision','joint'):''}</div>`):'';
    const s=doc.outcomes,r=s.groups.real,dense=s.groups.dense,without=s.groups.without_volume;
    const sha=b.id==='zpages'?doc.module.candidate.sha256:doc.module.baseline.sha256;
    const jobs=doc.model.order.slice(doc.forecast.order.length);
    return panel('Driver comparison · zram',`<h2>One module, same boot image</h2>
      <p>Only <b>zram.ko</b> changed. The kernel and ${fmt(doc.module.unchanged)} other modules matched byte for byte. The selected module’s digest starts with <span class="mono">${esc(sha.slice(0,16))}</span>.</p>
      <div class="stats plain">${stat(signed(r.write.kernel.change_pp),'Kernel writes')+stat(signed(r.read.kernel.change_pp),'Kernel reads')+stat(r.write.kernel.lower+' / '+s.pairs,'Write pairs lower')}</div>
      <p>These changes compare grouped checks against the original module across six real images. Negative values mean fewer instructions. Excluding Ext4 gave ${signed(without.write.kernel.change_pp)} on writes. Images with no uniform pages gave ${signed(dense.write.kernel.change_pp)}.</p>
      <div class="tablebox"><table id="zram-jobs"><thead><tr><th>Image</th><th>Uniform pages</th><th>Forecast</th><th>Write</th><th>Read</th></tr></thead><tbody>
      ${jobs.map(k=>{const v=s.cases[k];return `<tr><td>${button(v.title,'ask','zram '+k,'link')}<small>${esc(v.codec)}${v.control?' · control':''}</small></td><td>${fmt(v.same)} / ${fmt(v.pages)}</td><td>${amount(v.predicted_pp)}</td><td>${amount(v.write.kernel.change_pp)}</td><td>${amount(v.read.kernel.change_pp)}</td></tr>`}).join('')}
      </tbody></table></div><p class="note">Each image was read back in full. The guest verified ${doc.files} file hashes on the read-only Ext4 volume. The two controls stay outside the summary.</p>
      <p>Four training inputs predicted the six real writes with ${s.mae_pp.toFixed(3)} percentage points of mean absolute error. Predicting zero gave ${s.zero_mae_pp.toFixed(3)}. Select an input to see raw pairs.</p>
      ${doc.mounted?`<h3>Applications on Ext4</h3>
      <p>Running GNU dd, SQLite and Git on a mounted compressed drive changed kernel instructions by ${signed(doc.mounted.observed.groups.all.kernel.change_pp)}. Without the full image copy, the change was ${signed(doc.mounted.observed.groups.other.kernel.change_pp)}. ${button('See the repeat controls','ask','zram mounted','link')}</p>
      <div class="tablebox"><table id="mounted-ops"><thead><tr><th>Operation</th><th>Prediction</th><th>Kernel</th><th>Combined</th></tr></thead><tbody>
      ${Object.entries(doc.mounted.observed.cases).map(([name,row])=>`<tr><td>${button(row.title,'ask','zram mounted '+name,'link')}</td><td>${Object.hasOwn(doc.mounted.prediction.forecasts.updated,name)?amount(doc.mounted.prediction.forecasts.updated[name]):'Withheld'}</td><td>${amount(row.kernel.change_pp)}</td><td>${amount(row.total.change_pp)}</td></tr>`).join('')}</tbody></table></div>`:''}
      ${doc.native?`<p class="note">The extracted C function was also timed on the host. Its CPU time excludes compression and kernel I/O. ${button('Check the isolated classifier','ask','zram native','link')}</p>`:''}
      <div class="actions">${button('Module and calls','ask','Show '+doc.path)}${button('Open source','file',doc.source)}${button('Save driver results','savezram','yes')}${button(b.id==='zpages'?'Original driver':'Changed driver','revision',b.id==='zpages'?'broadbase':'zpages')}</div>`);
  }
  function overview() {
    const b=app.b, s=b.stats, isBase=b.role==='baseline', compare=!!s&&!isBase;
    const hero=`<div class="panel-dark"><div class="kicker">Revision ${String(b.order).padStart(2,'0')} &nbsp; / &nbsp; ${compare?s.paired?'Paired confirmation':'Independent screen':isBase?'Baseline':b.role==='module'?'Driver comparison':'Instrumentation'}</div>
      <h1>${esc(b.title)}</h1>
      <p>${esc(b.spec.description || (isBase?'The standard x86-64 configuration with profiling, debug information and KUnit enabled. The x86-64 changes use this reference.':'Linux gcov recorded executable lines and branch edges. The tool excludes this image from performance comparisons.'))}</p>
      <div class="stats">${compare?
        stat(signed(s.all.change_pp),'Kernel instructions',color(s.all.change_pp)) + stat(signed(s.kernel_plus_user.change_pp),'Kernel and userspace') + stat(fmt(s.repeats),s.paired?'Matched boot pairs':'Fresh guest runs'):
        stat(fmt(b.functions),'Function entries')+stat(fmt(b.objects),'Compiled objects')+stat(fmt(Object.keys(b.modules).length),'Modules built')}</div>
      <p class="note" style="margin-top:18px">${compare?'Across all 35 jobs. Negative values mean fewer instruction events in QEMU.':'This configuration covers a subset of the Linux tree.'}</p>${compare&&s.paired?`<p class="note" style="margin-top:8px">Observed panel range from ${signed(s.all.max_pp)} to ${signed(s.all.min_pp)}.</p>`:''}</div>`;
    let perf='';
    if(compare){
      const best=Object.entries(s.workloads).sort((a,b)=>b[1].change_pp-a[1].change_pp);
      perf=panel('Workload effects',`<div class="line"><h2>Where the counts moved</h2>${button('All 35 jobs →','tab','workloads','link')}</div>
        <p>Five largest reductions and the two jobs at the other end of the ranking. Select a row for its individual runs.</p>
        ${chart([...best.slice(0,5),...best.slice(-2)].map(([k,r])=>({key:k,type:'job',label:title(k),v:r.change_pp})))}
        <p class="footnote">The 21 jobs outside monitoring and system utilities used ${delta(s.non_monitor.change_pp)} kernel instructions. Small movements can fall within run-to-run variation.</p>`);
    } else if(b.coverage) {
      perf=panel('Function profiler','<h2>Where the guest ran</h2><br>'+app.evidence().rows.map(r=>block(r.label,r.value)).join(''));
    } else if(b.lineCoverage){
      const x=b.lineCoverage;
      perf=panel('Line and branch evidence',`<h2>Instrumented application panel</h2><br>${block('Translation units',fmt(x.translation_units))+block('Files with executed lines',fmt(x.files_hit)+' of '+fmt(x.files))+block('Source lines',fmt(x.hit_lines)+' of '+fmt(x.lines))+block('Branch edges',fmt(x.hit_edges)+' of '+fmt(x.edges))}`);
    }
    if(s?.components){
      const effect=s.components.compiler_change;
      perf+=panel('Same-group comparison',`<h2>What did the edits add?</h2>
        <p>${esc(app.componentEvidence().text[0])}</p>
        ${block('Reference',esc(data.builds[effect.reference].title))}
        ${block('With guest userspace',signed(effect.kernel_plus_user.change_pp))}
        <div class="actions">${button('Inspect comparisons','ask','What did the source edits add?')}</div>`);
    }
    if(b.wide){
      const c=b.wide.comparisons, p=b.wide.proof;
      perf+=panel('Matched groups',`<h2>What did the compiler add?</h2>
        <p>Each group used three guests with the same driver configuration. The numbers below isolate two steps on those same runs.</p>
        ${block('Edits alone vs original',signed(c.edits_alone.all.change_pp)+' kernel')}
        ${block('Compiler vs edits alone',signed(c.compiler_on_edits.all.change_pp)+' kernel')}
        ${block('Compiler vs edits alone',signed(c.compiler_on_edits.kernel_plus_user.change_pp)+' total')}
        <p>${fmt(p.modules)} module binaries matched byte for byte. GCC applied the fresh training data to ${fmt(b.compiler.applied)} objects.</p>
        <div class="actions">${button('Inspect compiler inputs','ask','Show compiler feedback')}</div>`);
    }
    if(b.retrained)perf+=panel('Retraining',`<h2>Learning from the edited source</h2>${app.refreshEvidence().text.map(empty).join('')}
      <div class="actions">${button('Compare training passes','ask','What did retraining change?')}</div>`);
    const checks=panel('Validation',`<h2>Independent checks</h2>
      <p>${esc(b.spec.contract||'The guest checks application outputs, including query totals, compiled programs, archive contents, command counts and network response bytes.')}</p>
      ${b.unit?block('KUnit',b.unit.leaves_passed+' passed · '+b.unit.skipped.length+' skipped'):''}
      ${s?block('Panel', '35 jobs + 1 control'):''}
      ${b.audit?block('Two-CPU swap test',fmt(b.audit[1].verified_pages)+' pages checked'):''}
      ${b.compiler?block('Compiler feedback',fmt(b.compiler.applied)+' objects'):''}
      ${b.changed.map(p=>block(p,'Open source →','file',p)).join('')}
      <div class="actions">${b.patch?button('Read patch','diff',b.id):''}${button('View learning','tab','learning')}</div>`);
    return `<div class="grid"><div class="stack">${hero+ramStudy(b)+perf+appSummary(b)+extra(b)+checks+binaryChanges(b)}</div><div class="stack">${revisions()+evidence()+deviceChecks(b)}</div></div>`;
  }
  function renderJob(id) {
    const b=app.b, reply=app.workload(id), s=b.stats?.workloads[id], c=b.coverage?.cases[id];
    const model=b.models.early||b.models.forecast;
    let html=`<div class="kicker">${esc(job[id].group)} · ${job[id].split==='holdout'?'Held out':'Training'}</div>
      <h2>${esc(reply.title)}</h2>${reply.text.map(empty).join('')}`;
    if (s && b.role!=='baseline'){
      html+=`<div class="muted-block"><strong>${b.stats.paired?'Paired differences':'Runs versus original median'}</strong><br>
        ${s.runs.map(x=>`<span class="mono ${color(x)}">${signed(x)}</span>`).join(' · ')}
        <br><small>Baseline noise estimate ${s.noise_pp.toFixed(2)} pp</small></div>`;
    }
    if(c)html+=`<h3 style="margin:19px 0 9px">Frequent calls</h3>`+reply.rows.map(r=>block(r.label,r.value,'ask',r.label)).join('');
    if(model)html+=`<div class="actions">${button('Model evidence','tab','learning')}</div>`;
    return html;
  }
  function workloads(){
    const s=app.b.stats;
    if (!s) return panel('Workloads','<h2>Use a measured build for comparisons</h2><p>The coverage kernel collected aggregate line counts.</p><div class="actions">'+button('Open final comparison','revision',data.default)+'</div>');
    const groups=Array.from(new Set(data.jobs.filter(j=>j.split!=='control').map(j=>j.group))).sort();
    const keys=Object.keys(s.workloads).filter(n=>currentGroup==='all'||job[n].group===currentGroup||
         currentGroup===job[n].split);
    if(!keys.includes(currentJob))currentJob=keys[0];
    keys.sort((a,b)=>sort==='name'?title(a).localeCompare(title(b)):
      sort==='weight'?s.workloads[b].before-s.workloads[a].before:
      (sort==='gain'?1:-1)*(s.workloads[b].change_pp-s.workloads[a].change_pp));
    const rows=keys.map(n=>{
      const x=s.workloads[n];
      return `<tr class="${currentJob===n?'active':''}"><td>${button(title(n),'job',n)}<small>${job[n].group} · ${job[n].split==='train'?'training':'held out'}</small></td>
        <td class="compact">${human(x.before)}</td><td>${human(x.after)}</td><td>${amount(x.change_pp)}</td></tr>`;
    }).join('');
    return `<div class="sectionhead"><div><h1>Workload evidence</h1><p>Median guest kernel instructions. The control is excluded.</p></div>
      <div class="line-tools">
       <select id="group" aria-label="Filter workloads">${option('all','All 35 jobs',currentGroup)+option('train','Training jobs',currentGroup)+option('holdout','Held-out jobs',currentGroup)+groups.map(g=>option(g,g[0].toUpperCase()+g.slice(1),currentGroup)).join('')}</select>
       <select id="sort" aria-label="Sort workloads">${[['gain','Largest reduction'],['loss','Largest increase'],['weight','Original count'],['name','A to Z']].map(r=>option(...r,sort)).join('')}</select>
      </div></div>
      <div class="grid"><div class="tablebox"><table><thead><tr><th>Workload</th><th class="compact">Original</th><th>Selected</th><th>Change</th></tr></thead>
       <tbody>${rows}</tbody></table></div><aside class="panel details" id="job-detail">${renderJob(currentJob)}</aside></div>`;
  }
  let replayJobs=4;
  function drawReplay(){
    const g=app.b.budget;
    if(!g||!$('replay-view'))return;
    const n=replayJobs,r=g.rows[n], methods=[['active','Active order','#00785b'],['cheap','Cheapest','#a0552e'],['random','Random median','#69608a']];
    const max=Math.max(.01,...g.rows.flatMap(x=>methods.map(([name])=>x[name+'_mae_pp'])));
    const xx=i=>6+488*i/25,yy=v=>112-102*v/max;
    const curve=(prefix,label,c)=>`<polyline points="${g.rows.map(x=>xx(x.jobs)+','+yy(x[prefix+'_mae_pp'])).join(' ')}" fill="none" stroke="${c}" stroke-width="2.2" stroke-linejoin="round" ${prefix==='random'?'stroke-dasharray="5 4"':''}/>
      <circle fill="${c}" stroke="#fff" stroke-width="1.5" cx="${xx(n)}" cy="${yy(r[prefix+'_mae_pp'])}" r="4.3"/>`;
    const legend=methods.map(([p,label,c])=>`<div class="replay-row"><span><i style="background:${c}"></i>${label}</span><b>${r[p+'_mae_pp'].toFixed(3)} pp</b><span>${r[p+'_cost_pct'].toFixed(2)}%</span></div>`).join('');
    $('replay-jobs').textContent=n+' / 25 jobs';
    $('replay-view').innerHTML=`<div class="line note"><span>Error · 0 to ${max.toFixed(2)} pp</span><span>Lower is better</span></div>
      <svg viewBox="0 0 500 120" role="img" aria-label="Mean absolute error for three workload orders from zero to 25 jobs">
        <path d="M6 10H494 M6 61H494 M6 112H494" stroke="#dbe5e0" fill="none"/>
        <path d="M${xx(n)} 5V114" stroke="#75978d" stroke-width="1.3"/>
        ${[...methods].reverse().map(m=>curve(...m)).join('')}</svg>
      <div class="line note"><span>0 jobs</span><span>25 jobs</span></div>
      <div class="replay-row note"><span>Order</span><span>Error</span><span>Cost</span></div>
      ${legend}
      <div class="muted-block">${n?'Job '+n+' · '+esc(title(r.chosen)):'Start with the '+esc(g.prior)}${n<25?'<br>Next · '+esc(title(g.rows[n+1].chosen)):''}</div>
      <div class="actions">${button('Show order','ask','Replay budget with '+n+' jobs')}</div>`;
  }
  function learning(){
    const b=app.b, s=b.stats, e=s?.early||s?.forecast, t=s?.training;
    const note=app.learning();
    const model=b.models.early||b.models.forecast;
    const focus=Object.keys(e?.forecasts||{}).sort((a,b)=>Math.abs(e.forecasts[b].actual_pp-e.forecasts[b].predicted_pp)-Math.abs(e.forecasts[a].actual_pp-e.forecasts[a].predicted_pp));
    let left=panel('Learning record',`<h1>${esc(b.title)}</h1>${note.text.map(empty).join('')}
      ${e?`<div class="stats plain">${stat(e.mae_pp.toFixed(3),'Early error · pp')+stat(e.zero_mae_pp.toFixed(3),'No-change error · pp')+(t?stat(t.mae_pp.toFixed(3),'25-job error · pp'):'')}</div>`:''}
      <p class="footnote">pp means percentage points. Errors are mean absolute errors. A lower number is better. Estimates apply to the registered panel and configuration.</p>`);
    if(b.oneTest){
      const d=b.oneTest.study, scores=d.holdout.scores;
      left+=panel('One new test',`<h2>${esc(title(d.selected))}</h2>
        <p>Mean error on ten reserved jobs was ${scores.before.mae_pp.toFixed(3)} pp with the earlier results, ${scores.one.mae_pp.toFixed(3)} pp after one new test and ${scores.standard.mae_pp.toFixed(3)} pp with the usual calibration.</p>
        <div class="actions">${button('See the one-test forecast','ask','Show one test')}</div>`);
    }
    if(b.bands){
      const e=b.bands;
      left+=panel('Error bands',`<h2>${e.inside} of ${e.test_size} results inside</h2>
        <p>The replay used ${e.orders} training outcomes to set a band of ±${e.radius_pp.toFixed(3)} percentage points around each early prediction. The band excluded zero in ${e.directional.length} cases.</p>
        <p class="footnote">These widths need additional measurements. They do not guarantee accuracy for the next workload.</p>
        <div class="actions">${button('Review held-out errors','ask','Show the error bands')}</div>`);
    }
    if(b.budget){
      left+=panel('Retrospective replay',`<div class="line"><h2>Workload budget</h2><strong class="mono" id="replay-jobs"></strong></div>
        <p>Reveal training results one job at a time and compare prediction error on ten held-out jobs.</p>
        <input type="range" min="0" max="25" step="1" aria-label="Workloads in replay" value="${replayJobs}" id="replay-limit">
        <div id="replay-view" aria-live="polite"></div>
        <p class="footnote">This uses recorded job medians. Cost estimates the share of a 35-job reference run including userspace. Random values are medians over 64 orders. Live probes have their own runs and stopping rule.</p>`);
    }
    if(e){
      left+=`<div class="tablebox"><table><thead><tr><th>Held-out job</th><th>Early</th><th>Actual</th><th>Error · pp</th></tr></thead>
        <tbody>${focus.map(n=>{
          const x=e.forecasts[n];
          return `<tr class="${n===currentJob?'active':''}"><td>${button(title(n),'evidence',n)}</td>
          <td>${amount(x.predicted_pp)}</td><td>${amount(x.actual_pp)}</td><td>${Math.abs(x.predicted_pp-x.actual_pp).toFixed(2)}</td></tr>`;
        }).join('')}</tbody></table></div>`;
    }
    if(!focus.includes(currentJob)&&focus.length)currentJob=focus[0];
    const x=model?.cases?.[currentJob];
    const pw=x?panel('Evidence transfer',`<h2>${esc(title(currentJob))}</h2><p>Model status · ${esc(x.status)}</p>
      ${x.donors?.length?`<p>Largest weights in the transfer matrix</p><br>`+x.donors.map(([name,w])=>{const id=name.split(' / ').at(-1);return block(name.includes(' / ')?name:title(name),w.toFixed(4),job[id]?'job':null,id)}).join(''):
      empty('No single calibration donor was assigned. A zero prediction is a reference value when there is no measured exposure.')}
      <p class="footnote">Weights can be negative and do not represent probabilities. The learner weighs call rates in the changed code and similarity across the complete baseline trace.</p>
      <div class="actions">${button('Inspect workload','job',currentJob)}</div>`):'';
    const h=b.history;
    const tests=data.summary?.probes?.find(r=>r.build===b.id);
    const probe=tests?panel('Initial execution',`<h2>${tests.fraction_pct.toFixed(2)}% of a full pair</h2>
      <p>${tests.jobs} selected jobs · ${fmt(tests.probe_pair_events)} events, including userspace. Boot and setup are outside these counts.</p>
      <div class="actions">${button('See test order','ask','Which tests first?')}</div>`):'';
    const experience=h?panel(h.frozen_before_counts?'Prior before measurement':'Historical replay',`<h2>Earlier changes</h2>
      <p>${esc(app.reused().text[1])}</p>
      <p>Initial error was ${h.scores.before.mae_pp.toFixed(3)} points on the ten held-out jobs.</p>
      ${app.reused().rows.map(r=>block(r.label,r.value,'revision',r.build)).join('')}
      <div class="actions">${button('Inspect prior','ask','Which earlier changes were reused?')}</div>`):'';
    const gcc=b.compiler?panel('GCC feedback',`<h2>${fmt(b.compiler.applied)} compilation units</h2>
      <p>${fmt(b.compiler.confirmed_functions)} functions had compiler-confirmed feedback. ${b.compiler.fallback} units used standard settings.</p>
      <div class="actions">${button('Compiler inputs','ask','Show compiler inputs')}</div>`):'';
    if(data.counters){
      const r=data.counters.totals.reserved;
      left+=panel('Native helper measurements',`<h2>${r.cases} reserved counter mixes</h2>
        <p>Time spent formatting guest values on one x86-64 computer. Only the extracted C routines ran in the timed loop.</p>
        <div class="stats plain">${stat(r.digits.cost_pct.toFixed(1)+'%','Digit edit')+stat(r.pairwrite.cost_pct.toFixed(1)+'%','Paired store')+stat(r.control.median_abs_pct.toFixed(1)+'%','Absolute control gap')}</div>
        <p class="footnote">Negative means less thread CPU time. The model updated after these results.</p>
        <div class="actions">${button('Counter timings','ask','Show native counters')+button('Try a new mix','ask','Estimate formatter 0 0 0 2 1 0 3 5 341 10294')+(data.formatter?button('Whole kernel results','ask','Show formatter transfer'):'')+(data.hostMix?button('Test the combination','ask','Show native combination'):'')}</div>`);
    }
    if(b.pathModel){
      const m=b.pathModel, files=m.scores.all;
      left+=panel('Learning source locations',`<h2>${fmt(m.identities_after)} learned names</h2>
        <p>${esc(app.pathLearning().text[0])}</p>
        <div class="stats plain">${stat(fmt(files.correct),'Correct files')+stat(fmt(files.errors),'Wrong files')+stat(fmt(files.abstained),'Withheld')}</div>
        <p class="footnote">Predictions are tested before each revision supplies its labels. Only verified debug locations open source code.</p>
        <div class="actions">${button('Revision history','ask','Show the location model')+button('Try start_kernel','ask','Predict the path for start_kernel')+button('Follow one function','ask','Path history for rcu_exp_wait_wake.cold in vmlinux')}</div>`);
    }
    if(data.lineTransfer?.builds[b.id]){
      const info=data.lineTransfer.builds[b.id], s=info.scored;
      left+=panel('Entry lines',`<h2>${fmt(s.tested)} returning functions</h2>
        <p>Exact file and line matches using prior compiler labels. Each method starts from the same earlier builds.</p>
        <div class="stats plain">${stat(fmt(s.last.exact),'Copy last')+stat(fmt(s.nearest.exact),'Align closest')+stat(fmt(s.learned.exact),'Learned choice')}</div>
        <p class="footnote">${fmt(s.learned.wrong_line)} wrong lines and ${fmt(s.learned.wrong_file)} wrong files. ${info.mode==='before registration'?'Predictions recorded before registration.':'Historical replay.'}</p>
        <div class="actions">${button('Entry history','ask','Line history for seq_put_decimal_ull_width in vmlinux')+button('All builds','ask','Show line transfer')+(data.firstLines?button('First appearances','ask','Show first appearances'):'')+(data.firstLines?.confidence?button('Confidence audit','ask','Show confidence audit'):'')}</div>`);
    }
    if(b.moduleRank){
      const view=b.moduleRank,q=view.scores;
      left+=panel('Module ranking',`<h2>${esc(view.cohort)}</h2>
        <p>${fmt(q.tested)} function identities in ${fmt(view.modules)} modules. The learner uses the module’s actual inputs and the order of functions within each linked section.</p>
        <div class="stats plain">${stat(fmt(q.correct),'Correct files')+stat(fmt(q.errors),'Wrong files')+stat(fmt(q.withheld),'Withheld')}</div>
        <p>${fmt(q.line_exact)} of ${fmt(q.line_covered)} line proposals matched the exact debug entry.</p>
        <div class="actions">${button('Compare entry lines','ask','Show module ranking')}</div>`);
    }
    if(b.ranker){
      const r=b.ranker, scored=r.scores.new;
      const most=data.ids.filter(k=>data.builds[k].ranker?.scores.new.tested)
        .sort((a,b)=>data.builds[b].ranker.scores.new.tested-data.builds[a].ranker.scores.new.tested)[0];
      left+=panel('Hidden source labels',`<h2>${fmt(r.distinct)} training examples</h2>
        <p>Before learning from this build, the model ranked candidate files using function names and the source text that Kbuild used. It then learned from ${fmt(r.added)} additional examples.</p>
        ${scored.tested?`<div class="stats plain">${stat(fmt(scored.correct),'Correct files')+stat(fmt(scored.errors),'Wrong files')+stat(fmt(scored.abstained),'Withheld')}</div>
        <p class="footnote">Tested on ${fmt(scored.tested)} new module and name combinations. The tool opens verified locations only.</p>`:
        empty(b.order?'This build has no newly resolved names to score.':'The first build supplies the training set.')}
        <div class="actions">${button('Show source ranking','ask','Show source ranking')+
          (data.probes?button('Compiler probes','ask','Show compiler probes for build armplus'):'')+
          (r.review?button('Review order','ask','Show review order')+button('Check 5%','ask','Show review order 5%'):'')+
          (most&&most!==b.id?button('Largest test','ask','Show source ranking for build '+most):'')+
          (!b.moduleRank&&data.ids.some(k=>data.builds[k].moduleRank)?button('Module ranking','ask','Show module ranking'):'')}</div>`);
    }
    if(b.newNames && b.order>0 && b.newNames.control.tested){
      const q=b.newNames.control, c=b.newNames.scores.combined;
      left+=panel('First-seen functions',`<h2>${fmt(q.tested)} new identities</h2>
        <p>Before checking the new source labels, compiler families and neighboring functions suggested ${fmt(c.offered)} files. ${fmt(c.errors)} guesses were wrong.</p>
        <div class="stats plain">${stat(fmt(q.offered),'After filtering')+stat(fmt(q.correct),'Correct files')+stat(fmt(q.errors),'Wrong files')}</div>
        <p class="footnote">The filter withheld ${fmt(q.wrong_withheld)} wrong guesses and ${fmt(q.correct_withheld)} correct ones. The first ten revisions informed the thresholds.</p>
        <div class="actions">${button('Inspect examples','ask','Show first-seen functions')}</div>`);
    }
    const path=panel('How an update works',`<h2>From traces to predictions</h2><p>Baseline profiles supply function calls per million kernel instructions. The model chooses calibration jobs by expected reduction in uncertainty per unit of work.</p>
      <p>The x86-64 screen reserved ten workloads for scoring. The model then retained all results, including slowdowns. The Arm64 experiment tests transfer to another architecture on these same jobs.</p>
      <p>For combinations the tool checks a forecast made from earlier changes against fresh guest runs.</p>
      <p class="footnote mono">${esc(b.ledger)}</p>`);
    return `<div class="grid"><div class="stack">${left}</div><div class="stack" id="weights">${pw+probe+experience+gcc+path}</div></div>`;
  }
  function sourcePane(){
    const b=app.b;
    if(!codePath || (!app.sourceId(codePath) && !app.releasePath(codePath))){
      codePath=b.changed[0]||'init/main.c';
      currentLine=b.changed.length?0:app.location('start_kernel')?.[2]||1;
    }
    if(!b.patch)diff=false;
    const consumerCount=app.readers(codePath).length;
    const archiveControls=data.library?`<div class="actions">
        <button id="attach">${releaseArchive?'Change archive':'Open release archive'}</button>
        <span class="note">${releaseArchive?fmt(data.library.files)+' release files available · verified on read':(data.compact?'Compact edition · '+fmt(data.compact.included)+' source versions embedded. For more files, choose the complete ZIP or ':'For files outside this build, choose the complete ZIP or ')+esc(data.library.file)+'.'}</span>
      </div>`:'';
    return `<section class="source panel">
      <div class="sectionhead"><div><h1>Binary to source</h1><p>${fmt(b.sourceCount)} source versions pinned to this build · ${fmt(b.functions)} function records</p></div>
      <div class="actions">${b.patch?button(diff?'Show source':'Read patch','toggle','patch'):''}<button id="download">Save file</button></div></div>
      ${archiveControls}
      <details class="compare-files" id="binary-pair">
        <summary>Compare two binaries</summary>
        <p>Drop in the original and the new files. You can choose a kernel image and a module together for either side. Files stay in this tab.</p>
        <div class="choose-pair">
          <label>Before<input type="file" id="before-files" multiple></label>
          <label>After<input type="file" id="after-files" multiple></label>
          <button type="button" id="compare-files" disabled>Compare sources</button>
        </div>
        <div id="paired-versions" role="status"></div>
      </details>
      <form class="lookup" id="lookup"><input class="field" id="symbol" aria-label="Find a symbol or file" placeholder="Search e.g. tcp_sendmsg or mm/filemap.c" autocomplete="off" maxlength="200"><button type="submit">Find</button></form>
      <div id="matches"></div>
      <div class="actions">${b.changed.map(p=>button(p,'file',p)).join('')}
        ${data.reach?.byPath[codePath]&&!diff?button('Original coverage','ask','Show coverage for '+codePath):''}
        ${consumerCount&&!diff?button(fmt(consumerCount)+' Kbuild object'+(consumerCount===1?'':'s'),'ask','Which objects use '+codePath+'?')+button('Export dependencies','readers',codePath):''}</div>
      <div id="code-pane" style="margin-top:15px">Verifying source bytes…</div></section>`;
  }
  async function showCode(token){
    const p=codePath,b=app.b, pane=$('code-pane'), bound=app.sourceId(p);
    let sha256=bound, bytes;
    code=null;$('download').disabled=true;
    if(diff && b.patch){
      code=new TextEncoder().encode(b.patch);
      selectedKey=b.id+'.patch';$('download').disabled=false;
      pane.innerHTML=`<div class="source-title">${esc(selectedKey)}</div>
        <div class="codeblock"><div class="code">${b.patch.split('\n').map(l=>{
          const cl=l.startsWith('+')?'add':l.startsWith('-')?'remove':l.startsWith('@@')?'mark':'';
          return `<div class="${cl}">${esc(l)}</div>`;
        }).join('')}</div></div>`;
      return;
    }
    if(bound && !sources)sources=JSON.parse($('sources').textContent);
    if(bound && Object.hasOwn(sources,bound)){
      bytes=await inflate(sources[bound]);
      if(await sha(bytes)!==bound)throw new Error('Source verification failed. Display stopped.');
    }else{
      if(bound && !data.compact)throw new Error('Expected embedded source snapshot is missing.');
      if(!app.releasePath(p))throw new Error('No registered source snapshot for this path.');
      if(bound && !releaseArchive){
        pane.innerHTML=`<div class="kicker">Source on demand · compact edition</div><h2>${esc(p)}</h2>
          <p>This release file is mapped to the selected binary. Choose the complete ZIP or ${esc(data.library.file)} above to read it. Its contents must match the source digest for this build.</p>
          <p class="note mono">SHA-256 ${bound}</p>`;
        return;
      }
      if(!releaseArchive){
        pane.innerHTML=`<div class="kicker">${app.readers(p).length?'Kbuild dependency':'Release source'}</div><h2>${esc(p)}</h2><p>${app.readers(p).length?'This build records this path as a compiler input.':'This path is outside the mappings of the selected binary.'} Open the release archive above to read the original file.</p>`;return;
      }
      const item=await releaseArchive.read(p);
      if(token!==epoch||!pane.isConnected)return;
      if(bound && (item.link!=null || item.sha!==bound))throw new Error('Archive path does not match the source version for this build.');
      if(item.link!=null){
        pane.innerHTML=`<div class="kicker">Release link</div><h2>${esc(p)}</h2><p>Upstream links this path to <code>${esc(item.link)}</code>.</p>`;return;
      }
      bytes=item.bytes;sha256=item.sha;
    }
    if(!lines) lines=JSON.parse($('lines').textContent);
    const wide=b.reference==='broadbase';
    const candidates=wide?(b.id==='broadpilot'?data.pilotLines:data.wideLines):lines;
    const record=candidates?.[p]?.[0]===sha256?candidates[p]:null;
    let notes=record?JSON.parse(decode(await inflate(record[1]))):null;
    let pick='';
    if(notes&&wide){
      pick=`<p id="wide-recording" class="note">Wide x86-64${b.id==='broadpilot'?' diagnostic pilot':''} · 35-job panel · ${fmt(record[2])} of ${fmt(record[3])} measurable lines hit.</p>`;
    }else if(notes&&record.length>3){
      if(lineSet>1){
        const additional=record[lineSet]?JSON.parse(decode(await inflate(record[lineSet]))):[];
        const active=new Map(additional.map(r=>[r[0],r]));
        notes=notes.map(row=>active.get(row[0])||[row[0],0,row[2],0]);
      }
      const options=['35 jobs and control','Virtual device jobs','Boot and setup','Node Exporter','Other applications','PostgreSQL'].slice(0,record.length-1);
      pick=`<div class="actions"><label>Line counts · x86-64 &nbsp;<select id="recording" aria-label="Coverage recording">
        ${options.map((s,i)=>option(i+1,s,lineSet)).join('')}</select></label><span class="note">${fmt(notes.filter(r=>r[1]>0).length)} of ${fmt(notes.length)} lines hit</span></div>`;
    }
    if(token!==epoch || !pane.isConnected)return;
    const counts=new Map((notes||[]).map(r=>[r[0],r]));
    code=bytes;selectedKey=p.split('/').pop();$('download').disabled=false;
    const context=bound?'':app.readers(p).length?'Kbuild dependency · original release bytes · ':'Release file · outside this build’s source mappings · ';
    if(code.includes(0)){
      pane.innerHTML=`<div class="source-title">${esc(p)}</div><p>${context}Binary data · ${fmt(code.length)} bytes. Use Save file to retrieve the verified bytes.</p><div class="note mono">SHA-256 ${sha256}</div>`;return;
    }
    const all=decode(code).split('\n');
    const h=app.byFile(p);
    if(!currentLine && b.patch && b.changed.includes(p)){
      let inFile=false;
      for(const l of b.patch.split('\n')){
        if(l.startsWith('+++ b/'))inFile=l.slice(6).split('\t')[0]===p;
        if(inFile&&l.startsWith('@@')){currentLine=Number(l.match(/\+(\d+)/)?.[1]||1)+3;break;}
      }
    }
    currentLine=Math.min(Math.max(currentLine,1),all.length);
    const start=displayAll?1:Math.max(1,currentLine-30),end=displayAll?all.length:Math.min(all.length,currentLine+65);
    const rows=[];
    for(let i=start;i<=end;i++){
      const entry=counts.get(i);
      const hits=notes?`<span class="hit" title="${entry?entry[3]+' of '+entry[2]+' branch edges recorded':'No counter on this line'}">${entry?fmt(entry[1]):'·'}</span>`:'';
      rows.push(`<div ${i===currentLine?'class="spot" id="spot"':''}><span class="n">${i}</span>${hits}${esc(all[i-1])}</div>`);
    }
    pane.innerHTML=`<div class="line"><div class="source-title">${esc(p)} · ${currentLine}</div>
      <div class="line-tools">
      <form id="jump"><input class="field" style="width:95px" type="number" id="jump-line" aria-label="Line number" min="1" max="${all.length}" value="${currentLine}"> <button>Go</button></form>
      ${data.tree&&data.tree.files[p]?button('Compare builds','ask','Which builds compiled '+p+'?'):''}
      ${b.fileJobs?.[p]?.steps.length?button('Choose workloads','ask','Which jobs cover '+p+'?'):''}
      ${button(displayAll?'Show excerpt':'Show full file','all','1')}</div></div>
      <p class="note">${context}SHA-256 verified · ${fmt(bytes.length)} bytes · ${bound&&b.coverage?fmt(h.names)+' resolved profiled names · '+fmt(h.calls)+' calls':'No separate function trace'}${notes?' · Green values show line counts from identical source in the '+(wide?'wide ':'')+'x86-64 coverage build.':''}</p>
      ${pick}<div class="codeblock" id="code-scroll" tabindex="0"><div class="code">${rows.join('')}</div></div>
      <div class="note mono">SHA-256 ${sha256}</div>`;
    if($('recording'))$('recording').onchange=()=>{lineSet=Number($('recording').value);refreshCode()};
    const scroll=$('code-scroll');
    scroll.scrollTop=$('spot').getBoundingClientRect().top-scroll.getBoundingClientRect().top-115;
    $('jump').onsubmit=e=>{e.preventDefault();currentLine=Number($('jump-line').value);refreshCode()};
  }
  function refreshCode(){
    const token=++epoch;
    showCode(token).catch(e=>{if(token===epoch)$('code-pane').textContent=e.message});
  }
  function render(){
    epoch++;
    $('tabs').querySelectorAll('button').forEach(b=>b.setAttribute('aria-current',b.dataset.tab===tab?'page':'false'));
    $('view').innerHTML=({overview,workloads,source:sourcePane,learning,apps,compare})[tab]();
    if(tab==='compare' && $('cohort')){
      for(const id of ['cohort','pairjob','pairmetric'])$(id).onchange=()=>{
        if(id==='cohort'){comparisonPanel=$(id).value;comparisonJob='all'}
        if(id==='pairjob')comparisonJob=$(id).value;
        if(id==='pairmetric')comparisonMetric=$(id).value;
        render();$(id).focus({preventScroll:true});
      };
    }
    if(tab==='learning'&&$('replay-limit')){
      $('replay-limit').oninput=()=>{replayJobs=Number($('replay-limit').value);drawReplay()};
      drawReplay();
    }
    if (tab==='workloads' && $('group')){
      $('group').onchange=()=>{currentGroup=$('group').value;render()};
      $('sort').onchange=()=>{sort=$('sort').value;render()};
    }
    if(tab==='source'){
      setupPair();
      refreshCode();
      if($('attach'))$('attach').onclick=()=>$('archive').click();
      let candidates=[],timer;
      function matches(){
        const q=$('symbol').value;
        candidates=app.rank(q);
        $('matches').innerHTML=candidates.length?candidates.map((c,i)=>block(c.row?.[0]||c.path,c.row?.[1]||(c.dependency?'Kbuild dependency':c.release?'release file':'build file'),'match',i)).join(''):
          q.trim()?'<p style="padding:12px 0">No indexed source matches this text.</p>':'';
      }
      $('symbol').oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>{if(tab==='source')matches()},110)};
      $('lookup').onsubmit=e=>{e.preventDefault();matches();if(candidates.length===1 || candidates.length && candidates[0].score<0 && candidates[0].score<candidates[1].score)goSource(candidates[0].path,candidates[0].row?.[2])};
      $('matches').onclick=e=>{
        const k=e.target.closest('[data-match]')?.dataset.match;
        if(k!=null){const target=candidates[Number(k)];goSource(target.path,target.row?.[2])}
      };
      $('download').onclick=()=>{
        if(!code)return;
        const u=URL.createObjectURL(new Blob([code],{type:'application/octet-stream'}));
        const link=document.createElement('a');link.href=u;link.download=selectedKey;link.click();
        setTimeout(()=>URL.revokeObjectURL(u),3000);
      };
    }
  }
  function goSource(path,line=0,patch=false){
    if(!path&&!patch){notify('No source mapping for this entry.',true);return}
    tab='source';codePath=path;currentLine=line||0;displayAll=false;diff=patch;
    render();$('tabs').scrollIntoView({block:'start'});
  }
  function timeline(a){
    const lines=a.rows.map((r,i)=>{
      const name=`<b>${esc(r.build)}</b><small>${esc(data.builds[r.build].arch==='arm64'?'Arm64':data.builds[r.build].arch==='riscv64'?'RISC-V':'x86-64')}</small>`;
      const outcome=`<strong class="result-${r.state}">${esc(r.status)}</strong>`;
      const answer=r.actual?`<button type="button" class="link" data-reply="${i}" aria-label="Open verified location in ${esc(r.build)}">${esc(r.actual)} <span aria-hidden="true">↗</span></button>`:'—';
      const noun=a.unit==='line'?'source rule':'vote';
      const detail=r.voters.length?`<details><summary>${r.voters.length} earlier ${noun}${r.voters.length===1?'':'s'}</summary>
        ${r.voters.map(v=>`<div>${esc(v.key)} · ${esc(v.path)}</div>`).join('')}</details>`:'';
      return `<div class="path-step" data-state="${r.state}"><div>${name}</div><div>${outcome}</div>
        <div class="path-vote"><span>${esc(r.prediction||'—')}</span>${detail}</div><div class="path-verified">${answer}</div></div>`;
    });
    return `<div class="path-run"><div class="path-step path-head"><span>Build</span><span>Outcome</span><span>${a.unit==='line'?'Predicted entry':'Predicted file'}</span><span>Verified location</span></div>${lines.join('')}</div>`;
  }
  function save(name,bytes){
    const url=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'}));
    const link=document.createElement('a');link.href=url;link.download=name;link.click();
    setTimeout(()=>URL.revokeObjectURL(url),5000);
  }
  async function verifiedBytes(path,h){
    if(!sources)sources=JSON.parse($('sources').textContent);
    let bytes;
    if(Object.hasOwn(sources,h))bytes=await inflate(sources[h]);
    else{
      if(!data.compact||!app.releasePath(path))throw new Error('Missing source snapshot.');
      if(!releaseArchive)throw new Error('Attach the release archive in Source to save this file.');
      const r=await releaseArchive.read(path);
      if(r.link!=null||r.sha!==h)throw new Error('Archive source differs from the matching builds.');
      bytes=r.bytes;
    }
    if(await sha(bytes)!==h)throw new Error('Shared source verification failed.');
    return bytes;
  }
  function setupPair(){
    const a=$('before-files'),b=$('after-files'),start=$('compare-files'),area=$('paired-versions');
    if(!a||!b||!start||!area)return;
    a.onchange=b.onchange=()=>{
      area.replaceChildren();
      area.onclick=null;
      start.disabled=!a.files.length||!b.files.length;
    };
    async function hashes(input){
      const out=[];
      for(const f of input.files){
        if(f.size>512*1024*1024)throw new Error('Use the Node tool for files over 512 MiB.');
        out.push(await sha(await f.arrayBuffer()));
      }
      return out;
    }
    start.onclick=async()=>{
      a.disabled=b.disabled=start.disabled=true;
      area.textContent='Comparing the hashes and the source locations…';
      area.onclick=null;
      try{
        const proof=app.compareSources(await hashes(a),await hashes(b));
        if(!area.isConnected)return;
        const {before,after,changed,identical,panels}=proof;
        const effect=panels.map(m=>`<p>${esc(m.title||data.matched?.panels[m.panel]||m.panel)} · ${m.pairs} matched pairs · kernel cost ${m.kernelCostPct.toFixed(2)}% · total cost ${m.totalCostPct.toFixed(2)}%</p>`).join('');
        area.innerHTML=`<div class="actions"><strong>${fmt(changed.length)} changed · ${fmt(identical)} identical</strong>
          <button type="button" class="quiet" data-exportpair="1">Save comparison</button></div>
          <p class="mono">${esc(before.candidates.join(', '))} → ${esc(after.candidates.join(', '))}</p>
          ${effect}
          <p class="note">Only paths with verified versions on both sides can be compared. ${fmt(proof.beforeOnly.length)} paths mapped only before and ${fmt(proof.afterOnly.length)} only after. A missing mapping does not establish a deletion. Any measured cost refers to the entire build pair.</p>
          ${changed.map((r,i)=>`<div class="pair-source"><b>${esc(r.path)}</b>
              ${button('Save before · '+r.before.slice(0,10),'pairbefore',i)}
              ${button('Save after · '+r.after.slice(0,10),'pairafter',i)}</div>`).join('')}
          <div class="note mono" id="pair-check"></div>`;
        area.onclick=async e=>{
          const btn=e.target.closest('button');if(!btn)return;
          if(btn.dataset.exportpair){save('binary-comparison.json',JSON.stringify(proof,null,2)+'\n');return}
          const side=btn.hasAttribute('data-pairbefore')?'before':'after';
          const item=changed[Number(btn.dataset['pair'+side])];
          if(!item)return;
          const status=area.querySelector('#pair-check');
          btn.disabled=true;
          try{
            const bytes=await verifiedBytes(item.path,item[side]);
            if(!btn.isConnected)return;
            save(side+'-'+item.path.split('/').pop(),bytes);
            status.textContent='Verified '+side+' · SHA-256 '+item[side];
          }catch(err){status.textContent=err.message}
          finally{btn.disabled=false}
        };
      }catch(err){area.textContent=err.message}
      finally{a.disabled=b.disabled=start.disabled=false}
    };
  }
  function showSharedSources(hashes,pane){
    const proof=app.commonSources(hashes);
    const {files,candidates}=proof;
    pane.innerHTML=`<section class="shared-files">
      <div class="actions"><strong>${fmt(files.length)} shared source ${files.length===1?'file':'files'}</strong>
      <button type="button" class="quiet" data-saveproof="1">Save evidence</button></div>
      <p>Every listed path has the same SHA-256 in all ${candidates.length} matching builds. The same input binary has a function mapped there in each build. The current build selection stays unchanged.</p>
      ${files.length?'<input class="field" type="search" placeholder="Filter paths" aria-label="Filter shared source paths"><div class="shared-count note"></div><div class="reply-grid"></div>':''}
      <div class="note mono" role="status"></div></section>`;
    const status=pane.querySelector('[role=status]');

    pane.querySelector('[data-saveproof]').onclick=()=>{
      save('shared-source.json',JSON.stringify({release:data.release,...proof},null,2)+'\n');
    };
    if(!files.length)return;
    const input=pane.querySelector('input'),grid=pane.querySelector('.reply-grid');
    input.oninput=()=>{
      const value=input.value.toLowerCase().trim();
      const rows=files.filter(f=>f.path.toLowerCase().includes(value));
      pane.querySelector('.shared-count').textContent='Showing '+Math.min(8,rows.length)+' of '+fmt(rows.length)+' matching paths';
      grid.innerHTML=rows.slice(0,8).map(f=>block(f.path,'Save file · '+f.sha256.slice(0,12),'savecommon',f.path)).join('');
      status.textContent='';
    };
    grid.onclick=async e=>{
      const item=e.target.closest('[data-savecommon]');
      if(!item||item.disabled)return;
      const file=files.find(f=>f.path===item.dataset.savecommon);
      if(!file)return;
      item.disabled=true;
      try{
        status.textContent='Verifying '+file.path;
        const bytes=await verifiedBytes(file.path,file.sha256);
        if(!item.isConnected)return;
        save(file.path.split('/').pop(),bytes);
        status.textContent='Verified '+file.path+' · SHA-256 '+file.sha256;
      }catch(error){status.textContent=error.message}
      finally{item.disabled=false}
    };
    input.oninput();
  }
  const transcript=[];
  let companion=null;
  function ask(q,recall){
    if(!q.trim())return;
    $('ask').value=q;
    const old=app.b.id;
    const a=recall?app.resume(recall):app.answer(q);
    if(!recall){
      if(transcript.length>=40)transcript.shift();
      transcript.push({question:q,answer:{...a,build:app.b.id},image:app.b.image,ledger:app.b.ledger});
    }
    if(old!==app.b.id){currentLine=0;codePath='';diff=false;updateHeader();render()}
    pendingRows=a.rows;
    const links=a.rows.map((r,i)=>block(r.label,r.value,(r.source?.[1]||r.path||r.job||r.build||r.area||r.ask)?'reply':null,i)).join('');
    const path=a.source?.[1]||a.path;
    const symbol=a.source?.[0];
    const controls=(symbol&&app.b.pathModel&&['location','source','comparison'].includes(a.kind)?
      button('File predictions','ask','Path history for '+symbol+' in '+(a.source[5]||'vmlinux'))+
      (data.lineTransfer?button('Entry predictions','ask','Line history for '+symbol+' in '+(a.source[5]||'vmlinux')):''):'')+
      (a.kind==='identity'&&a.evidence?.status==='shared'?button('Add a matching file','companion',a.evidence.hashes.join(' '))+button('View shared sources','sharedfiles','open'):'')+
      (a.kind==='timeline'?button('Export history','savehistory',a.symbol)+
        (data.lineTransfer?button(a.unit==='line'?'File history':'Entry history','ask',
          (a.unit==='line'?'Path':'Line')+' history for '+a.symbol+' in '+(a.module||'vmlinux')):''):'')+
      (path?button('Open source →','open-current',path):'')+
      (a.kind==='dependencies' && app.readers(a.title).length?button('Export dependencies','readers',a.title):'')+
      (a.kind==='matched'?button('Open comparisons','tab','compare'):'')+
      (a.kind==='workload'?button('Inspect workload','job',a.id):'')+
      (a.kind==='learning'?button('View model','tab','learning'):'')+
      (a.kind==='apps'||a.kind==='extra'?button('Application results','tab','apps'):'')+
      (a.kind==='patch'||(a.kind==='overview'&&app.b.patch)?button('Show patch','diff',app.b.id):'');
    $('response').hidden=false;
    $('response').innerHTML=`<button class="close quiet" id="dismiss">Close ×</button>
      <div class="reply-title">${a.kind==='identity'?'Binary lookup':a.kind==='formatter'?'Standalone x86-64 CPU test':a.kind==='substitution'?'Five x86-64 kernels':a.kind==='collectors'?'Node Exporter':esc(app.b.title)} · ${esc(a.kind)}</div><h2>${esc(a.title)}</h2>
      ${a.text.map(empty).join('')}${controls?`<div class="actions">${controls}</div>`:''}
      ${a.kind==='timeline'?timeline(a):links?`<div class="reply-grid">${links}</div>`:''}
      <details class="conversation"><summary>Recent questions · ${transcript.length}</summary>
        ${transcript.map((x,i)=>block(x.question,x.answer.build,'revisit',i)).reverse().join('')}
        <div class="actions">${button('Save answers','conversation','save')+button('Clear history','conversation','clear')}</div>
        <p class="footnote">Up to 40 answers stay in this tab until you close it or clear the history. The download includes build identities and no binaries.</p>
      </details>`;
    const sharedButton=$('response').querySelector('[data-sharedfiles]');
    if(sharedButton){
      const pane=document.createElement('div');
      sharedButton.closest('.actions').after(pane);
      pane.hidden=true;
      sharedButton.setAttribute('aria-expanded','false');
      sharedButton.onclick=()=>{
        try{
          if(!pane.firstChild)showSharedSources(a.evidence.hashes,pane);
          pane.hidden=!pane.hidden;
          sharedButton.textContent=pane.hidden?'View shared sources':'Hide shared sources';
          sharedButton.setAttribute('aria-expanded',String(!pane.hidden));
        }catch(error){notify(error.message,true)}
      };
    }
    $('dismiss').onclick=()=>$('response').hidden=true;
    if(path)$('response').querySelector('[data-open-current]').onclick=()=>goSource(path,a.source?.[2]||a.line);
    if($('response').getBoundingClientRect().top<0)$('response').scrollIntoView({block:'start'});
  }
  // Keep the selected label readable on narrow screens. The revision number
  // matches the history list and the full title remains in the build details.
  const buildNames=new Map(Object.entries({
    base:'Original Linux',mib:'Network rows',digits:'Single digits',smaps:'Memory reports',
    filemap:'File mappings',batch:'Page batches',stack:'Reporting edits',coverage:'Coverage',
    guided:'Profile guided',locality:'Inlining',armbase:'Arm64 original',plainbase:'Hooks off',
    vmlookup:'Page lookups',armstack:'Arm64 edits',tuned:'Combined edits',refreshcov:'New training',
    adapted:'New feedback',plainopt:'Hooks off tuned',broadbase:'Wide x86 base',
    broadstack:'Wide x86 edits',broadpilot:'Wide x86 pilot',broadcov:'Wide x86 profile',
    broadopt:'Wide x86 tuned',zpages:'Zram driver',joint:'Tuned with zram',
    pairwrite:'Paired write',reportpair:'Paired reports',armplus:'Wide Arm base',
    armplusstack:'Wide Arm edits',rvbase:'RISC-V base',rvstack:'RISC-V edits',fieldmix:'Mixed formatter'
  }));
  $('build').innerHTML=data.ids.map(k=>{
    const b=data.builds[k], label=String(b.order).padStart(2,'0')+' · '+(buildNames.get(k)||k);
    return `<option value="${esc(k)}" title="${esc(b.title)}" ${k===data.default?'selected':''}>${esc(label)}</option>`;
  }).join('');
  if(data.lineTransfer){
    const chip=document.createElement('button');
    chip.type='button';
    chip.textContent='Follow a source line';
    chip.dataset.ask='Line history for seq_put_decimal_ull_width in vmlinux';
    document.querySelector('.chips').append(chip);
  }
  $('build').onchange=()=>choose($('build').value);
  $('form').onsubmit=e=>{e.preventDefault();ask($('ask').value)};
  $('inspect').onclick=()=>$('inspect-body').hidden=!$('inspect-body').hidden;
  $('archive').onchange=async()=>{
    const f=$('archive').files[0];if(!f||!data.library)return;
    try{
      notify('Checking the release index…');
      const info=JSON.parse(decode(await inflate($('library').textContent)));
      releaseArchive=await ReleaseSource(f,info,data.releaseHash);
      notify('Connected '+data.release+'. Each requested file is checked locally.');
      if(tab==='source')render();
    }catch(e){notify(e.message,true)}
    finally{$('archive').value=''}
  };
  $('identify').onclick=()=>{companion=null;$('binary').click()};
  $('binary').onchange=async()=>{
    const files=Array.from($('binary').files); if(!files.length)return;
    $('identify').disabled=true;
    const hashes=companion||[];companion=null;
    try{
      for(const [n,f] of files.entries()){
        if(f.size>512*1024*1024)throw new Error('Use the Node tool to hash artifacts over 512 MiB.');
        notify('Computing SHA-256 locally · '+(n+1)+' / '+files.length);
        hashes.push(await sha(await f.arrayBuffer()));
      }
      const info=app.identifySet(hashes),list=info.matches;
      if(info.status==='unique'){
        choose(list[0].id);
        const one=info.hashes.length===1;
        notify('Verified '+(one?list[0].artifacts[0].part:info.hashes.length+' files')+' for '+app.b.title+
          ' · '+(one?info.hashes[0]:list[0].artifacts.map(m=>m.part).join(' + ')));
      }else if(info.status==='shared'){
        notify((info.hashes.length===1?'This binary is':'The file set is')+' shared by '+list.length+' builds.'+
          (info.next?' Next file to check · '+info.next.part:' Choose one of the matching source contexts.'));
        ask(info.hashes.join(' '));
      }else{
        $('response').hidden=true;
        notify((info.status==='unknown'?'Unknown binary · '+info.unknown.join(' '):'No recorded build contains all these files')+
          '. No source or prediction was assigned. The view below remains on '+app.b.title+'.',true);
      }
    }catch(err){notify(err.message,true)}
    finally{$('binary').value='';$('identify').disabled=false}
  };
  document.addEventListener('click',e=>{
    const b=e.target.closest('button');if(!b)return;
    const d=b.dataset;
    if(d.savehistory){
      const record={release:data.release,symbol:d.savehistory,rows:pendingRows};
      const url=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:'application/json'}));
      const link=document.createElement('a');link.href=url;
      link.download=(pendingRows[0]?.unit==='line'?'line':'path')+'-history-'+d.savehistory+'.json';link.click();
      setTimeout(()=>URL.revokeObjectURL(url),3000);return;
    }
    if(d.readers){
      const rows=app.readers(d.readers);
      if(!rows.length)return;
      const record={build:app.b.id,image:app.b.image,dependencyGraph:app.b.deps.graph,input:d.readers,readers:rows};
      const url=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:'application/json'}));
      const link=document.createElement('a');link.href=url;link.download='kbuild-'+app.b.id+'-'+d.readers.split('/').pop()+'.json';link.click();
      setTimeout(()=>URL.revokeObjectURL(url),3000);return;
    }
    if(d.revisit!=null){
      const entry=transcript[Number(d.revisit)];
      if(entry)ask(entry.question,entry.answer);
      return;
    }
    if(d.conversation==='save'){
      const u=URL.createObjectURL(new Blob([JSON.stringify({release:data.release,questions:transcript},null,2)],{type:'application/json'}));
      const link=document.createElement('a');link.href=u;link.download='kernel-lens-answers.json';link.click();
      setTimeout(()=>URL.revokeObjectURL(u),3000);return;
    }
    if(d.conversation==='clear'){
      transcript.length=0;pendingRows=[];$('response').hidden=true;$('response').replaceChildren();
      app.select(app.b.id);$('ask').value='';notify('Question history cleared.');return;
    }
    if(d.pair){comparisonKey=d.pair;render();document.querySelector('[data-pair="'+d.pair+'"]').focus({preventScroll:true});return}
    if(d.savepair){
      const panel=data.matched.comparisons.find(t=>t.build===d.savepair&&t.panel===comparisonPanel);
      const details=comparisonJob==='all'?panel.estimates:panel.groups[comparisonJob]||panel.jobs[comparisonJob];
      const output={ledger:data.ledger,build:panel.build,reference:panel.reference,image:data.builds[panel.build].image,
              baselineImage:data.builds[panel.reference].image,arch:panel.arch,panel:panel.panel,job:comparisonJob,
              metric:comparisonMetric,measurement:'Guest instructions under QEMU. Negative cost means fewer instructions.',
              before:panel.base,after:panel.changes,effect:details[comparisonMetric]};
      const url=URL.createObjectURL(new Blob([JSON.stringify(output,null,2)],{type:'application/json'}));
      const link=document.createElement('a');link.href=url;link.download=`matched-${panel.build}-${panel.panel}-${comparisonJob}.json`;
      link.click();setTimeout(()=>URL.revokeObjectURL(url),3000);return;
    }
    if(d.appbuild){choose(d.appbuild);tab='apps';render();return}
    if(d.ask){ask(d.ask);$('response').scrollIntoView({block:'start'});return}
    if(d.tab){tab=d.tab;if(tab==='compare')comparisonKey='';render();if(!b.closest('nav'))$('tabs').scrollIntoView({block:'start'});return}
    if(d.revision){if(tab==='compare')tab='overview';choose(d.revision);render();window.scrollTo(0,0);return}
    if(d.file)return goSource(d.file);
    if(d.diff)return goSource(app.b.changed[0],0,true);
    if(d.companion&&!$('identify').disabled){companion=d.companion.split(' ');$('binary').click();return}
    if(d.savejoint&&data.joint){
      const bytes=new Blob([JSON.stringify({ledger:data.ledger,build:app.b.id,...data.joint},null,2)],{type:'application/json'});
      const url=URL.createObjectURL(bytes);
      const link=document.createElement('a');link.href=url;link.download='kernel-and-zram.json';link.click();
      setTimeout(()=>URL.revokeObjectURL(url),10000);
      return;
    }
    if(d.savezram&&data.zram){
      const output={ledger:data.ledger,build:app.b.id,...data.zram};
      const url=URL.createObjectURL(new Blob([JSON.stringify(output,null,2)],{type:'application/json'}));
      const link=document.createElement('a');link.href=url;link.download='zram-comparison.json';link.click();
      setTimeout(()=>URL.revokeObjectURL(url),5000);
      return;
    }
    if(d.toggle){diff=!diff;render();return}
    if(d.all){displayAll=!displayAll;refreshCode();return}
    if(d.reply!=null){
      const r=pendingRows[Number(d.reply)];
      if(r.ask){if(r.build)choose(r.build);ask(r.ask);return}
      if(r.build && r.source?.[1]){choose(r.build);return goSource(r.source[1],r.source[2])}
      if(r.source?.[1])return goSource(r.source[1],r.source[2]);
      if(r.area)return ask('Release inventory for '+r.area);
      if(r.path){if(r.build)choose(r.build);return goSource(r.path)}
      if(r.job)return focusJob(r.job);
      if(r.build){choose(r.build);return}
    }
    if(d.job)return focusJob(d.job);
    if(d.evidence){currentJob=d.evidence;render();if(innerWidth<980)$('weights').scrollIntoView({block:'start'});return}
  });
  function focusJob(n){
    if(!job[n] || job[n].split==='control')return;
    currentJob=n;
    if(currentGroup!=='all' && currentGroup!==job[n].group && currentGroup!==job[n].split)currentGroup='all';
    tab='workloads';render();
    const target=innerWidth<980?$('job-detail'):$('tabs');
    target?.scrollIntoView({block:'start'});
  }
  updateHeader();render();$('main').hidden=false;$('loading').hidden=true;
})().catch(e=>{document.getElementById('loading').textContent='Could not open the evidence. '+e.message});
