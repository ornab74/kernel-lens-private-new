// SPDX-License-Identifier: GPL-2.0-only
// Read the release gzip stream directly, or as the first stored entry in
// the complete ZIP. Offsets and exact hashes come from the local catalog.
(function(host,open){
  if(typeof module==='object'&&module.exports)module.exports=open;
  else host.ReleaseSource=open;
})(globalThis,async function ReleaseSource(blob,library,release){
  'use strict';
  const {meta,files,links,offsets}=library;
  const hash=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),x=>x.toString(16).padStart(2,'0')).join('');
  if(meta.source!==release || offsets[0]!==0 || offsets.at(-1)!==meta.size)
    throw new Error('The release index differs from this catalog.');
  const head=new DataView(await blob.slice(0,30).arrayBuffer());
  let start=0;
  if(head.byteLength>=30 && head.getUint32(0,true)===0x04034b50){
    const length=head.getUint16(26,true);
    const name=new TextDecoder().decode(await blob.slice(30,30+length).arrayBuffer());
    if(name!=='kernel-system/'+meta.file || head.getUint16(8,true)!==0 ||
       head.getUint32(18,true)!==meta.size || head.getUint32(22,true)!==meta.size)
      throw new Error('Use the complete project ZIP, or select '+meta.file+' from it.');
    start=30+length+head.getUint16(28,true);
  }
  if((!start&&blob.size!==meta.size) || blob.size<start+meta.size ||
     await hash(await blob.slice(start,start+65536).arrayBuffer())!==meta.prefix)
    throw new Error('Unrecognized release archive. Select '+meta.file+' or the complete ZIP.');
  async function read(path){
    if(Object.hasOwn(links,path))return {link:links[path]};
    if(!Object.hasOwn(files,path))throw new Error('No such path in this Linux release.');
    const [pos,n,sha]=files[path], bytes=new Uint8Array(n);
    let copied=0;
    for(let k=Math.floor(pos/meta.block);copied<n;k++){
      const from=offsets[k],to=offsets[k+1];
      if(!Number.isInteger(from)||!Number.isInteger(to)||from>=to||to>meta.size)
        throw new Error('Source position is outside this archive.');
      const stream=blob.slice(start+from,start+to).stream().pipeThrough(new DecompressionStream('gzip'));
      const chunk=new Uint8Array(Math.min(meta.block,meta.raw_size-k*meta.block));
      const input=stream.getReader();
      let size=0;
      try {
        for(;;){
          const {value,done}=await input.read();
          if(done)break;
          if(size+value.length>chunk.length)throw new Error('Invalid uncompressed size.');
          chunk.set(value,size);size+=value.length;
        }
      } finally {await input.cancel().catch(()=>{});input.releaseLock()}
      if(size!==chunk.length)throw new Error('Incomplete source block.');
      const offset=(pos+copied)%meta.block, amount=Math.min(n-copied,size-offset);
      if(amount<=0)throw new Error('Invalid source interval.');
      bytes.set(chunk.subarray(offset,offset+amount),copied);copied+=amount;
    }
    if(await hash(bytes)!==sha)throw new Error('Source verification failed. Nothing was opened.');
    return {sha,bytes};
  }
  return {read,meta};
});
