#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-only
// Inspect known Kernel Lens builds locally. No model downloads, no server.
'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),zlib=require('node:zlib');
const readline=require('node:readline/promises');
const KernelLens=require('./app/engine.js');
const ReleaseSource=require('./app/release.js');
function dataset(file){
  // The encoded payloads are ASCII. Keep large pages in a one-byte string.
  const html=fs.readFileSync(file,'latin1');
  function field(id){
    const re='id="'+id+'">',start=html.indexOf(re);
    if(start<0) throw new Error('The file is missing '+id);
    const a=start+re.length,b=html.indexOf('</script>',a);
    if(b<0) throw new Error('Truncated file');
    return html.slice(a,b);
  }
  let packed;
  const data=JSON.parse(zlib.gunzipSync(Buffer.from(field('data'),'base64')));
  function embedded(hash){
    if(!packed)packed=JSON.parse(field('sources'));
    return Object.hasOwn(packed,hash);
  }
  function source(hash){
    if(!embedded(hash))throw new Error('Source is outside this catalog.');
    const bytes=zlib.gunzipSync(Buffer.from(packed[hash],'base64'));
    if(crypto.createHash('sha256').update(bytes).digest('hex')!==hash) throw new Error('Source checksum mismatch.');
    return bytes;
  }
  const library=()=>JSON.parse(zlib.gunzipSync(Buffer.from(field('library'),'base64')));
  return {data,source,library,embedded};
}
async function fileHash(file){
  const sha=crypto.createHash('sha256');
  for await(const bytes of fs.createReadStream(file))sha.update(bytes);
  return sha.digest('hex');
}
async function main(argv){
  const v={},words=[];
  const options=['--html','--build','--binary','--before','--after','--extract','--output','--archive','--consumers'];
  while(argv.length) {
    const a=argv.shift();
    if(options.includes(a)){
      if(!argv.length)throw new Error('Missing value for '+a);
      if(['--binary','--before','--after'].includes(a))(v[a.slice(2)]??=[]).push(argv.shift());
      else v[a.slice(2)]=argv.shift();
    }else if(a==='--json'||a==='--list'||a==='--chat'||a==='--help'||a==='--shared-source')v[a.slice(2)]=true;
    else if(a.startsWith('--'))throw new Error('Unexpected option '+a);
    else words.push(a);
  }
  if(v.help) {
    console.log('node ask.js [--build ID] [--binary FILE ...] [--json] QUESTION\n'+
      'Repeat --binary once per file to verify a common source context.\n'+
      'node ask.js --binary FILE --shared-source (--json | --extract PATH) [--output NEW_FILE]\n'+
      'node ask.js --before FILE --after FILE (--json | --extract PATH --output NEW_DIRECTORY)\n'+
      'node ask.js --list\nnode ask.js --chat\n'+
      'node ask.js --build ID --consumers PATH_OR_CONFIG [--output NEW_FILE]\n'+
      'node ask.js [--binary FILE] [--archive TAR_GZ_OR_ZIP] --extract SOURCE/PATH [--output NEW_FILE]');
    return;
  }
  const shared=v['shared-source'],pair=v.before||v.after;
  if(pair&&(!v.before||!v.after||v.binary||v.build||shared||words.length||v.chat||v.list||v.consumers||
     !!v.extract===!!v.json||v.extract&&!v.output))
    throw new Error('Use both --before and --after, then either --json or --extract PATH --output NEW_DIRECTORY.');
  if(shared&&(!v.binary||!!v.extract===!!v.json||v.list||v.build||v.consumers||v.chat||words.length))
    throw new Error('Use --shared-source with --binary and either --json or --extract PATH. Leave the build unspecified.');
  const full=path.join(__dirname,'Kernel-Lens-Systems.html');
  const {data,source,library,embedded}=dataset(v.html||(fs.existsSync(full)?full:path.join(__dirname,'Kernel-Lens-Compact.html')));
  const app=KernelLens(data);
  if(v.list){
    console.log(data.ids.map(id=>[id,data.builds[id].title,data.builds[id].image].join('\t')).join('\n'));return;
  }
  if(v.build)app.select(v.build);
  let identity=null,connected;
  async function verifiedSource(file,h){
    let bytes;
    if(embedded(h))bytes=source(h);
    else{
      if(!data.compact)throw new Error('Expected source snapshot is missing.');
      bytes=Buffer.from((await fromRelease(file,h)).bytes);
    }
    if(crypto.createHash('sha256').update(bytes).digest('hex')!==h)throw new Error('Shared source checksum mismatch.');
    return bytes;
  }
  if(pair){
    const before=await Promise.all(v.before.map(fileHash)),after=await Promise.all(v.after.map(fileHash));
    const report=app.compareSources(before,after);
    if(v.json){
      const json=JSON.stringify(report,null,2)+'\n';
      if(v.output)fs.writeFileSync(v.output,json,{flag:'wx'});else process.stdout.write(json);
      return;
    }
    const file=report.changed.find(f=>f.path===v.extract);
    if(!file)throw new Error('This path needs two distinct verified versions. Use --json to see comparable changes.');
    const old=await verifiedSource(file.path,file.before),next=await verifiedSource(file.path,file.after);
    const ext=path.extname(file.path),suffix=['.c','.h','.rs','.S','.s'].includes(ext)?ext:'.bin';
    fs.mkdirSync(v.output,{mode:0o700});
    const files={};
    for(const [side,bytes] of [['before',old],['after',next]]){
      files[side]=side+suffix;
      fs.writeFileSync(path.join(v.output,files[side]),bytes,{flag:'wx'});
    }
    fs.writeFileSync(path.join(v.output,'evidence.json'),JSON.stringify({file,files,report},null,2)+'\n',{flag:'wx'});
    console.error('Saved both verified versions of '+file.path+' in '+v.output);
    return;
  }
  if(v.binary){
    const hashes=[];
    for(const f of v.binary)hashes.push(await fileHash(f));
    if(shared){
      const result=app.commonSources(hashes,v.extract??null);
      let bytes;
      if(v.json){
        bytes=JSON.stringify({release:data.release,...result},null,2)+'\n';
      }else{
        if(result.files.length!==1)throw new Error('No single verified source for this path in every matching context. Use --shared-source --json to inspect common files.');
        const {sha256:h}=result.files[0];
        bytes=await verifiedSource(v.extract,h);
        console.error('Verified '+v.extract+' in '+result.candidates.join(', ')+'. SHA-256 '+h);
      }
      if(v.output)fs.writeFileSync(v.output,bytes,{flag:'wx'});else process.stdout.write(bytes);
      return;
    }
    const info=app.identifySet(hashes),found=info.matches;
    if(info.status==='unknown')throw new Error('Unknown SHA-256. No mapping or forecast assigned. '+info.unknown.join(' '));
    if(info.status==='inconsistent')throw new Error('No recorded build matches all supplied files. No source context was assigned.');
    if(found.length>1&&!v.build){
      const detail=info.next?' Repeat --binary with '+info.next.part+' to separate '+info.next.groups+' groups.':'';
      if(v.json&&!v.extract&&!v.consumers&&!v.chat){
        console.log(JSON.stringify(app.identifyAnswer(hashes)));return;
      }
      throw new Error('Shared artifact. Select a source context with --build from '+found.map(x=>x.id).join(', ')+'.'+detail);
    }
    const match=found.find(r=>!v.build||r.id===v.build);
    if(!match)throw new Error('The selected build does not match this binary.');
    app.select(match.id);
    identity={id:match.id,...match.artifacts[0]};
    if(match.artifacts.length>1)identity.artifacts=match.artifacts;
  }
  async function fromRelease(file,pinned=app.sourceId(file)){
    if(!app.releasePath(file))throw new Error('No registered version of '+file+' for '+app.b.id);
    if(!connected){
      const archive=v.archive||path.join(__dirname,data.library.file);
      if(!fs.existsSync(archive))throw new Error('Supply the complete ZIP or '+data.library.file+' with --archive.');
      connected=await ReleaseSource(await fs.openAsBlob(archive),library(),data.releaseHash);
    }
    const item=await connected.read(file);
    if(pinned && (item.link!=null || item.sha!==pinned))throw new Error('Archive source differs from the recorded build.');
    return item;
  }
  if(v.consumers){
    if(!app.graph())throw new Error('This revision has no Kbuild consumer graph.');
    const rows=app.readers(v.consumers);
    const data=JSON.stringify({build:app.b.id,image:app.b.image,dependencyGraph:app.b.deps.graph,
                              input:v.consumers,readers:rows},null,2)+'\n';
    if(v.output)fs.writeFileSync(v.output,data,{flag:'wx'});else process.stdout.write(data);
    return;
  }
  if(v.extract){
    const h=app.sourceId(v.extract);
    let bytes;
    if(h&&(!data.compact||embedded(h)))bytes=source(h);
    else {
      const item=await fromRelease(v.extract);
      if(item.link!=null)throw new Error('This entry links to '+item.link);
      console.error((h?'Reading a matching source from the archive. ':app.readers(v.extract).length?'Reading a recorded Kbuild input. ':'Reading a release file outside this build’s mappings. ')+'SHA-256 '+item.sha);
      bytes=Buffer.from(item.bytes);
    }
    if(v.output)fs.writeFileSync(v.output,bytes,{flag:'wx'});else process.stdout.write(bytes);
    return;
  }
  async function respond(query){
    const reply=app.answer(query);
    if(identity && identity.id!==app.b.id){
      app.select(identity.id);
      throw new Error('This question selects another build. The supplied binary pins the source context.');
    }
    if(v.json){console.log(JSON.stringify({...reply,build:app.b.id,identity}));return}
    console.log(`[${app.b.id}] ${reply.title}`);
    if(identity)for(const item of identity.artifacts||[identity])console.log(`${item.part} · ${item.sha256}`);
    for(const text of reply.text)console.log(text);
    if(reply.patch)console.log('\n'+reply.patch);
    const p=reply.source?.[1]||reply.path,l=reply.source?.[2]||reply.line||1;
    if (p){
      let bytes;
      if(app.sourceId(p)&&(!data.compact||embedded(app.sourceId(p))))bytes=source(app.sourceId(p));
      else if (app.releasePath(p)&&(v.archive||fs.existsSync(path.join(__dirname,data.library.file)))){
        const item=await fromRelease(p);
        if(item.link!=null)console.log('Release link to '+item.link);
        else {bytes=Buffer.from(item.bytes);console.log('Verified release source · SHA-256 '+item.sha)}
      }
      else if(app.sourceId(p)&&data.compact)console.log('Mapped version '+app.sourceId(p)+'. Supply the complete ZIP or '+data.library.file+' with --archive for source bytes.');
      if(bytes?.includes(0))console.log(bytes.length+' bytes of binary data. Use --extract to save the file.');
      else if(bytes){
        const lines=bytes.toString('utf8').split('\n');
        for(let i=Math.max(1,l-2);i<=Math.min(l+5,lines.length);i++)console.log((i===l?'>':' ')+String(i).padStart(5)+'  '+lines[i-1].replace(/[\x00-\x08\x0b-\x1f\x7f]/g,' ').slice(0,500));
      }
    }
    for(const row of reply.rows)console.log('  '+row.label+'   '+row.value);
  }
  if(v.chat){
    const ui=readline.createInterface({input:process.stdin,output:process.stdout});
    try{
      if(!process.stdin.isTTY){
        for await(const line of ui){
          const q=line.trim();
          if(q==='/exit'||q==='/quit')break;
          if(q)await respond(q);
        }
        return;
      }
      for(;;){
        const q=(await ui.question(app.b.id+' › ')).trim();
        if(q==='/exit'||q==='/quit')break;
        if(!q)continue;
        try{await respond(q)}catch(e){console.error(e.message)}
      }
    } finally{ui.close()}
  }else await respond(words.join(' ')||'What changed?');
}
module.exports={dataset,fileHash};
if(require.main===module)main(process.argv.slice(2)).catch(e=>{console.error(e.message);process.exitCode=1});
