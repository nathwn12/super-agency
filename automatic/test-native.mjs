import assert from 'node:assert/strict';
import plugin from './opencode.mjs';
const hooks={};
let cmd,tool,sent;
await plugin.setup({session:{hook:(name,f)=>hooks[name]=f,prompt:args=>{sent=args}},
  tool:{transform:f=>f({add:value=>{tool=value}})},command:{transform:f=>f({add:value=>{cmd=value}})}});
assert.equal(tool.name,'sa_quality');
const task='Build a payment webhook';
assert.deepEqual(JSON.parse((await tool.execute({task})).content).checks.map(c=>c.id),['signature','idempotency']);
assert.equal(cmd.name,'sa-check');
await cmd.execute({sessionID:'one',delivery:'queue',prompt:{text:task}});
assert.equal(sent.delivery,'queue');
assert.match(sent.text,/unverified/);
const event={system:[],messages:[{role:'user',content:[{type:'text',text:task}]}]};
await hooks.compaction(event);
await hooks.compaction(event);
assert.equal(event.system.length,1);
assert.equal(event.messages[0].content.length,1);
console.log('PASS native command, tool and compaction');

const {museWork}=await import('./router.mjs');
for(const request of ['Have a 4-max team handle everything','Give me 10 unique ultra-distinct designs','spawn managers now','now design 11 to 20','Give me 10 unique designs, two seats besides yourself']){
  assert.ok(museWork(request),request);
  for(const limit of ['No subagents','Do not use managers','Work solo','No delegation'])
    assert.ok(!museWork(request+'. '+limit),limit);
}
