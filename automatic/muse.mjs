import {hint,marker,museWork} from './router.mjs';
import {readFileSync} from 'node:fs';
import {homedir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';

function installed() {
  const path=join(homedir(),'.config','muse','workflows','sa-work.js');
  const bytes=readFileSync(path,'utf8').replace(/\r\n/g,'\n');
  return createHash('sha256').update(bytes).digest('hex')==='f9dc6148062dd276e3a9ee85d6e8ff22dca94becb76124384242e7af4d093bcc';
}
let additionalContext='';
try {
  let source='';
  process.stdin.setEncoding('utf8');
  for await (const chunk of process.stdin) source+=chunk;
  const data=JSON.parse(source);
  if (!data.parentID && !data.parent_session_id && !data.parentSessionId && !data.agent_id && !data.agent_type) {
    if(museWork(data.prompt)){
      additionalContext=marker+' team '+(installed()?
        'Call Workflow now using saved user sa-work before implementation. Pass args {jobs:[{id:"A",task:"specific deliverable",writes:[]},{id:"B",task:"different deliverable",writes:[]}],reserved:0}. Split real work, not planning. For variants give each job distinct themes and exclusions. Resolve duplicates during integration. Omit writes for text results, otherwise exclusive authorized workspace-relative files. Count other occupied seats in reserved. Respect smaller user limits. Verify each result and integrate. If shadowed, blocked or unavailable report blocker, never silently switch inline.':
        'Missing or changed sa-work. Report blocker before implementation.');
    } else {
      const guidance=hint(data.prompt,'muse');
      // A missing role match is not an instruction to cancel a team on follow-up.
      additionalContext=guidance.replace(/(?:specialist|inline) Do not spawn\.|team If allowed: manager ready work; verify\./,'Preserve delegation constraints and active assignments.');
    }
  }
} catch { /* optional guidance must not block a prompt */ }
console.log(JSON.stringify({hookSpecificOutput:{hookEventName:'UserPromptSubmit',additionalContext}}));
