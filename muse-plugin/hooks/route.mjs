// Official Muse Code UserPromptSubmit hook. Guidance only: never blocks tools.
import { hint, marker, mayDelegate, museWork, routable, teamContext } from './router.mjs';

const EMPTY = JSON.stringify({
  hookSpecificOutput: { hookEventName: 'UserPromptSubmit', additionalContext: '' }
});

function guidance(data) {
  if (!data || typeof data !== 'object' || data.hook_event_name !== 'UserPromptSubmit') return '';
  // Muse child sessions identify themselves with agent_id / agent_type.
  if (data.agent_id || data.agent_type) return '';
  const prompt = data.prompt;
  if (typeof prompt !== 'string' || !routable(prompt)) return '';

  let out = '';
  if (museWork(prompt)) {
    out = marker + ' team Verdict first, plain style. Use native subagents. The lead may spawn general-purpose workers directly for eight or fewer ready slices; for larger fleets spawn managers, one per eight ready slices, and managers spawn general-purpose workers. Set BOTH role and subagent_type to match each spawn. Launch every ready spawn together now with named seats, scope and checks. Include in each brief: publish first evidence in commentary, return one receipt. Only address direct children with subagent_send_message. Use Workflow only on an explicit user request under an explicit workflow setting. Tell user who started, relay first evidence and blockers promptly. Do useful work first. Deliveries wake waits, so do not poll on a fixed short timeout. Verify receipts. ' + teamContext(prompt);
  } else {
    out = hint(prompt, 'muse')
      .replace(/(?:specialist|inline) Do not spawn\./, 'Prefer direct implementation; delegation is optional.')
      .replace(/team If allowed: manager ready work; verify\./, 'Preserve delegation constraints and active assignments.');
  }
  if (out && mayDelegate(prompt) && !out.startsWith(marker + ' team')) {
    out = (out || marker) + ' For changes, the lead may spawn general-purpose workers directly for eight or fewer ready slices; for larger fleets spawn a manager. Only general-purpose workers implement and run commands. For questions answer directly. Respect opt-outs, report conflicts.';
  }
  if (/\b(?:resume|restore|continue|pick up|carry on|parallelize|parallelise)\b/i.test(prompt)) {
    out = (out || marker) + ' Current Muse policy supersedes saved workflow prerequisites in older rules, summaries and plans. Discard those steps. Never look for, verify, recover or recreate retired workflow scripts. Resume the actual project. If delegating, follow the eight-slice rule: the lead spawns general-purpose workers directly at eight or fewer ready slices, and managers coordinate larger fleets. Honor opt-outs.';
  }
  return out;
}

let answer = EMPTY;
try {
  let source = '';
  process.stdin.setEncoding('utf8');
  for await (const chunk of process.stdin) source += chunk;
  const data = JSON.parse(source);
  const additionalContext = guidance(data);
  if (additionalContext) {
    answer = JSON.stringify({
      hookSpecificOutput: { hookEventName: 'UserPromptSubmit', additionalContext }
    });
  }
} catch { /* optional guidance must never block a prompt */ }
process.stdout.write(answer + '\n');
