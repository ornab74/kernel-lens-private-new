/* Bounded independent preview. Values are 64-bit integers, strings are interned byte vectors. */
'use strict';
const ProofPreview = (() => {
  const latin = u => Array.from(u, b=>String.fromCharCode(b)).join('');
  const bytes = s => Uint8Array.from(s,c=>c.charCodeAt(0));
  const space = c => c===32 || (c>=9 && c<=13);
  function fail(reason) {throw new Error(reason);}
  function run(program, raw, pending=false) {
    if(raw.length>16384) fail('The offline preview accepts at most 16 KiB.');
    const input = latin(raw), plan=program.actions, slots=Array(256).fill(0n);
    const tables=Array.from({length:16},()=>new Map());
    const strings=program.texts.map(s=>latin(new TextEncoder().encode(s)));
    const ids=new Map(strings.map((s,i)=>[s,BigInt(i)]));
    const cmp={je:(a,b)=>a===b, jne:(a,b)=>a!==b, jlt:(a,b)=>a<b, jle:(a,b)=>a<=b,
               jgt:(a,b)=>a>b, jge:(a,b)=>a>=b};
    let cur=0, pc=0, output='', cells=0, units=12000000;
    const flush=[];
    function spend(n){
      units -= n;
      if(units<0) fail('This example exceeds the preview work limit. Use the Linux program for larger data.');
    }
    function intern(s) {
      spend(1+s.length);
      if(!ids.has(s)) {
        const id=BigInt(strings.length);
        strings.push(s); ids.set(s,id);
      }
      return ids.get(s);
    }
    function text(id){
      if (id<0n || id>=strings.length) fail('Invalid text handle.');
      const s=strings[Number(id)];
      spend(s.length);
      return s;
    }
    function write(s) {
      if (output.length+s.length>65536) fail('The preview output limit is 64 KiB.');
      output+=s;
    }
    function fieldList(s,d){
      if(d.length>1) fail('A separator must be a single byte.');
      if(d==='') return s.match(/[^ \t\n\r\v\f]+/g)||[];
      return s.split(d);
    }
    const value = ([kind,x]) => kind==='v'?slots[x-16]:BigInt(x);
    const deadline=Date.now()+3000;
    for(let n=0; n<1000000; n++) {
      if((n&2047)===0 && Date.now()>deadline) fail('Preview time limit. Run the Linux file on larger inputs.');
      const a=plan[pc++], op=a.op, [x=0n,y=0n,z=0n]=a.inputs.map(value);
      let result;
      if(op==='stop') return {data:bytes(output),steps:n+1,waiting:false,flush};
      if(op==='invalid') fail('Input rejected by the program.');
      if(op==='jump' || Object.hasOwn(cmp,op)){
        if(op==='jump' || cmp[op](x,y)) pc=a.label;
        continue;
      }
      switch(op){
        case 'set': result=x; break;
        case 'add': result=x+y;break;
        case 'sub': result=x-y;break;
        case 'mul': result=x*y;break;
        case 'div': if(!y) fail('Division by zero.'); result=x/y;break;
        case 'mod': if(!y) fail('Division by zero.'); result=x%y;break;
        case 'max': result=x>y?x:y;break;
        case 'min': result=x<y?x:y;break;
        case 'and': result=x&y;break;
        case 'or': result=x|y;break;
        case 'xor': result=x^y;break;
        case 'load': case 'store': {
          if(y<0n || y>2097151n) fail('Array index outside the valid range.');
          const m=tables[Number(x)];
          if(op==='load') result=m.get(y)||0n;
          else {
            if(!m.has(y) && ++cells>250000) fail('Preview memory limit.');
            m.set(y,z);continue;
          }
          break;
        }
        case 'size': result=BigInt(input.length);break;
        case 'byte': result=x<0n||x>=input.length?-1n:BigInt(input.charCodeAt(Number(x)));break;
        case 'token': {
          while(cur<input.length && space(input.charCodeAt(cur))) cur++;
          const start=cur;
          while(cur<input.length && !space(input.charCodeAt(cur))) cur++;
          result=cur===start?-1n:intern(input.slice(start,cur));
          break;
        }
        case 'line': {
          if(program.live){
            flush.push(output.length);
            if(pending && cur>=input.length) return {data:bytes(output),steps:n+1,waiting:true,flush};
          }
          if(cur>=input.length) {result=-1n;break;}
          let end=input.indexOf('\n',cur);
          if(end<0) end=input.length;
          result=intern(input.slice(cur,end).replace(/\r$/,''));
          cur=Math.min(end+1,input.length);break;
        }
        case 'int': case 'isint': {
          const s=text(x);
          const num=/^[+-]?[0-9]+$/.test(s)?BigInt(s):null;
          const ok=num!==null && BigInt.asIntN(64,num)===num;
          if(op==='int' && !ok) fail('Expected a signed decimal integer.');
          result=op==='isint'?BigInt(ok):num;break;
        }
        case 'str': result=intern(String(x));break;
        case 'len': result=BigInt(text(x).length);break;
        case 'char': {
          const s=text(x);
          result=y<0n||y>=s.length?-1n:BigInt(s.charCodeAt(Number(y)));break;
        }
        case 'slice':
          if(y<0n || z<0n) fail('Invalid slice.');
          result=intern(text(x).slice(Number(y),Number(y+z)));break;
        case 'cmp': {
          const p=text(x),q=text(y);
          result=p===q?0n:p<q?-1n:1n;break;
        }
        case 'cat': result=intern(text(x)+text(y));break;
        case 'part': case 'fields': {
          const list=fieldList(text(x),text(y));
          result=op==='fields'?BigInt(list.length):(z<0n || z>=list.length)?-1n:intern(list[Number(z)]);
          break;
        }
        case 'lower': result=intern(text(x).replace(/[A-Z]/g,c=>c.toLowerCase()));break;
        case 'trim': result=intern(text(x).replace(/^[ \t\n\r\v\f]+|[ \t\n\r\v\f]+$/g,''));break;
        case 'find': {
          if(z<0n) fail('Invalid search offset.');
          const s=text(x), t=text(y);result=z>s.length?-1n:BigInt(s.indexOf(t,Number(z)));break;
        }
        case 'put':
          if(x<0n||x>255n) fail('Output is outside the byte range.');
          write(String.fromCharCode(Number(x)));continue;
        case 'nl': write('\n');continue;
        case 'emit': write(text(x));continue;
        case 'print': write(String(x));continue;
        default: fail('Unknown instruction.');
      }
      slots[a.dest]=BigInt.asIntN(64,result);
    }
    fail('This example exceeds one million preview steps. Use the Linux program for larger data.');
  }
  return {run};
})();
if(typeof module!=='undefined' && module.exports) module.exports=ProofPreview;
