// Official Muse Code UserPromptSubmit hook. Guidance only: never blocks tools.
// Binary-first: SUPER_AGENCY_BIN, then PATH, then the checkout root binary.
// The JS router is a degraded fallback only and is labelled as such.
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { hint, marker, mayDelegate, museWork, routable, select, teamContext } from './router.mjs';

const EMPTY = JSON.stringify({
  hookSpecificOutput: { hookEventName: 'UserPromptSubmit', additionalContext: '' }
});

function binaryCandidates() {
  const exe = process.platform === 'win32' ? 'super-agency.exe' : 'super-agency';
  const out = [];
  const explicit = process.env.SUPER_AGENCY_BIN || process.env.SUPER_AGENCY_PATH;
  if (explicit) return explicit.startsWith('/') || /^[A-Za-z]:[\\/]/.test(explicit) ? [explicit] : [];
  out.push(exe);
  out.push(join(fileURLToPath(new URL('..', import.meta.url)), '..', exe));
  return out;
}

function binaryBrief(prompt) {
  for (const bin of binaryCandidates()) {
    try {
      const res = spawnSync(bin, ['batch'], {
        input: JSON.stringify(prompt) + '\n', encoding: 'utf8',
        timeout: 2000, windowsHide: true, maxBuffer: 65536,
      });
      if (res.error || res.status !== 0 || !res.stdout) continue;
      const row = JSON.parse(res.stdout.trim());
      const source = row.paths?.[0];
      if (row.error || row.task !== prompt || !Array.isArray(row.paths) || !row.paths.length ||
          typeof source !== 'string' || !/^[\w-]+\/[\w.-]+\.md$/.test(source) ||
          !/^[a-f0-9]{12}$/.test(row.digest) || typeof row.brief !== 'string' || !row.brief.trim()) continue;
      const name = source.split('/').pop().replace(/\.md$/, '').replace(/^[^\-]+-/, '')
        .replace(/[-_]/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
      const brief = row.brief.length > 1200 ? row.brief.slice(0, 1200).replace(/\s+\S*$/, '') : row.brief;
      return { name, source, digest: row.digest, brief };
    } catch { continue; }
  }
  return null;
}

function guidance(data) {
  if (!data || typeof data !== 'object' || data.hook_event_name !== 'UserPromptSubmit') return '';
  if (/^(1|true|yes|on)$/i.test(String(process.env.SUPER_AGENCY_OFF ?? '').trim())) return '';
  // Muse child sessions identify themselves with agent_id / agent_type.
  if (data.agent_id || data.agent_type) return '';
  const prompt = data.prompt;
  if (typeof prompt !== 'string' || !routable(prompt)) return '';

  // Binary first. A refused-delegation prompt never gets a specialist brief,
  // and the binary never invents a route the JS gate deemed ambiguous.
  const binary = mayDelegate(prompt) && select(prompt) ? binaryBrief(prompt) : null;
  const binaryText = binary
    ? ' Binary specialist ' + binary.name + ' (' + binary.source + ', ' + binary.digest + '): ' + binary.brief
    : '';

  let out = '';
  if (museWork(prompt)) {
    out = marker + ' team Verdict first, plain style. Use native subagents. The lead may spawn general-purpose workers directly for eight or fewer ready slices; for larger fleets spawn managers, one per eight ready slices, and managers spawn general-purpose workers. Set BOTH role and subagent_type to match each spawn. Launch every ready spawn together now with named seats, scope and checks. Include in each brief: publish first evidence in commentary, return one receipt. Only address direct children with subagent_send_message. Use Workflow only on an explicit user request under an explicit workflow setting. Tell user who started, relay first evidence and blockers promptly. Do useful work first. Deliveries wake waits, so do not poll on a fixed short timeout. Verify receipts. ' + teamContext(prompt) + binaryText;
  } else {
    const jsHint = hint(prompt, 'muse')
      .replace(/(?:specialist|inline) Do not spawn\./, 'Prefer direct implementation; delegation is optional.')
      .replace(/team If allowed: manager ready work; verify\./, 'Preserve delegation constraints and active assignments.');
    if (binary) {
      out = marker + ' specialist [binary] ' + binary.name + ' (' + binary.source + ', ' + binary.digest + ')\n' + binary.brief +
        (jsHint ? ' ' + jsHint.slice(marker.length) : '');
    } else if (jsHint) {
      out = marker + ' (degraded JS fallback)' + jsHint.slice(marker.length);
    }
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
