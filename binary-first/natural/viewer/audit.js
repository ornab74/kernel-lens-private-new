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
  if(digest(program.image)!==app.sha) throw new Error('ELF '+app.key);
  for(const source of Object.values(app.files)) {
    if(digest(data.cPrefix+source.text)!==source.sha) throw new Error('source '+app.key);
  }
  const list=cases[app.target], actual=[];
  for(const [label,input,output] of list) {
    const result=simulate.run(program,emit.from64(input));
    if(Buffer.from(result.data).toString('base64')!==output) throw new Error(app.key+' '+label);
    actual.push([label,digest(result.data),result.steps]);
  }
  outputs[app.key]={file:app.sha,tests:actual.length,checks:digest(JSON.stringify(actual)),
                    largest:Math.max(...actual.map(r=>r[2]))};
  tests+=actual.length;
}
console.log(JSON.stringify({tests,programs:data.apps.length,outputs}));
