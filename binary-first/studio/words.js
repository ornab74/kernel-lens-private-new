// This page reads only the fixed, embedded predictor. It never executes an ELF.
function readWords(data){
  const elf=Uint8Array.from(atob(data.elf),x=>x.charCodeAt(0));
  const table=new Map(), ascii=new TextDecoder();
  if(elf.length!==7296 || data.table!==4672 || data.stride!==82) throw Error('Writer layout differs.');
  for(let start=data.table;start<elf.length;start+=data.stride){
    const row=elf.slice(start,start+data.stride), key=ascii.decode(row.slice(0,row.indexOf(0)));
    table.set(key,{size:row[16], numeric:!!row[17], bits:row.slice(18)});
  }
  function read(raw){
    const n=raw[1];
    switch(Array.from(raw).join(',')){
      case '246,208': return {name:'invert', op:x=>255-x, c:'255u - x'};
      case '208,232': return {name:'halve', op:x=>x>>1, c:'x / 2u'};
      case '0,192,25,210,8,208': return {name:'double', op:x=>Math.min(255,x+x), c:'x >= 128u ? 255u : x * 2u'};
      case '4,'+n+',25,210,8,208': if(n>0) return {name:'add '+n, op:x=>Math.min(255,x+n),
        c:'x > '+(255-n)+'u ? 255u : x + '+n+'u'};break;
      case '44,'+n+',25,210,246,210,32,208': if(n>0) return {name:'subtract '+n, op:x=>Math.max(0,x-n),
        c:'x < '+n+'u ? 0u : x - '+n+'u'};break;
    }
    throw Error('Unrecognized arithmetic. Output withheld.');
  }
  function write(text){
    if(text.length>511) throw Error('Use up to 511 ASCII characters.');
    if(/[^a-zA-Z0-9 \r\n\t]/.test(text)) throw Error('Use letters, digits and spaces. Leave punctuation out.');
    let command=null, value=null, position=null, length=514;
    const clauses=[];
    const tokens=Array.from(text.matchAll(/\S+/g));
    for(const token of [...tokens,['then']]){
      const key=token[0].toLowerCase();
      if(key==='then'){
        if(!command) throw Error('Each step needs a command. Try “halve” or “add 37”.');
        if(clauses.length>=4) throw Error('Use four steps or fewer.');
        const row=table.get(command);
        if(row.numeric!==!!value) throw Error(row.numeric?'Add one number from 1 to 255.':'This command takes no number.');
        const x=(value||0)|256, raw=new Uint8Array(row.size);
        for(let i=0;i<8*raw.length;i++) raw[i>>3]|=((x>>row.bits[i])&1)<<(i&7);
        const decoded=read(raw);
        if(value && (value!==raw[1] || !row.bits.slice(8,16).every((k,j)=>k===j)))
          throw Error('Operand disagrees with learned bit fields.');
        clauses.push({...decoded,command,value,position,raw,offset:length});
        length+=raw.length;
        command=value=position=null;
      }else if(/^[0-9]+$/.test(key)){
        if(value || key[0]==='0'||+key>255) throw Error('Use one number from 1 to 255 with no leading zero.');
        value=Number(key); position=token.index;
      }else{
        if(!table.has(key)) throw Error('Unknown word “'+key.slice(0,18)+'”. Try a command from the guide.');
        if(!table.get(key).size) continue;
        if(command) throw Error('Put “then” between commands.');
        command=key;
      }
    }
    const image=new Uint8Array(length+1), view=new DataView(image.buffer);
    image.set(elf.slice(data.prefix,data.prefix+514));
    view.setUint32(96,image.length,true); view.setUint32(104,image.length,true);
    for(const clause of clauses) image.set(clause.raw,clause.offset);
    image[length]=195;
    // Recover a readable function and preview only after reading the emitted bytes.
    const decoded=clauses.map(c=>read(image.slice(c.offset,c.offset+c.raw.length)));
    const c=['unsigned char pixel(unsigned char x)','{',...decoded.map(k=>'    x = '+k.c+';'),'    return x;','}',''].join('\n');
    const response=Uint8Array.from({length:256},(_,x)=>decoded.reduce((y,d)=>d.op(y),x));
    return {clauses,image,c,response};
  }
  return {write,elf,table};
}
