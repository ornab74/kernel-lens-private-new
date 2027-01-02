const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const fmt=n=>Math.round(n).toLocaleString('en-US');
const pct=v=>(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(2)+'%';
function child(parent,tag,text,css=''){
  const el=document.createElement(tag);el.textContent=text;if(css)el.className=css;parent.append(el);return el;
}
function btn(parent,label,handler){
  const b=child(parent,'button',label);b.type='button';b.onclick=handler;return b;
}
const names={pipe:'Tables',find:'Search',sort:'Sort',http:'HTTP logs',png:'PNG',gate:'Socket filter'};
const tips={
  pipe:'Read a numeric column from tab-separated rows. This example keeps values of at least 64, rounds bytes up to 64-byte units and prefixes each original row with the result.',
  find:'Scan lines or NUL-separated records. Supply 1–63 printable ASCII characters after the colon and space. The literal stays on a non-executable page.',
  sort:'Order signed 64-bit decimal integers, one per line. The stable radix sort skips uniform byte positions. Up to 2,097,152 values.',
  http:'Read access logs with quoted requests and summarize response counts and bytes by HTTP status or status class. Ranges add the minimum and maximum.',
  png:'Convert a binary P6 image to a lossless PNG. The encoder uses uncompressed DEFLATE blocks. The maximum input size is 64 MiB.',
  gate:'Predict a classic BPF policy for a private Linux datagram socket. This is a data file. Use the checked telemetry runner to attach it to its own socket.'
};
const quick={
  pipe:[['Summary','column 2 | at least 64 | divide 64 | stats'],['Histogram','column 2 | at least 64 | divide 64 | histogram'],['Count large','column 2 | at least 1024 | count'],['Round up','column 2 | plus 63 | divide 64 | times 64 | values']],
  find:[['Print matches','print matching lines ignoring case in 64k blocks: error'],['Count Linux','count matching lines ignoring case in 64k blocks: linux']],
  sort:[['Ascending','sort integers ascending, unique, plain, skip blanks in 4k blocks'],['All rows','sort integers descending, keep repeats, plain, skip blanks in 64k blocks']],
  http:[['Group by class','summarize http by class as tsv with totals, strict in 64k blocks'],['Tolerant CSV','summarize http by status as csv with ranges, skip malformed in 4k blocks']],
  png:[['Color','encode ppm as color png, original, straight, top down in 64k blocks'],['Invert','encode ppm as color png, inverted, mirror, bottom up in 64k blocks']],
  gate:[['Short frames','accept telemetry version 1, 32 bytes, level 2 or higher, devices 1 to 16, events 1 to 8'],['Version 2','accept telemetry version 2, 256 bytes, level 5 or higher, devices 1 to 64, events 1 to 32']]
};
let current='pipe', mode='bytes', completed=null, sequence=0;
const promptBox=$('#prompt');
function setText(text){promptBox.value=text;refresh();}
function choose(k,request=null,previous=false) {
  current=k;$('#grammar').open=false;
  $$('#toolList button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.key===k));
  $('#quick').replaceChildren();
  quick[k].forEach(([name,text])=>btn($('#quick'),name,()=>setText(text)));
  const phrases=$('#phrases');phrases.replaceChildren();
  if(k==='pipe'){
    child(phrases,'p','Start with column 1–65535. Add 1–128 operations with unsigned values up to 4294967295. Use a space, | and a space between steps.');
    child(phrases,'code',words.filter(w=>w.kind<2).map(w=>w.token.trim()).join(' · '));
    child(phrases,'p','Use a positive value for divide and mod. Arithmetic wraps at 32 bits. Finish with values, annotate, count, sum, stats or histogram.');
    child(phrases,'p','Stats prints count, sum, minimum and maximum. Histogram counts each distinct result from 0 through 65,535 in numeric order. A larger result stops the program with status 2.');
  } else {
    child(phrases,'p','Pick one phrase per row. Click a phrase to replace that choice in a valid request.');
    DATA.language[k].forEach((pair,i)=>{
      const row=child(phrases,'div','');
      pair.forEach(word=>btn(row,word.replace(/^, /,'').trim(),()=>{
        let text=completed?completed.info.text:DATA.examples[k], pos=0;
        for(let j=0;j<=i;j++) {
          const before=DATA.language[k][j].find(w=>text.startsWith(w,pos));
          if(i===j)setText(text.slice(0,pos)+word+text.slice(pos+before.length));
          pos+=before.length;
        }
      }));
    });
  }
  if(request!==null){promptBox.value=request;return refresh(true,previous);}
  setText(DATA.examples[k]);
}
function paint(){
  const pane=$('#inspector');pane.replaceChildren();
  $$('.modes button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===mode));
  if(!completed){child(pane,'p','A recognized request will show its native bytes here.','sub');return;}
  const {info,raw,source}=completed;
  if(mode==='bytes') {
    child(pane,'p',info.key==='pipe'?'Hex offsets, decoded steps and the bytes that implement them.':
          info.key==='gate'?'All ten instructions of the decoded socket policy.':
          'Offsets and bytes that determine the selected behavior.','sub');
    for(const [offset,n,label] of info.spans) {
      const row=child(pane,'div','','byte');
      child(row,'span',offset.toString(16).toUpperCase().padStart(4,'0'));
      child(row,'span',label);
      child(row,'span',hex(raw.slice(offset,offset+n)).match(/../g).join(' '));
    }
    if(info.literal)child(pane,'p','Literal at 1001 · '+info.literal,'sub');
  } else if(mode==='c'){
    child(pane,'p','Recovered C for this file. Equivalent behavior can use different algorithms.','sub');
    child(pane,'pre',source,'inspectorText');
  } else {
    const cmd={
      pipe:'./proof-program < input.tsv',
      find:'./proof-program < input.txt',
      sort:'./proof-program < integers.txt',
      http:'./proof-program < access.log',
      png:'./proof-program < input.ppm > result.png',
      gate:'python3 -B telemetry.py proof-filter.cbpf < examples/gate/frames.bin > accepted.bin'
    }[current];
    child(pane,'p','On Linux, save the file in binary-first/apps from a trusted checkout. Verify the digest and read the request before using it.','sub');
    const path=current==='gate'?'proof-filter.cbpf':'proof-program';
    child(pane,'pre','sha256sum '+path+'\npython3 -B app.py read '+path+'\n\n'+
      (current==='gate'?'':'chmod 700 proof-program\n')+cmd,'inspectorText');
    child(pane,'p',current==='gate'?'Input consists of big-endian two-byte lengths followed by the local frames.':
      'Workers require Linux x86-64 with seccomp enabled. The example expects a file in the format named above.','sub');
  }
  pane.scrollTop=0;
}
function pattern(digest){
  const svg=$('#grid'), hexes=digest||'fcc7012398aca334';
  svg.replaceChildren();
  for(let y=0;y<9;y++)for(let x=0;x<14;x++){
    const i=x+y*14, bit=(parseInt(hexes[Math.floor(i/2)%hexes.length],16)>>(i%2*2))&3;
    const c=document.createElementNS('http://www.w3.org/2000/svg','rect');
    for(const [k,v] of Object.entries({x:x*15+2,y:y*14+4,width:10,height:9,rx:1.6,fill:['#dce9dd','#a2c9b2','#499077','#134c41'][bit]}))c.setAttribute(k,v);
    svg.append(c);
  }
}
async function refresh(recovered=false,previous=false){
  const iteration=++sequence, status=$('#status'), text=promptBox.value;
  completed=null;$('#native').disabled=$('#source').disabled=true;
  status.textContent='Checking the request…';
  $('#digest').textContent='';$('#kind').textContent='';$('#size').textContent='';
  const descriptions={
    histogram:'Count each result from 0 to 65,535. Print nonempty bins in order, with one tab between the result and its count. Larger values return status 2.',
    stats:'Print the survivor count, sum, minimum and maximum, separated by tabs. An empty result has zero count and sum and two dashes for the extrema.'
  };
  $('#summary').textContent=current==='pipe' && text!==DATA.examples.pipe?
      (descriptions[text.split(' | ').at(-1)] || 'Select a column, transform each unsigned value in order and choose what to output. Rejected rows stop at the first failed condition.'):tips[current];
  try {
    const prediction=await predict(text,previous);
    if(iteration!==sequence)return;
    need(prediction.info.key===current,'Select '+names[prediction.info.key]+' for this request.');
    completed=prediction;
    status.dataset.error='false';status.textContent=recovered===true?'✓  Recovered the request and C from this file':'✓  Decoded request matches your prompt';
    if(prediction.info.previous)status.textContent='✓  Recovered the earlier table program. Editing uses the current writer.';
    $('#native').disabled=$('#source').disabled=false;
    $('#digest').textContent=prediction.digest;
    $('#native').textContent=current==='gate'?'Download BPF ↓':'Download ELF ↓';
    $('#size').textContent=fmt(prediction.raw.length)+' native bytes  ·  '+fmt(encoder.encode(prediction.source).length)+' bytes of C';
    $('#kind').textContent=current==='gate'?'Classic BPF':current==='pipe'?prediction.info.steps.length+' steps · ELF64':'ELF64 · x86-64';
    pattern(prediction.digest);
  } catch(error) {
    if(iteration!==sequence)return;
    status.dataset.error='true';status.textContent=error.message;
  }
  paint();
}
function download(c){
  if(!completed||completed.info.text!==promptBox.value)return;
  const url=URL.createObjectURL(new Blob([c?completed.source:completed.raw],{type:c?'text/plain':'application/octet-stream'}));
  const el=document.createElement('a');el.href=url;
  el.download=(current==='gate'?'proof-filter':'proof-program')+(c?'.c':current==='gate'?'.cbpf':'');
  document.body.append(el);el.click();el.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
for(const [k,title] of Object.entries(names))btn($('#toolList'),title,()=>choose(k)).dataset.key=k;
$('#reset').onclick=()=>choose(current);
$('#open').onclick=()=>$('#image').click();
$('#image').onchange=async event=>{
  const file=event.target.files[0];event.target.value='';
  if(!file)return;
  const id=++sequence;
  completed=null;$('#native').disabled=$('#source').disabled=true;
  $('#digest').textContent='';$('#kind').textContent='';$('#size').textContent='';paint();
  try{
    need(file.size===80||file.size===4608);
    const raw=new Uint8Array(await file.arrayBuffer()), digest=await sha(raw);
    let info;
    if(raw.length===4608){
      try{info=await decodePipe(raw);}catch(_){info=await decodeFixed(raw,digest);}
    }else info=await decodeFixed(raw,digest);
    const check=await predict(info.text,info.previous);
    need(check.raw.length===raw.length&&check.raw.every((v,i)=>v===raw[i]));
    if(id!==sequence)return;
    mode='c';await choose(info.key,info.text,info.previous);
  }catch(_){
    if(id!==sequence)return;
    $('#status').dataset.error='true';
    $('#status').textContent='File not recognized. Choose a revised ELF or a ten-instruction filter saved by this studio.';
  }
};
promptBox.addEventListener('input',refresh);
$('#native').onclick=()=>download(false);$('#source').onclick=()=>download(true);
$$('.modes button').forEach(b=>b.onclick=()=>{mode=b.dataset.mode;paint();});
choose('pipe');

let phase='create';
const groups={primary:'All 80 prompts',find:'Search',sort:'Sort',http:'HTTP logs',png:'PNG',pipe:'Table queries'};
for(const [k,title] of Object.entries(groups))child($('#group'),'option',title).value=k;
function plot(){
  const g=STATS.first[$('#group').value];
  const methods={model:'Native',gcc:'GCC -O2',tcc:'TinyCC'};
  $('#costTitle').textContent={create:'File creation',first:'First checked result',run:'Program execution'}[phase];
  $('#nobs').textContent=g.prompts+' prompts';
  $$('.segments button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.time===phase));
  const max=Math.max(...Object.keys(methods).map(m=>g.median[m][phase]));
  const pane=$('#durations');pane.replaceChildren();
  for(const [m,label] of Object.entries(methods)){
    const value=g.median[m][phase], row=child(pane,'div','','measure');
    child(row,'span',label);child(child(row,'div','','rail'),'i','').style.width=(100*value/max)+'%';
    child(row,'b',(value/1e6).toFixed(value<1e6?3:2)+' ms');
  }
  $('#costNote').textContent='Median of prompt medians on a pinned host CPU. '+{
    create:'Compilers start with prepared C. A resident encoder with parsed inputs took '+(g.median.encoder.create/1e6).toFixed(3)+' ms. Fitting and recovery are excluded.',
    first:'This includes file creation, one execution and checking against a prepared answer.',
    run:'Launch and stream processing only. The C references may use different algorithms.'
  }[phase];
}
$('#group').onchange=plot;
$$('.segments button').forEach(b=>b.onclick=()=>{phase=b.dataset.time;plot();});
plot();
$('#genRate').textContent=fmt(STATS.batch.create.per_second);
$('#saveRate').textContent=fmt(STATS.batch.checked.per_second);
$('#hostBundle').textContent=STATS.fresh.speedup.toFixed(2)+'×';
$('#vmBundle').textContent=pct(STATS.guest.total.change);
$('#versionNote').textContent='Revised vs original across six new workloads. Speed is the paired ratio of summed host execution times. Kernel instructions alone changed by '+pct(STATS.guest.kernel.change)+'. The ARM64 symbol report ran '+STATS.symbols.toFixed(2)+'× as fast as before. On the original 16 table queries, the revised version beat the GCC rebuild on '+STATS.pipeWins+' of 16.';
const tableStudy=STATS.table;
$('#tableRatio').textContent=tableStudy.primary.second.median.ratio.toFixed(2)+'×';
$('#tableWins').textContent=tableStudy.primary.gcc.wins+' / '+tableStudy.primary.gcc.workloads;
$('#tableNote').textContent='The current table writer beat the GCC rebuild on '+tableStudy.all.gcc.wins+' of '+tableStudy.all.gcc.workloads+' jobs. It won '+tableStudy.aggregate.gcc.wins+' of the six new aggregate cases. Across all 31 jobs the paired ratio of summed times was '+tableStudy.all.gcc.bundle.ratio.toFixed(3)+'× relative to GCC at -O2.';
for(const key of ['nginx','0','10','25','50','75','90','100'])child($('#rate'),'option',key==='nginx'?'Nginx errors':key+'% rejected').value=key;
function impact(){
  const item=STATS.sockets[$('#rate').value], rows=item.single.compact_vs_none;
  $('#received').textContent=fmt(item.packets)+' offered';
  $('#track i').style.width=(100*item.retained/item.packets)+'%';
  $('#admitted').textContent=fmt(item.retained)+' delivered';
  $('#rejected').textContent=fmt(item.packets-item.retained)+' dropped';
  const target=$('#impact');target.replaceChildren();
  for(const [key,title] of [['kernel','guest kernel instructions'],['host_ns','host elapsed time']]){
    const el=child(target,'div','');
    child(el,'strong',pct(rows[key].change),rows[key].change>0?'more':'');child(el,'span',title);
  }
  $('#kernelNote').textContent='Change vs userspace-only validation. Lower is better. The 95% block bootstrap interval for host time runs from '+pct(rows.host_ns.low)+' to '+pct(rows.host_ns.high)+'. Try the 0% rejection case to see the cost of checking valid traffic.';
}
$('#rate').onchange=impact;impact();
$$('[data-doc]').forEach(a=>{a.href='https://github.com/ornab74/kernel-lens-private-new/blob/main/binary-first/apps/'+a.dataset.doc;a.target='_blank';a.rel='noreferrer';});
