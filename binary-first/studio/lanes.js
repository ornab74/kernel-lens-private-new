// The only input is the canonical scalar result made locally by readWords().
// Read the same fitted projection table as the Linux writer. No ELF is run.
function readLanes(data){
  const elf=Uint8Array.from(atob(data.elf), x=>x.charCodeAt(0));
  if(elf.length!==7072 || data.table!==5504 || data.stride!==224 || data.prefix!==4672)
    throw Error('Unexpected vector writer layout.');
  const table=new Map();
  for(let p=data.table;p<elf.length;p+=data.stride){
    const [tag,n,m,slot]=elf.slice(p,p+4);
    table.set(tag,{n,m,slot,pattern:elf.slice(p+4,p+4+n),mask:elf.slice(p+12,p+12+n),
      select:elf.slice(p+20,p+20+8*m)});
  }
  function project(raw){
    const row=table.get(raw[0]);
    if(!row || row.n!==raw.length || raw.some((v,i)=>(v&row.mask[i])!==row.pattern[i]))
      throw Error('This scalar operation is outside the model.');
    const x=256|(row.slot?raw[row.slot]:0), bytes=new Uint8Array(row.m);
    row.select.forEach((k,i)=>{bytes[i>>3]|=((x>>k)&1)<<(7-i%8)});
    return bytes;
  }
  // Decode the finished file separately. Confirm the packed and tail operations agree.
  function source(image,rows){
    const small=['unsigned char pixel(unsigned char x)','{'];
    const wide=['/* GCC vector operations on x86-64 with SSE2. */',
      'typedef unsigned char bytes16 __attribute__((vector_size(16)));',
      'typedef char packed __attribute__((vector_size(16)));',
      'typedef unsigned short words8 __attribute__((vector_size(16)));',
      '#define SPLAT(n) ((bytes16){n,n,n,n,n,n,n,n,n,n,n,n,n,n,n,n})','',
      'void sixteen(unsigned char *p)','{','    bytes16 x;','    __builtin_memcpy(&x, p, 16);'];
    for(const r of rows){
      const tag=image[r.tail], n=image[r.tail+1];
      const splat=x=>[184,x,x,x,x,102,15,110,200,102,15,112,201,0];
      let a, b, expected;
      switch(tag){
        case 246:
          a='255u - x'; b='~x'; expected=[102,15,118,201,102,15,239,193]; break;
        case 0:
          a='x > 127u ? 255u : x * 2u';
          b='(bytes16)__builtin_ia32_paddusb128((packed)x, (packed)x)';
          expected=[102,15,220,192];break;
        case 208:
          a='x / 2u'; b='(bytes16)(((words8)(x & SPLAT(254))) >> 1)';
          expected=[...splat(254),102,15,219,193,102,15,113,208,1];break;
        case 4: case 44:
          a=tag===4?'x > '+(255-n)+'u ? 255u : x + '+n+'u':'x < '+n+'u ? 0u : x - '+n+'u';
          b='(bytes16)__builtin_ia32_'+(tag===4?'padd':'psub')+'usb128((packed)x, (packed)SPLAT('+n+'))';
          expected=[...splat(n),102,15,tag===4?220:216,193];break;
        default: throw Error('Unknown scalar tail.');
      }
      if(expected.length!==r.raw.length || expected.some((x,j)=>x!==image[r.offset+j]))
        throw Error('The two implementations disagree. File withheld.');
      small.push('    x = '+a+';');
      wide.push('    x = '+b+';');
    }
    return [...small,'    return x;','}','',...wide,'    __builtin_memcpy(p, &x, 16);','}',''].join('\n');
  }
  function write(scalar){
    let cursor=772;
    const clauses=scalar.clauses.map(r=>{
      const raw=project(scalar.image.slice(r.offset,r.offset+r.raw.length));
      const op={...r,raw,offset:cursor,tail:r.offset};
      cursor+=raw.length;
      return op;
    });
    const image=new Uint8Array(cursor+5), view=new DataView(image.buffer);
    image.set(elf.slice(data.prefix,data.prefix+772));
    view.setUint32(96,image.length,true);view.setUint32(104,image.length,true);
    image.set(scalar.image.slice(514),514);
    for(const op of clauses) image.set(op.raw,op.offset);
    image.set([243,15,127,7,195],cursor);
    return {image,clauses,c:source(image,clauses),response:scalar.response};
  }
  return {elf,write};
}
