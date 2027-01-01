const by=id=>document.getElementById(id);
const label=(id,s)=>{by(id).textContent=s};
const hex=x=>x.toString(16).padStart(2,'0').toUpperCase();
const words=readWords(data);
const lanes=readLanes(data.lanes);
const image=by('image'),ctx=image.getContext('2d'), width=image.width,height=image.height;
const test=new Uint8Array(width*height);
let result=null, active=-1, transformed=null, packed=false;

// Test chart with a full ramp, spherical shading, lines, and every byte value.
function pattern(){
  for(let y=0;y<height;y++) for(let x=0;x<width;x++){
    const u=x/width,v=y/height, fx=(x-334)/113,fy=(y-122)/113;
    const r=Math.hypot(fx,fy), z=Math.sqrt(Math.max(0,1-r*r));
    const spot=Math.exp(-((u-.57)**2/.12+(v-.84)**2/.008));
    let c=38+175*u+15*Math.sin(8*u+3*v)-87*spot;
    if(r<=1){
      const nx=.67*fx-.34*fy+.66*z, ny=.92*fy+.38*fx;
      const t=.6*Math.sin(46*nx+14*ny)+.4*Math.sin(27*ny-21*nx);
      const shade=Math.max(0,-.65*fx-.66*fy+.38*z);
      c=19+194*shade+18*(1-z)+35*t*(.36+.64*z)+45*Math.pow(shade,23);
    }
    if(v>.91) c=Math.floor(u*256);
    if(y===0 && x<256)c=x;
    test[y*width+x]=Math.max(0,Math.min(255,Math.round(c)));
  }
}
function preview(){
  const cut=transformed?Math.round(+by('split').value*width/100):width;
  const frame=ctx.createImageData(width,height);
  for(let j=0;j<test.length;j++){
    const x=j%width;
    const c=x<cut?test[j]:transformed[j];
    const k=4*j;
    frame.data[k]=frame.data[k+1]=frame.data[k+2]=c;
    frame.data[k+3]=255;
  }
  ctx.putImageData(frame,0,0);
  if(cut>0 && cut<width){
    ctx.fillStyle='#102b27';ctx.fillRect(cut-2,0,5,height);
    ctx.fillStyle='#96f2c5';ctx.fillRect(cut,0,2,height);
  }
}
function change(value){
  if(!result || active<0 || value<1 || value>255) return;
  const row=result.clauses[active], input=by('prompt'), p=row.position;
  input.value=input.value.slice(0,p)+String(value)+input.value.slice(p+String(row.value).length);
  render(false);
}
function show(){
  const block=by('rows');
  block.replaceChildren();
  result.clauses.forEach((clause,i)=>{
    const tag=document.createElement(clause.value?'button':'div');
    tag.className='file'+(i===active?' active':'');
    if(clause.value){
      tag.setAttribute('aria-pressed',String(i===active));
      tag.onclick=()=>{active=i;show();by('rows').children[i].focus({preventScroll:true})};
    }
    const offset=document.createElement('small'), name=document.createElement('span'), bytes=document.createElement('code');
    offset.textContent=clause.offset; name.textContent=clause.name;
    clause.raw.forEach((x,j)=>{
      const b=document.createElement('b');
      b.textContent=hex(x);
      if(clause.value && j>=1 && j<=(packed?4:1)) b.className='variable';
      bytes.append(b);
    });
    tag.append(offset,name,bytes);block.append(tag);
  });
  label('size',(result.image.length-(packed?777:515))+' bytes · hex');
  label('detail','Arithmetic starts at byte '+(packed?'772. ':'514. ')+(active<0?
    'These operations take no number.':'Select a row with gold bytes to edit its number.'));
  by('inspector').hidden=active<0;
  by('noNumber').hidden=active>=0;
  label('noNumber','Try “add 37” to change individual bits of a numeric instruction.');
  if(active<0) return;
  const row=result.clauses[active];
  label('operand',(packed?'Bytes '+(row.offset+1)+'–'+(row.offset+4):'Byte '+(row.offset+1))+' · '+row.command);
  label('effect',packed?'One bit changes in each gold byte and in the scalar tail at byte '+(row.tail+1)+
    '. All five copies move together.':'Switch a bit to change its value in the prompt and the file. The eight buttons show each bit’s weight.');
  label('decimal',row.value+' = 0x'+hex(row.value));
  by('number').value=row.value;
  const panel=by('bits');
  panel.replaceChildren();
  for(let k=7;k>=0;k--){
    const btn=document.createElement('button'), weight=document.createElement('small');
    const bit=(row.value>>k)&1;
    btn.className=bit?'one':'';
    btn.textContent=String(bit);
    btn.setAttribute('aria-pressed',String(!!bit));
    btn.setAttribute('aria-label','Bit '+k+', weight '+(1<<k));
    weight.textContent=1<<k;btn.append(weight);
    const next=row.value^(1<<k);
    btn.disabled=!next;
    btn.onclick=()=>{change(next);by('bits').children[7-k]?.focus({preventScroll:true})};
    panel.append(btn);
  }
}
function render(reset){
  const text=by('prompt').value;
  label('length',new TextEncoder().encode(text).length+' / 511');
  try{
    const scalar=words.write(text);
    result=packed?lanes.write(scalar):scalar;
    confirmCurve(text,result.response);
    if(reset || !result.clauses[active]?.value) active=result.clauses.findIndex(c=>c.value);
    transformed=test.map(x=>result.response[x]);
    show();
    label('c',result.c);
    label('status',result.image.length+'-byte Linux executable');
    label('note',result.clauses.map(r=>r.name).join(' → '));
    label('compare','Drag to compare');
  }catch(error){
    result=transformed=null;active=-1;
    by('rows').replaceChildren();
    label('detail',error.message);
    by('inspector').hidden=by('noNumber').hidden=true;
    label('status','No executable created');
    label('size','Waiting for a valid prompt');
    label('note',error.message);
    label('c','Waiting for a valid prompt.');
    label('compare','Original only');
  }
  by('status').className=result?'':'error';
  by('insert').disabled=!result || (by('prompts').value.replace(/\n$/,'').split('\n').length>=256);
  for(const id of ['filter','source','expected','request','split']) by(id).disabled=!result;
  preview();
}
function save(name,content,type='application/octet-stream'){
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([content],{type}));
  a.download=name;
  document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),5000);
}
const presets=[
  ['Soft negative',by('prompt').value],
  ['Contrast','subtract 65 then double'],
  ['Limit highlights','add 83 then subtract 83'],
  ['Invert','invert']
];
for(const [name,text] of presets){
  const b=document.createElement('button');
  b.textContent=name;
  b.onclick=()=>{by('prompt').value=text;render(true)};
  by('examples').append(b);
}
by('prompt').oninput=()=>render(true);
by('number').oninput=()=>change(+by('number').value);
by('split').oninput=preview;
function mode(wide){
  packed=wide;
  by('single').setAttribute('aria-pressed',String(!wide));
  by('packed').setAttribute('aria-pressed',String(wide));
  document.querySelector('.console').classList.toggle('wide',wide);
  for(const id of ['wideTest','vectorWriter','vectorFooter']) by(id).hidden=!wide;
  by('smallTest').hidden=wide;
  label('sourceNote',wide?'The reader checks the 16-pixel arithmetic against the one-pixel tail. Both implementations appear below.':
    'After creating the program, a reader decodes its arithmetic. This function describes one pixel.');
  render(false);
}
by('single').onclick=()=>mode(false);
by('packed').onclick=()=>mode(true);
by('writer').onclick=()=>save('proof-words',words.elf);
by('vectorWriter').onclick=()=>save('proof-lanes',lanes.elf);
by('filter').onclick=()=>save(packed?'filter-16':'filter',result.image);
by('source').onclick=()=>save(packed?'pixel-16.c':'pixel.c',result.c,'text/plain');
by('sample').onclick=()=>save('input.u8',test);
by('expected').onclick=()=>save('expected.u8',transformed);
by('request').onclick=()=>save('prompt.txt',by('prompt').value,'text/plain');
label('context',[...words.table.keys()].filter(k=>!words.table.get(k).size).join(', '));
label('digest',data.digest);
label('vectorDigest',data.lanes.digest);
pattern();
render(true);
