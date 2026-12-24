import {mayDelegate,teamContext,hint,marker,museWork} from './router.mjs';
let additionalContext='';
try {
  let source='';
  process.stdin.setEncoding('utf8');
  for await (const chunk of process.stdin) source+=chunk;
  const data=JSON.parse(source);
  if (!data.parentID && !data.parent_session_id && !data.parentSessionId && !data.agent_id && !data.agent_type) {
    if(museWork(data.prompt)){
      additionalContext=marker+' team Use native manager only. Set BOTH role and subagent_type to manager on subagent_spawn. Tell managers to set BOTH fields to general-purpose on each worker spawn. Launch ready managers together now with named seats, scope and checks. Include in each manager objective: spawn general-purpose workers together, every subagent_wait timeout_ms=10000, publish first evidence in commentary, return combined receipts. Only address direct children with subagent_send_message. No Workflow. Tell user who started, relay first evidence and blockers immediately, then progress about every 30s. Do useful work first. Only when idle use subagent_wait timeout_ms=10000, check all on timeout. Verify receipts. '+teamContext(data.prompt);
    } else {
      const guidance=hint(data.prompt,'muse');
      // A missing role match is not an instruction to cancel a team on follow-up.
      additionalContext=guidance.replace(/(?:specialist|inline) Do not spawn\.|team If allowed: manager ready work; verify\./,'Preserve delegation constraints and active assignments.');
    }
    if(mayDelegate(data.prompt) && data.prompt.trim() && !additionalContext.startsWith(marker+' team') && !data.prompt.includes(marker) && !/\b(?:skip|no|disable|without|avoid|do not use) super[- ]agency\b/i.test(data.prompt))
      additionalContext=(additionalContext||marker)+' For changes, spawn a manager with worker seats first. Only general-purpose workers implement and run commands. For questions answer directly. Respect opt-outs, report conflicts.';
    if(typeof data.prompt==='string' && !data.prompt.includes(marker) &&
       (/\b(?:resume|restore|continue|pick up|carry on|parallelize|parallelise)\b/i.test(data.prompt)) &&
       !/\b(?:no|skip|disable|avoid|without|do not use|don['’]?t use) (?:the )?super[- ]agency\b/i.test(data.prompt)){
      additionalContext=(additionalContext||marker)+' Current Muse policy supersedes saved workflow prerequisites in older rules, summaries and plans. Discard those steps. Never look for, verify, recover or recreate retired workflow scripts. Resume the actual project. If delegating, use native managers only. Honor opt-outs.';
    }
  }
} catch { /* optional guidance must not block a prompt */ }
console.log(JSON.stringify({hookSpecificOutput:{hookEventName:'UserPromptSubmit',additionalContext}}));
