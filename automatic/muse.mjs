import {hint,marker} from './router.mjs';
import {readFileSync} from 'node:fs';
import {homedir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';

function installed() {
  const path=join(homedir(),'.config','muse','workflows','sa-plan.js');
  const bytes=readFileSync(path,'utf8').replace(/\r\n/g,'\n');
  return createHash('sha256').update(bytes).digest('hex')==='5eebf7e100a9a60f51ccc36210eeca173fc7bf9a3e6dd30dc64b0ceff72b5bb0';
}
let additionalContext='';
try {
  let source='';
  process.stdin.setEncoding('utf8');
  for await (const chunk of process.stdin) source+=chunk;
  const data=JSON.parse(source);
  if (!data.parentID && !data.parent_session_id && !data.parentSessionId && !data.agent_id && !data.agent_type) {
    additionalContext=hint(data.prompt,'muse');
    if(additionalContext.startsWith(marker+' team') &&
       /\b(workflow|parallel|dependencies|staged|workstreams|fleet|rollout|migration)\b/i.test(data.prompt) && installed()) {
      additionalContext+='\nFor staged work, if one reviewer is authorized and Workflow is available, use the verified user sa-plan before dispatch. Skip if shadowed by a project workflow. Pass args {jobs:[{id,after:[],writes:[]}],reserved:otherOccupiedSeats}. Verify receipts. Respect the runtime cap and 32 total. Otherwise plan inline.';
    }
  }
} catch { /* optional guidance must not block a prompt */ }
console.log(JSON.stringify({hookSpecificOutput:{hookEventName:'UserPromptSubmit',additionalContext}}));
