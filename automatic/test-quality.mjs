import assert from 'node:assert/strict';
import {readFileSync,mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {requirements,hint} from './router.mjs';
import {catalog} from './quality.mjs';
const entries=JSON.parse(readFileSync(new URL('./glossary.json',import.meta.url)));
const state={watch:new Set(),aliases:new Map()};
assert.equal(catalog.size,entries.length);
for(const [id,terms,failure,check] of entries) {
  assert.ok(failure.trim()&&check.trim()&&terms.trim());
  for(const term of [id,...terms.split('|')]){
    assert.match(term,/^[a-z0-9]+( [a-z0-9]+){0,3}$/);
    assert.ok(requirements('Review '+term,state).some(row=>row.id===id),term+' -> '+id);
  }
}
for(const task of ['Fix a typo in checkout','What is an API?','Rename agent to user','No Super Agency. Build a bot','Review this:\n> Build a webhook'])
  assert.deepEqual(requirements(task,state),[],task);
for(const [task,id] of [['Let people pay','idempotency'],['I want two people editing at the same time','conflict'],['Review a framework','substitutability'],['Design a research methodology','falsifiability'],['Prepare a project plan','critical path'],['Write a report','traceability'],['Build a dashboard','numerical reconciliation']]){
  assert.ok(requirements(task,state).some(row=>row.id===id),task);
  assert.ok(hint(task,'generic').includes('unverified'));
}
assert.deepEqual(requirements('I want two people to edit the same proposal doc',state).map(r=>r.id),['conflict']);
const crowded='Review '+entries.map(([,terms])=>terms.split('|')[0]).filter(t=>!catalog.has(t)).join(' ');
const missing=entries.find(([id,terms])=>!catalog.has(terms.split('|')[0])&&!requirements(crowded,state).some(row=>row.id===id));
assert.ok(missing);
const learned={...state,watch:new Set([missing[0]])};
assert.ok(requirements(crowded,learned).some(row=>row.id===missing[0]));
const dir=mkdtempSync(join(tmpdir(),'quality-'));
try {
  const cli=fileURLToPath(new URL('./gate.mjs',import.meta.url));
  function run(args,data,expected=0) {
    const result=spawnSync(process.execPath,[cli,...args],{cwd:dir,encoding:'utf8',env:{...process.env,USERPROFILE:dir,HOME:dir},
      input:typeof data==='string'?data:JSON.stringify(data)});
    assert.equal(result.status,expected,result.stderr);
    return expected?result.stderr:JSON.parse(result.stdout);
  }
  const job={task:'Build a payment webhook',files:['fixture']};
  writeFileSync(join(dir,'fixture'),'v1');
  const {contract,digest}=run(['plan'],job);
  const receipts=Object.fromEntries(Object.keys(contract).map(k=>[k,{passed:true,digest,evidence:'fixture '+k}]));
  const input={...job,digest,receipts};
  run(['verify'],input);
  run(['verify'],{...input,receipts:{}},1);
  receipts.idempotency.passed=false;
  const profile=join(dir,'.config','super-agency','quality.json');
  run(['verify','--no-learn'],input,1);
  assert.throws(()=>readFileSync(profile),{code:'ENOENT'});
  run(['verify'],input,1);
  assert.deepEqual(JSON.parse(readFileSync(profile,'utf8')).watch,['idempotency']);
  assert.equal(run([],job.task)[0].id,'idempotency');
  receipts.idempotency.passed=true;
  run(['verify'],input);
  writeFileSync(join(dir,'fixture'),'v2');
  run(['verify'],input,1);
  run(['teach'],{alias:'purchase flow',id:'idempotency'});
  assert.equal(run([],'Build a purchase flow')[0].id,'idempotency');
  run(['teach'],{alias:'.*',id:'idempotency'},1);
  writeFileSync(join(dir,'.config','super-agency','quality.json'),'{');
  assert.equal(run([],job.task)[0].id,'signature');
} finally { rmSync(dir,{recursive:true,force:true}); }
console.log('PASS',catalog.size,'qualities, all triggers, negatives, contracts, stale and failed evidence, learning and recovery');
