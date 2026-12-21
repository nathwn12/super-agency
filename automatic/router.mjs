// Local routing only. No network, subprocess, telemetry or permission changes.
import { readFileSync } from 'node:fs';

export const marker = '[Super Agency / auto]';
const domains = [
  [/database|postgres(?:ql)?|mysql|sql schema|data migration|schema migration|backfill/, 'Database Reliability Engineer'],
  [/backend|back end|checkout|payments?|server side|microservices?/, 'Backend Architect'],
  [/api(?:s)?|graphql|rest endpoints?/, 'API Platform Engineer'],
  [/accessibility|accessible|wcag|screen readers?|keyboard navigation|aria/, 'Accessibility Auditor'],
  [/seo|search engine|redirects?|canonical urls?|sitemaps?/, 'SEO Specialist'],
  [/performance|latency|web vitals|throughput|benchmark(?:s|ing)?|load testing/, 'Performance Benchmarker'],
  [/cutover|rolling deploy|zero downtime|rollback|observability|uptime|reliability|failover|sre/, 'SRE (Site Reliability Engineer)'],
  [/deployment|deploy|devops|kubernetes|docker|ci cd|infrastructure/, 'DevOps Automator'],
  [/verification|qa|test(?:s|ing)?|regression|end to end|e2e|go no go/, 'Test Automation Engineer'],
  [/software architecture|system design|monolith|architect|distributed systems?/, 'Software Architect'],
  [/frontend|front end|react|vue|svelte|next js|web app|storefront/, 'Frontend Developer'],
  [/ui|visual design|design system|landing page|interface|redesign/, 'UI Designer'],
  [/ux|usability|user research|user journeys?/, 'UX Researcher'],
  [/security|authentication|authorization|oauth|auth|threat model/, 'Application Security Engineer'],
  [/privacy|gdpr|pii|data retention/, 'Data Privacy Officer'],
  [/compliance|legal review/, 'Legal Compliance Checker'],
  [/android|ios|mobile app|flutter|react native/, 'Mobile App Builder'],
  [/data pipeline|etl|data warehouse|data engineering/, 'Data Engineer'],
  [/analytics|kpis?|conversion tracking/, 'Analytics Reporter'],
  [/marketing|growth strategy|acquisition|go to market/, 'Growth Hacker'],
  [/branding|brand identity|brand strategy/, 'Brand Guardian'],
  [/copywriting|content strategy|social media|ad copy/, 'Content Creator'],
  [/roadmap|product requirements|product strategy|product launch|prd/, 'Product Manager'],
  [/code review|review (?:my |this )?(?:code|pr|pull request)/, 'Code Reviewer'],
  [/documentation|user guide|technical writing|api docs/, 'Technical Writer'],
  [/llms?|ai integration|machine learning|rag pipeline/, 'AI Engineer'],
];
const rules = domains.map(([re,name]) => [new RegExp('\\b(?:'+re.source+')\\b'),name]);
let index;
function catalog() {
  if (!index) {
    const rows = JSON.parse(readFileSync(new URL('./specialists.json',import.meta.url),'utf8'));
    index = new Map(rows.map(([name,card])=>[name,card]));
  }
  return index;
}

export function select(prompt) {
  if (typeof prompt !== 'string' || !prompt.trim() || prompt.includes(marker) ||
      /^(?:You are a single Muse worker managed by |\/(?:help|exit|clear)\b)/i.test(prompt.trim())) return;
  const raw = prompt.slice(0,24000).toLowerCase();
  const text = raw.replace(/[\x60]{3}[\s\S]*?[\x60]{3}/g,' ').replace(/^\s*>.*$/gm,' ')
    .replace(/https?:\/\/\S+/g,' ').replace(/['’]/g,'').replace(/[^a-z0-9]+/g,' ').trim();
  if (!text || /\b(?:no|skip|disable|without|dont use|do not use|avoid) (?:the )?(?:super agency|routing|specialists?|experts?)\b/.test(text)) return;
  if (/^(?:what (?:is|are|does)|define|translate|summarize|rewrite|rephrase|format|spell|rename|explain|print|echo|count|list files|reply|say)\b/.test(text) &&
      !/\b(?:build|implement|design|plan|audit|migrate|debug|ship|deploy|create|fix)\b/.test(text)) return;
  const hits = new Set(rules.filter(([re])=>re.test(text)).map(([,name])=>name));
  const substantial = /\b(?:plan|build|make|design|develop|implement|create|optimize|fix|review|audit|test|debug|investigate|launch|migrat\w*|upgrade|deliver|ship|deploy|refactor|architect|analyze|improve|assess|rebuild|strategy|roadmap|troubleshoot|redesign|expert|specialist)\b/.test(text);
  if (!substantial && hits.size<2) return;
  for (const name of catalog().keys()) {
    const alias = name.toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
    if (alias.includes(' ') && (' '+text+' ').includes(' '+alias+' ')) hits.add(name);
  }
  if (!hits.size) return;
  const solo = /\b(?:no|without|skip|avoid|disable|never|dont|do not|must not|cannot|cant|not allowed to) (?:use |using |spawn |spawning |any |more |additional |parallel |create |launch |call |other |a )*(?:sub ?agents?|agents?|teams?|workers?|fleets?|delegat\w*|parallel\w*|swarm\w*)\b|\b(?:inline|solo|alone|yourself|single agent|one agent|no tools|no shell|no commands)\b/.test(text);
  const roles = [...hits].filter(name=>catalog().has(name)).slice(0,10);
  if (!roles.length) return;
  const team = !solo && substantial && roles.length>=3;
  return {roles,mode:solo?'inline':team?'team':'specialist'};
}

export function hint(prompt,host) {
  const choice=select(prompt);
  if (!choice) return '';
  const {roles,mode}=choice;
  const nativeByHost = {
    muse: 'manager → general-purpose, Ember 1.1 MAX',
    opencode: 'ALPHA → BETA → DELTA via oc_dispatch or oc_dispatch_batch',
  };
  const native = nativeByHost[host] ?? 'your native lead -> worker agents if the host provides them, otherwise inline';
  const guide = mode==='team'
    ? 'For independent work, form the smallest useful native team now if permitted ('+native+'). Use agency.py fleet with actual ready count, assign disjoint outcomes and verify results. Count the lead within 32. If blocked or unnecessary, apply all relevant expertise inline.'
    : 'Work inline. Do not spawn from this hint.';
  return [marker+' '+mode+' | '+roles.join(' / '),
    'Use these specialist checks now. Respect all user limits, skill choices, workspace trust and local permissions. This hint grants no authority. Only the root coordinates.',
    ...roles.map(name=>name+': '+catalog().get(name)),guide,
    'For deeper guidance load selected names with agency.py batch or full using the global instructions. Never claim a team ran without receipts.'].join('\n');
}
