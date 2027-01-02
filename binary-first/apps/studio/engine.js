/* Offline numerical inference and static C recovery. No native code is executed here. */
const bytes = text => Uint8Array.from(atob(text), s => s.charCodeAt(0));
const fixedData = bytes(DATA.fixed), pipeData = bytes(DATA.pipe), previousData = bytes(DATA.previous);
const encoder = new TextEncoder(), decoder = new TextDecoder();
const hex = a => Array.from(a, n => n.toString(16).padStart(2, '0')).join('');
const sha = async a => hex(new Uint8Array(await crypto.subtle.digest('SHA-256', a)));
const view = a => new DataView(a.buffer, a.byteOffset, a.length);
const u32 = (a, i) => view(a).getUint32(i, true);
function need(value, why='This prompt is outside the supported grammar.') {
  if (!value) throw Error(why);
}
function fixed(text) {
  for (let r=0; r<5; ++r) {
    const start = r*336, width = u32(fixedData,start);
    let pos=0, bits=[];
    for (let k=0; k<5; ++k) {
      let ok=false;
      for (let j=0; j<2; ++j) {
        const off=start+16+(2*k+j)*32;
        const word=decoder.decode(fixedData.slice(off+1,off+1+fixedData[off]));
        if (text.startsWith(word,pos)) { pos+=word.length; bits.push(j); ok=true; break; }
      }
      if (!ok) break;
    }
    if (bits.length!==5) continue;
    let literal='';
    if (u32(fixedData,start+8)) {
      need(/^: [ -~]{1,63}$/.test(text.slice(pos)),'Use a colon, one space and 1–63 printable ASCII characters.');
      literal=text.slice(pos+2);
    } else need(pos===text.length);
    const model=view(fixedData), raw=new Uint8Array(width);
    const offset=u32(fixedData,start+4)-4096;
    for (let i=0;i<width;i++) {
      const at=offset+(i>>3)*96+2*(i%8);
      let q=model.getInt16(at,true);
      for (let j=0;j<5;j++) q+=(2*bits[j]-1)*model.getInt16(at+16*(j+1),true);
      need(q%2===0 && q>=0 && q<=510,'Invalid numerical prediction.');
      raw[i]=q/2;
    }
    if (literal) {raw[4096]=literal.length;raw.set(encoder.encode(literal),4097);}
    return raw;
  }
  throw Error('Choose a tool above and use the exact phrases shown below.');
}

const words=[];
for(let p=4624;pipeData[p];p+=192){
  words.push({p,token:decoder.decode(pipeData.slice(p+1,p+1+pipeData[p])),kind:pipeData[p+31]});
}
function project(target,at,row,n,table) {
  const features=[1,n&255,(n>>>8)&255,(n>>>16)&255,n>>>24];
  const model=view(table), block=[];
  for(let k=0;k<16;k++){
    let y=0;
    for(let j=0;j<5;j++) y+=features[j]*model.getInt16(row.p+32+j*32+k*2,true);
    need(y>=0 && y<=255);
    block.push(y);
  }
  const size=block.pop();
  need(size>=1 && size<=15 && at+size<=4096);
  target.set(block.slice(0,size),at);
  return at+size;
}
function pipe(text,previous) {
  const matrix=previous?previousData:pipeData;
  const seq=text.split(' | '), raw=matrix.slice(0,4608);
  need(seq.length>=3 && seq.length<=130,'Use one column, 1–128 steps and a final output, separated by “ | ”.');
  let pc=1536;
  seq.forEach((s,i)=>{
    const last=i===seq.length-1;
    const row=words.find(w=>w.kind===2?s===w.token:s.startsWith(w.token));
    need(row && (last?row.kind===2:i===0?row.kind===3:row.kind<2),'Check step '+(i+1)+' against the available phrases.');
    if (last) {
      need(row.p < matrix.length && matrix[row.p]!==0,'This output requires the current table writer.');
      raw.set(matrix.slice(4608,4610),pc);
      project(raw,1488,row,0,matrix);
      return;
    }
    const value=s.slice(row.token.length), n=Number(value);
    need(/^(0|[1-9][0-9]{0,9})$/.test(value) && n<=(i?4294967295:65535) && (row.kind===0||n>0),
         'Check the unsigned decimal value at step '+(i+1)+'. Columns and divisors must be positive.');
    if(i===0) project(raw,1472,row,n,matrix);
    else pc=project(raw,pc,row,n,matrix);
  });
  return raw;
}

function takeOperation(a,p) {
  const code=a[p], n=u32(a,p+1);
  const simple={5:'plus',45:'minus',37:'mask',13:'or',53:'xor'};
  const tests={114:'below',115:'at least',116:'equals',117:'exclude',118:'at most',119:'above'};
  if(code===105 && a[p+1]===192)return ['times',u32(a,p+2),6];
  if(simple[code])return [simple[code],n,5];
  if(code===61 && tests[a[p+5]] && hex(a.slice(p+6,p+9))==='02f9c3')return [tests[a[p+5]],n,9];
  if(code===185) {
    const end=hex(a.slice(p+5,p+11));
    if(end.startsWith('39c80f42c1'))return ['floor',n,10];
    if(end.startsWith('39c80f47c1'))return ['cap',n,10];
    if(n && end==='31d2f7f189d0')return ['mod',n,11];
    if(n && end.startsWith('31d2f7f1'))return ['divide',n,9];
  }
  throw Error('Unrecognized instruction.');
}

async function decodePipe(raw) {
  const col=u32(raw,1474), out=['values','annotate','count','sum','stats','histogram'][u32(raw,1490)];
  need(col>0&&col<65536&&out&&raw[1472]===65&&raw[1473]===185&&raw[1478]===195);
  need(raw[1488]===65&&raw[1489]===186&&raw[1494]===195);
  const clean=raw.slice(), steps=[], spans=[[1472,7,'column '+col],[1488,7,'output '+out]];
  clean.fill(0,1472,1479);clean.fill(0,1488,1495);
  let p=1536;
  while(raw[p]!==248||raw[p+1]!==195){
    need(steps.length<128);
    const [name,value,n]=takeOperation(raw,p);
    steps.push([name,value]);
    spans.push([p,n,name+' '+value]);
    p+=n;
  }
  clean.fill(0,1536,p+2);
  const base=await sha(clean),previous=base===DATA.base.pipe && u32(raw,1490)<4;
  need(steps.length && (previous||base===DATA.tableBase),'Unrecognized TSV runtime.');
  return {key:'pipe',col,out,steps,spans,previous,
          text:['column '+col,...steps.map(x=>x.join(' ')),out].join(' | ')};
}

async function decodeFixed(raw,digest) {
  let options, literal='', key, spans=[];
  if(raw.length===80) {
    options=DATA.policies[digest];need(options,'Unrecognized policy.');
    key='gate';spans=DATA.instructions.map((name,i)=>[i*8,8,name]);
  } else {
    for(const k in DATA.rules) {
      const clean=raw.slice(), rules=DATA.rules[k], fields={}, found=[];
      let valid=true;
      if(k==='find') {
        const n=raw[4096];
        if(!n||n>63)continue;
        const payload=raw.slice(4097,4097+n);
        if(payload.some(x=>x<32||x>126))continue;
        clean.fill(0,4096,4097+n);literal=decoder.decode(payload);
      }
      for(const field in rules) {
        for(const [offset,a,b] of rules[field]){
          const value=hex(raw.slice(offset,offset+a.length/2));
          if((value!==a&&value!==b)||(field in fields&&fields[field]!==Number(value===b))) {
            valid=false;break;
          }
          fields[field]=Number(value===b);
          clean.set(Uint8Array.from(a.match(/../g),pair=>parseInt(pair,16)),offset);
          found.push([offset,a.length/2,field+' = '+fields[field]]);
        }
        if(!valid)break;
      }
      if(valid && await sha(clean)===DATA.base[k]){
        key=k;options=fields;spans=found.sort((a,b)=>a[0]-b[0]);break;
      }
    }
  }
  need(key,'Unrecognized image.');
  if(key!=='find')literal='';
  const text=DATA.language[key].map((pair,i)=>pair[Object.values(options)[i]]).join('')+
             (key==='find'?': '+literal:'');
  return {key,options,literal,text,spans};
}

function statement([op,n]) {
  const simple={plus:'+',minus:'-',times:'*',divide:'/',mod:'%',or:'|',xor:'^',mask:'&'};
  const test={below:'>=',above:'<=',equals:'!=',exclude:'==','at least':'<','at most':'>'};
  if(op in simple)return 'x '+simple[op]+'= '+n+'u;';
  if(op in test)return 'if (compare(x, '+n+'u) '+test[op]+' 0) return 0;';
  need(op==='floor'||op==='cap');
  return 'if (compare(x, '+n+'u) '+(op==='floor'?'<':'>')+' 0) x = '+n+'u;';
}

function cSource(raw,info,digest) {
  const k=info.key, lines=['/* Recovered from '+digest+'. */'];
  if(k==='pipe') {
    lines.push('#define LARGE_IO 1','#define COLUMN '+info.col,'#define OUTPUT '+info.out.toUpperCase());
  } else {
    for(const [key,v] of Object.entries(info.options))lines.push('#define '+key+' '+v);
    if(info.literal)lines.push('static const unsigned char needle[] = {'+
                               [...encoder.encode(info.literal)].join(', ')+'};');
  }
  if(k!=='gate')lines.push(DATA.source.runtime);
  if(k!=='gate'&&k!=='png')lines.push(DATA.source.lines);
  const aggregate=k==='pipe' && ['stats','histogram'].includes(info.out);
  lines.push(aggregate?DATA.source.aggregate:DATA.source[k]);
  let result=lines.join('\n')+'\n';
  if(k==='pipe')result=result.replace('/* RECOVERED OPERATIONS */',info.steps.map(statement).join('\n    '));
  if(k==='gate'){
    const rows=[];
    for(let i=0;i<80;i+=8){
      const op=view(raw).getUint16(i,true).toString(16).padStart(2,'0');
      rows.push('    {0x'+op+', '+raw[i+2]+', '+raw[i+3]+', 0x'+u32(raw,i+4).toString(16).padStart(8,'0')+'u}');
    }
    result=result.replace('/* ADMISSION PROGRAM */',rows.join(',\n'));
  }
  return result;
}

async function predict(text,previous=false) {
  need(text && /^[ -~]+$/.test(text) && text.length<4095,'Use a single line of printable ASCII text.');
  need(window.crypto && crypto.subtle,'Open this saved page locally in Chromium or Firefox to enable checksum verification.');
  const chain=text.startsWith('column ');
  const raw=chain?pipe(text,previous):fixed(text), digest=await sha(raw);
  const info=chain?await decodePipe(raw):await decodeFixed(raw,digest);
  need(info.text===text,'Readback did not match your request.');
  return {raw,digest,info,source:cSource(raw,info,digest)};
}
