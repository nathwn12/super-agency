// Router contract tests. Run: node automatic/test-router.mjs
import { select, hint } from './router.mjs';

const PROBE = 'I need a launch plan for migrating a live multilingual ecommerce site from a monolith to a headless storefront with zero downtime. Cover database cutover and rollback, checkout API compatibility, keyboard accessibility, SEO redirects, performance budgets, and independent release verification. Resolve the dependencies and give me a concrete go/no-go checklist. Keep the answer under 350 words. Read-only, no file changes or external network calls.';
const EXPECTED = ['Database Reliability Engineer', 'Backend Architect', 'API Platform Engineer', 'Accessibility Auditor', 'SEO Specialist', 'Performance Benchmarker', 'Test Automation Engineer'];

const cases = [
  { label: 'complex probe routes to team', prompt: PROBE,
    ok: (s, h) => s?.mode === 'team' && s.roles.length >= 6 && EXPECTED.every(r => s.roles.includes(r)) && s.roles.some(r => r.startsWith('SRE')) && h.includes('[Super Agency / auto]') },
  { label: 'simple lookup stays silent', prompt: 'what is a database index?',
    ok: (s, h) => s === undefined && h === '' },
  { label: 'short imperative stays silent', prompt: 'rename variable foo to bar',
    ok: (s, h) => s === undefined && h === '' },
  { label: 'no super agency stays silent', prompt: 'do not use super agency, just answer: what is 2+2',
    ok: (s, h) => s === undefined && h === '' },
  { label: 'worker prompt stays silent', prompt: 'You are a single Muse worker managed by Iris. Plan a database migration with rollback and verification.',
    ok: (s, h) => s === undefined && h === '' },
  { label: 'already-marked prompt stays silent', prompt: '[Super Agency / auto] team | Database Reliability Engineer\nPlan a database migration with rollback and verification for a launch.',
    ok: (s, h) => s === undefined && h === '' },
  { label: 'tiny no-subagents fix never teams', prompt: 'fix this typo yourself, do not use subagents',
    ok: (s) => s?.mode !== 'team' },
  { label: 'complex no-subagents downgrades to inline', prompt: PROBE + ' Do not use subagents. Do it yourself inline.',
    ok: (s, h) => s?.mode === 'inline' && h.includes('Do not spawn') },
  { label: 'generic host hint names no provider', prompt: PROBE, host: 'generic',
    ok: (s, h) => s?.mode === 'team' && h.includes('[Super Agency / auto]') && !h.includes('ALPHA') && !h.includes('Ember') && !h.includes('oc_dispatch') },
];

let fails = 0;
for (const c of cases) {
  const sel = select(c.prompt);
  const h = hint(c.prompt, c.host ?? 'muse');
  const pass = c.ok(sel, h);
  console.log(`${pass ? 'PASS' : 'FAIL'} ${c.label} mode=${sel?.mode ?? 'none'} roles=${sel?.roles?.length ?? 0}`);
  if (!pass) fails++;
}
console.log(`TOTAL_FAILS: ${fails}`);
process.exit(fails ? 1 : 0);
