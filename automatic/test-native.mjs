import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import plugin from './opencode.mjs';
const source=name=>readFileSync(new URL(name,import.meta.url),'utf8').replace(/\r\n/g,'\n');
const script=source('./sa-plan.js');
assert.ok(source('./muse.mjs').includes(createHash('sha256').update(source('./sa-work.js')).digest('hex')));
const AsyncFunction=Object.getPrototypeOf(async()=>{}).constructor;
const run=new AsyncFunction('args','phase','budget','agent',script);
const jobs=[{id:'a',writes:['UI']},{id:'b',writes:['ui']},{id:'c',after:['a']},{id:'d'}];
let calls=0;
const check=(args,cap=14)=>run(args,()=>{},{localConcurrencyCap:cap},async request=>{
  calls++;
  assert.equal(request.effort,'max');
  assert.equal(request.model,'muse-ember-1.1');
  return {text:'review',ref:'test'};
});
const result=await check({jobs,reserved:29});
assert.deepEqual(result.schedule.ready,['a','d']);
assert.deepEqual(result.schedule.waiting,['b','c']);
assert.equal(calls,1);
for(const invalid of [{jobs,reserved:31},{jobs:[{id:'a',after:['a']}]},{jobs:[{id:'a',state:'passed'}]}])
  await assert.rejects(check(invalid));
assert.equal(calls,1);
for(const cap of [1,7,14,16,32]){
  const wave=await check({jobs:Array.from({length:40},(_,i)=>({id:String(i)}))},cap);
  assert.equal(wave.schedule.ready.length,Math.min(16,cap));
}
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
console.log('PASS native workflow scheduling, admission, command, tool and compaction');

const {museWork}=await import('./router.mjs');
for(const request of ['Have a 4-max team handle everything','Give me 10 unique ultra-distinct designs','do not do this inline, use workflow now for development','now design 11 to 20','Give me 10 unique designs, two seats besides yourself']){
  assert.ok(museWork(request),request);
  for(const limit of ['No subagents','Do not use workflows','Work solo','No delegation'])
    assert.ok(!museWork(request+'. '+limit),limit);
}
const execute=new AsyncFunction('args','phase','agent',source('./sa-work.js'));
const pair=[{id:'a',task:'first',writes:['ui']},{id:'b',task:'second',writes:['UI/index.js']}];
let started=0;
const worker=async ({model,effort})=>{
  assert.equal(model,'muse-ember-1.1');
  assert.equal(effort,'max');
  started++;
  await Promise.resolve();
  assert.equal(started,2);
  return {text:'done'};
};
await assert.rejects(execute({jobs:pair},()=>{},worker));
pair[1].writes=[];
await assert.rejects(execute({jobs:pair,reserved:30},()=>{},worker));
assert.equal(started,0);
assert.equal((await execute({jobs:pair},()=>{},worker)).results.length,2);
await assert.rejects(execute({jobs:pair},()=>{},async()=>({error:'failed'})));
console.log('PASS Muse dispatch, opt-outs, ownership, concurrency and failure handling');
