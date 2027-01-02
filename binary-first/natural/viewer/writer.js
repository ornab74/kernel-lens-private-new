/* Third implementation of the learned interval response. Browser only, no syscall or execution. */
'use strict';
const ProofBytes = (() => {
  const page = n => Math.ceil(n / 4096) * 4096;
  const from64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  const hex = n => n.toString(16).padStart(2, '0');
  const hash = async data => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),hex).join('');
  function check(q) {
    if (!q) throw new Error('Unexpected data in the saved plan or model.');
  }
  function predict(weights, value) {
    const result = weights[0].slice(1);
    const x = BigInt(value);
    for (let bit=0; bit<weights.length-1; bit++) {
      if ((x >> BigInt(bit)) & 1n) {
        const row = weights[bit+1];
        for (let col=0; col<result.length; col++) result[col] += row[col+1];
      }
    }
    check(result.length===weights[0][0] && result.every(b => b>=0 && b<=255));
    return result;
  }
  function parse(buf, ops) {
    const data = new DataView(buf.buffer,buf.byteOffset,buf.byteLength);
    let p=0;
    function unsigned(n) {
      const i = p;
      p += n;
      return n === 1 ? data.getUint8(i) : data.getUint16(i,true);
    }
    function signed() {
      const n = data.getBigInt64(p, true);
      p+=8;
      return n;
    }
    const prefix=unsigned(2), suffix=unsigned(2);
    const live=prefix===0x494c && suffix===0x3156;
    check(live || (prefix===0x4341 && suffix===0x3154));
    const count=unsigned(2), strings=unsigned(2), pool=[strings&255, strings>>8,0,0];
    check(count>0 && count<=2048 && strings<=6144);
    const texts=[''];
    for (let i=0; i<strings; i++) {
      const n=unsigned(2);
      check(n>0 && n<=4096 && p+n<=buf.length);
      const bytes=buf.subarray(p,p+n);
      texts.push(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes));
      pool.push(n&255,n>>8,0,0,...bytes);
      p+=n;
    }
    const actions=[];
    for (let i=0; i<count; i++) {
      const index=unsigned(1);
      check(index<ops.length);
      const [op,sig]=ops[index];
      const inputs=[], args=[];
      let dest=null, label=null;
      for (const t of sig) {
        if (t==='d') {
          dest=unsigned(1);
          args.push('v'+dest);
        } else if (t==='l') {
          label=unsigned(2);
          check(label<count);
          args.push('L'+label);
        } else if (t==='a') {
          const id=unsigned(1);
          check(id<16);
          inputs.push(['s',id]);
          args.push('A'+id);
        } else {
          const k=unsigned(1);
          check(k<=2);
          if (k===0) {
            const slot=unsigned(1);
            inputs.push(['v',slot+16]);
            args.push('v'+slot);
          } else if (k===1) {
            const n=signed();
            inputs.push(['n',n]);
            args.push(String(n));
          } else {
            const id=unsigned(2);
            check(id<=strings);
            inputs.push(['s',id]);
            args.push(JSON.stringify(texts[id]));
          }
        }
      }
      actions.push({op,dest,label,inputs,args});
    }
    check(p===buf.length && pool.length<=60000);
    if(live) check(actions.some(a=>a.op==='line') && actions.every(a=>!['byte','size','token'].includes(a.op)));
    return {actions,pool,texts,live};
  }
  function assemble(spec, act) {
    const {model,ops} = spec;
    const {actions,pool,texts,live}=parse(act,ops);
    const target = live ? spec.live : spec;
    const service = from64(target.service), abi=target.abi;
    const entry=65536, base=1048576;
    let pc = entry+model.entry.length;
    for (const a of actions) {
      a.address=pc;
      const start=model.left[a.op];
      pc+=start[0][0];
      a.prefix=predict(start,base+abi.addresses.limit-pc);
      a.operands=a.inputs.flatMap(([kind,x],j)=>predict(model.arguments[j][kind],x));
      pc+=a.operands.length+model.right[a.op][0][0];
      a.after=pc;
      a.store=a.dest===null?[]:predict(model.destination,a.dest+16);
      pc+=a.store.length;
    }
    const text=[...model.entry];
    for (const a of actions) {
      const weights=model.right[a.op];
      const target=a.label===null ? base+(abi.addresses[a.op]||0) : actions[a.label].address;
      const right=predict(weights,target-a.after);
      a.bytes=[...a.prefix,...a.operands,...right,...a.store];
      check(a.address===entry+text.length);
      text.push(...a.bytes);
    }
    check(pc===entry+text.length && pc<=base);
    const first=512+pool.length, start=page(first), lib=start+page(text.length);
    const image=new Uint8Array(lib+service.length);
    image.set([127,69,76,70,2,1,1]);
    const v=new DataView(image.buffer);
    const w16=(pos,i)=>v.setUint16(pos,i,true);
    const w32=(pos,i)=>v.setUint32(pos,i,true);
    const w64=(pos,i)=>v.setBigUint64(pos,BigInt(i),true);
    w16(16,3); w16(18,62); w32(20,1); w64(24,entry); w64(32,64);
    w16(52,64); w16(54,56); w16(56,5);
    let j=64;
    for (const [tag,flags,off,addr,file,memory] of [
      [1,4,0,0,first,first], [1,5,start,entry,text.length,text.length],
      [1,5,lib,base,service.length,service.length], [1,6,0,base+page(service.length),0,abi.state_bytes],
      [0x6474e551,6,0,0,0,0]]) {
      w32(j,tag); w32(j+4,flags);
      [off,addr,addr,file,memory,tag===1?4096:16].forEach((x,i)=>w64(j+8+8*i,x));
      j+=56;
    }
    image.set(pool,512);
    image.set(text,start);
    image.set(service,lib);
    return {image,actions,texts,live,header:start,text:text.length,stub:model.entry.length,
            service:service.length, literals:pool.length, padding:lib-start-text.length};
  }
  return {assemble,from64,hex,hash};
})();
if (typeof module !== 'undefined' && module.exports) module.exports=ProofBytes;
