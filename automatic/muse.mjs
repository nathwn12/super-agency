import {hint} from './router.mjs';
let additionalContext='';
try {
  let source='';
  process.stdin.setEncoding('utf8');
  for await (const chunk of process.stdin) source+=chunk;
  const data=JSON.parse(source);
  if (!data.parentID && !data.parent_session_id && !data.parentSessionId && !data.agent_id && !data.agent_type) {
    additionalContext=hint(data.prompt,'muse');
  }
} catch { /* optional guidance must not block a prompt */ }
console.log(JSON.stringify({hookSpecificOutput:{hookEventName:'UserPromptSubmit',additionalContext}}));
