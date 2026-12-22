import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {select,hint,marker} from './router.mjs';
import plugin from './opencode.mjs';

const prompt='Review database rollback and API accessibility.';
const roles=JSON.parse(readFileSync(new URL('./specialists.json',import.meta.url)));
for (const name of roles) {
  assert.ok(select('Consult '+name+'.')?.roles.includes(name),name);
}
for (const suffix of ['No subagents.', 'Don’t use any agents.', 'Never delegate.',
  'Do not run any background workers.', 'Work solo.', 'No tools.', 'x'.repeat(25000)+' no sub-agents.']) {
  assert.equal(select(prompt+' '+suffix)?.mode,'inline',suffix.slice(-50));
}
assert.equal(select(prompt+' Work sequentially.').mode,'specialist');
assert.equal(select(prompt+' Delegation disabled.').mode,'inline');
assert.equal(select('Review API and SEO independently.').mode,'team');
assert.equal(select('Review API and SEO.').mode,'specialist');
assert.equal(select('Fix one line in the API rollback tests.').mode,'specialist');
assert.equal(select('What is SEO?'),undefined);
assert.equal(select('Do not use Super Agency. '+prompt),undefined);
assert.equal(select('Summarize this:\n> '+prompt),undefined);
for(const host of ['muse','generic']){
  for(const data of [{prompt},{prompt,parentID:'child'},{prompt,agent_type:'worker'},{prompt:'Hi'}]){
    const child=spawnSync(process.execPath,[fileURLToPath(new URL('./'+host+'.mjs',import.meta.url))],
      {input:JSON.stringify(data),encoding:'utf8'});
    assert.equal(child.status,0);
    const out=JSON.parse(child.stdout);
    assert.equal((out.hookSpecificOutput??out).additionalContext,
      data.parentID||data.agent_type?'':hint(data.prompt,host));
  }
}
const hooks={};
let calls=0;
await plugin.setup({session:{hook:(name,fn)=>hooks[name]=fn,get:({sessionID})=>{
  calls++;
  return sessionID==='child'?{parentID:'p'}:{id:sessionID};
}}});
for(const sessionID of ['root','child']){
  const content=[{type:'text',text:prompt}];
  for(const hook of Object.values(hooks)) await hook({sessionID,messages:[{role:'user',content}]});
  assert.equal(content.length,sessionID==='root'?2:1);
  if(sessionID==='root') assert.equal(content[0].text,hint(prompt,'opencode'));
}
assert.equal(calls,2);
const legacy=await plugin.server();
const parts=[{type:'text',text:prompt}];
await legacy['experimental.chat.messages.transform']({}, {messages:[{info:{role:'user'},parts}]});
assert.ok(parts[0].text.startsWith(marker));
console.log('PASS',roles.length,'titles, opt-outs, scope, Muse, generic, OpenCode v1/v2');
