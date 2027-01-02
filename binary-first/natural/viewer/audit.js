/* Node-only verification of the same modules embedded in Proof.html. */
'use strict';
const crypto = require('node:crypto');
const fs = require('node:fs');
const emit = require('./writer.js');
const simulate = require('./simulate.js');
const {data,cases} = JSON.parse(fs.readFileSync(0,'utf8'));
const digest = buf => crypto.createHash('sha256').update(buf).digest('hex');
const outputs={};
let tests=0;
for (const app of data.apps) {
  const program=emit.assemble(data.spec,emit.from64(app.plan));
  if(digest(program.image)!==app.sha || program.live!==!!app.live) throw new Error('ELF '+app.key);
  if(digest(emit.from64(app.plan))!==app.plan_sha) throw new Error('plan '+app.key);
  for(const source of Object.values(app.files)) {
    if(digest(data.cPrefix[app.live?'live':'batch']+source.text)!==source.sha) throw new Error('source '+app.key);
  }
  const list=cases[app.target], actual=[];
  for(const [label,input,output,replies] of list) {
    const result=simulate.run(program,emit.from64(input));
    if(Buffer.from(result.data).toString('base64')!==output) throw new Error(app.key+' '+label);
    if(app.live){
      const part=simulate.run(program,emit.from64(input),true);
      const boundaries=[0];
      for(const n of replies) boundaries.push(boundaries.at(-1)+n);
      if(!part.waiting || JSON.stringify(part.flush)!==JSON.stringify(boundaries) ||
         Buffer.from(part.data).toString('base64')!==output) throw new Error('live '+app.key+' '+label);
    }
    actual.push([label,digest(result.data),result.steps]);
  }
  outputs[app.key]={file:app.sha,tests:actual.length,checks:digest(JSON.stringify(actual)),
                    largest:Math.max(...actual.map(r=>r[2]))};
  tests+=actual.length;
}
console.log(JSON.stringify({tests,programs:data.apps.length,outputs}));
