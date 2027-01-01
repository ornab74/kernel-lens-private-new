// Fixed names and regular files only. The embedded model supplies the USTAR header.
const batches=readBatch(data.batch);
function readBatch(batch){
  const elf=Uint8Array.from(atob(batch.elf),x=>x.charCodeAt(0));
  const header=elf.slice(4096,4096+512);
  if(elf.length!==8452 || new TextDecoder().decode(header.slice(257,262))!=='ustar' ||
     !header.slice(148,156).every(x=>x===32)) throw Error('Unexpected batch writer layout.');
  function octal(raw,pos,length,n){
    for(let i=length-1;i>=0;i--){raw[pos+i]=48+(n&7);n>>>=3}
    if(n) throw Error('Value outside the archive format.');
  }
  function write(text){
    if(text.length>131072) throw Error('The batch is too long.');
    const lines=(text.endsWith('\n')?text.slice(0,-1):text).split('\n');
    if(lines.length>256) throw Error('Use up to 256 lines.');
    const bytes=new Uint8Array(1536*lines.length+1024);
    const curves=new Uint8Array(256*lines.length);
    let total=0;
    lines.forEach((prompt,i)=>{
      let image;
      try{
        if(!prompt.trim()) throw Error('Enter a request or remove the blank line.');
        const result=lanes.write(words.write(prompt));
        curves.set(confirmCurve(prompt,result.response),i*256);
        image=result.image;
      }catch(error){
        throw Error('Line '+(i+1)+'. '+error.message);
      }
      const p=1536*i;
      bytes.set(header,p);
      bytes.set(elf.subarray(5380+4*i,5380+4*i+4),p+7);
      octal(bytes,p+124,11,image.length);
      const sum=bytes.subarray(p,p+512).reduce((a,b)=>a+b,0);
      octal(bytes,p+148,6,sum);
      bytes[p+154]=0;
      bytes.set(image,p+512);
      total+=image.length;
    });
    return {bytes,curves,total,count:lines.length};
  }
  return {write,elf};
}
let collection=null;
function updateCollection(){
  try{
    collection=batches.write(by('prompts').value);
    const {bytes,total,count}=collection;
    label('batchStatus',count+(count===1?' program':' programs')+' · '+bytes.length.toLocaleString('en-US')+' bytes');
    const last='filter-'+String(count).padStart(3,'0');
    label('batchInfo',(count===1?last:'filter-001 through '+last)+' · '+total.toLocaleString('en-US')+' executable bytes before packaging');
    label('confirmed',collection.curves.length.toLocaleString('en-US')+' expected values matched the decoded arithmetic.');
  }catch(error){
    collection=null;
    label('batchStatus','No archive created');
    label('batchInfo',error.message);
    label('confirmed','The expected curves will be available when every line is valid.');
  }
  by('batchStatus').classList.toggle('error',!collection);
  by('curves').disabled=by('tar').disabled=by('list').disabled=!collection;
  by('insert').disabled=!result || collection?.count===256;
}
function setCollection(s){
  by('prompts').value=s;
  updateCollection();
}
by('insert').onclick=()=>{
  const prior=by('prompts').value, current=by('prompt').value.replace(/\n/g,' ');
  setCollection(prior+(!prior||prior.endsWith('\n')?'':'\n')+current+'\n');
  by('prompts').scrollTop=by('prompts').scrollHeight;
};
by('restore').onclick=()=>setCollection(data.batch.example);
by('empty').onclick=()=>{setCollection('');by('prompts').focus()};
by('prompts').oninput=updateCollection;
by('batchWriter').onclick=()=>save('proof-batch',batches.elf);
by('checker').onclick=()=>save('proof-check',Uint8Array.from(atob(data.check.elf),x=>x.charCodeAt(0)));
by('curves').onclick=()=>save('curves.u8',collection.curves);
by('list').onclick=()=>save('prompts.txt',by('prompts').value,'text/plain');
by('tar').onclick=()=>save('filters.tar',collection.bytes,'application/x-tar');
label('batchDigest',data.batch.digest);
label('checkDigest',data.check.digest);
setCollection(data.batch.example);
