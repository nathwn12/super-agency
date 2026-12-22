import {hint} from './router.mjs';
// Provider-neutral prompt hook: stdin JSON {prompt} -> stdout JSON {additionalContext}.
let additionalContext='';
try {
  let source='';
  process.stdin.setEncoding('utf8');
  for await (const chunk of process.stdin) source+=chunk;
  const data=JSON.parse(source);
  const prompt = typeof data?.prompt === 'string' ? data.prompt : '';
  if (prompt && !data.parentID && !data.parent_session_id && !data.parentSessionId && !data.agent_id && !data.agent_type) additionalContext=hint(prompt,'generic');
} catch { /* optional guidance must not block a prompt */ }
console.log(JSON.stringify({additionalContext}));
