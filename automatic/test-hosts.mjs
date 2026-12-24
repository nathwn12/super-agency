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
    if(host==='muse' && !data.parentID && !data.agent_type){
      if(data.prompt==='Hi'){ assert.match(out.hookSpecificOutput.additionalContext,/questions answer directly/); continue; }
      assert.match(out.hookSpecificOutput.additionalContext,/team Verdict first, plain style\. Use native subagents\. The lead may spawn general-purpose workers directly for eight or fewer ready slices/);
      assert.match(out.hookSpecificOutput.additionalContext,/Use Workflow only on an explicit user request under an explicit workflow setting/);
      assert.doesNotMatch(out.hookSpecificOutput.additionalContext,/timeout_ms=10000/);
      continue;
    }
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
const museContext=data=>JSON.parse(spawnSync(process.execPath,[fileURLToPath(new URL('./muse.mjs',import.meta.url))],
  {input:JSON.stringify(data),encoding:'utf8'}).stdout).hookSpecificOutput.additionalContext;
const restore='restore all work now. make no mistakes. parallelize.';
for(const prompt of ['Run independent audits','Start two teams','Run parallel reviews']){
  const note=museContext({prompt});
  assert.match(note,/team Verdict first, plain style\. Use native subagents\. The lead may spawn general-purpose workers directly for eight or fewer ready slices/);
  assert.match(note,/Use Workflow only on an explicit user request under an explicit workflow setting/);
  assert.match(note,/Deliveries wake waits, so do not poll on a fixed short timeout/);
  assert.doesNotMatch(note,/timeout_ms=10000/);
  assert.match(note,/first evidence/);
  assert.match(note,/Only address direct children/);
}
assert.match(museContext({prompt:restore}),/team Verdict first, plain style[\s\S]*Discard those steps/);
assert.doesNotMatch(museContext({prompt:'Parallelize the inner loop'}),/team Verdict first/);
assert.match(museContext({prompt:'Continue from here'}),/Discard those steps/);
for(const suffix of [' No subagents.',' Do not parallelize.',' Work solo.',' No managers.'])
  assert.doesNotMatch(museContext({prompt:restore+suffix}),/team Verdict first/);
assert.equal(museContext({prompt:restore,parentID:'child'}),'');
assert.equal(museContext({prompt:'Skip Super Agency. '+restore}),'');
// Claude payload contract: silent unless routed; child/agent_type stays silent.
const runClaude=(data)=>spawnSync(process.execPath,[fileURLToPath(new URL('./claude.mjs',import.meta.url))],
  {input:JSON.stringify(data),encoding:'utf8'});
for(const routed of ['Review API and SEO.',prompt]){
  const child=runClaude({prompt:routed});
  assert.equal(child.status,0);
  const ctx=JSON.parse(child.stdout).hookSpecificOutput?.additionalContext;
  assert.equal(ctx,hint(routed,'claude'));
  assert.ok(ctx.startsWith(marker+' '+select(routed).mode),routed);
}
for(const data of [{prompt:'Hi'},{prompt:'What is SEO?'},{prompt:'Do not use Super Agency.'},
  {prompt:'Do not use Super Agency. '+prompt},{prompt,parentID:'child'},{prompt,agent_type:'worker'}]){
  const child=runClaude(data);
  assert.equal(child.status,0);
  assert.equal(child.stdout,'',JSON.stringify(data).slice(0,60));
}
for(const suffix of ['No subagents.','Never delegate.','Do not run any background workers.']){
  const inlinePrompt=prompt+' '+suffix;
  const child=runClaude({prompt:inlinePrompt});
  assert.equal(child.status,0);
  const ctx=JSON.parse(child.stdout).hookSpecificOutput?.additionalContext;
  assert.equal(ctx,hint(inlinePrompt,'claude'));
  assert.ok(ctx.includes(marker+' inline')&&ctx.includes('Do not spawn.')&&!ctx.includes('ready work'),suffix);
}
console.log('PASS',roles.length,'titles, opt-outs, scope, Muse, generic, OpenCode v1/v2, Claude');

const checkGuard=(payload,status)=>{
  const r=spawnSync(process.execPath,[fileURLToPath(new URL('./guard.mjs',import.meta.url))],
    {input:JSON.stringify(payload),encoding:'utf8'});
  assert.equal(r.status,status,JSON.stringify(payload));
};
const manager={agent_type:'manager',agent_id:'mgr'};
const leaf={agent_type:'general-purpose',agent_id:'worker'};
for(const tool_name of ['write_file','edit_file','powershell','powershell_input','mcp__external__write','unknown']){
  for(const role of [{},manager,{agent_type:'general-purpose'}])checkGuard({...role,tool_name},2);
  checkGuard({...leaf,tool_name},0);
}
for(const who of [{},manager,leaf]){
  checkGuard({...who,tool_name:'read_file'},0);
  checkGuard({...who,tool_name:'workflow'},2);
  for(const role of ['manager','general-purpose']){
    for(const tool_input of [{role},{subagent_type:role},{role,subagent_type:'other'}])
      checkGuard({...who,tool_name:'subagent_spawn',tool_input},2);
    checkGuard({...who,tool_name:'subagent_spawn',tool_input:{role,subagent_type:role}},
      who===leaf||(who===manager&&role!=='general-purpose')?2:0);
  }
}
console.log('PASS Muse role guard');

for (const text of ['Fix API. No subagents.', 'Fix API. No managers.', 'Never use Super Agency. Fix API.', 'You are a single Muse worker managed by Astra. Fix API.']) {
  assert.doesNotMatch(museContext({prompt:text}),/spawn a manager|team Verdict first/i);
}
