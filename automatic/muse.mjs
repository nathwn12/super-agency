import {hint,marker,museWork} from './router.mjs';
let additionalContext='';
try {
  let source='';
  process.stdin.setEncoding('utf8');
  for await (const chunk of process.stdin) source+=chunk;
  const data=JSON.parse(source);
  if (!data.parentID && !data.parent_session_id && !data.parentSessionId && !data.agent_id && !data.agent_type) {
    if(museWork(data.prompt)){
      additionalContext=marker+' team Use native manager only. Give each manager named seats, independent outcomes and acceptance checks. Managers spawn general-purpose workers in parallel. Lead MAX, all children HIGH. Respect smaller limits and 32 total. No Workflow. Verify worker receipts before claiming completion.';
    } else {
      const guidance=hint(data.prompt,'muse');
      // A missing role match is not an instruction to cancel a team on follow-up.
      additionalContext=guidance.replace(/(?:specialist|inline) Do not spawn\.|team If allowed: manager ready work; verify\./,'Preserve delegation constraints and active assignments.');
    }
  }
} catch { /* optional guidance must not block a prompt */ }
console.log(JSON.stringify({hookSpecificOutput:{hookEventName:'UserPromptSubmit',additionalContext}}));
