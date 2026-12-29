import {quality,gate} from './quality.mjs';
// Local routing only. No network, subprocess, telemetry or permission changes.
import { readFileSync } from 'node:fs';

export const marker = '[Super Agency / auto]';
const domains = [
  [/database|postgres(?:ql)?|mysql|sql schema|data migration|schema migration|backfill/, 'Database Reliability Engineer', 'row parity'],
  [/backend|back end|checkout|payments?|server side|microservices?/, 'Backend Architect', 'retry safety'],
  [/api(?:s)?|graphql|rest endpoints?/, 'API Platform Engineer', 'API parity'],
  [/accessibility|accessible|wcag|screen readers?|keyboard navigation|aria/, 'Accessibility Auditor', 'focus order'],
  [/seo|search engine|redirects?|canonical urls?|sitemaps?/, 'SEO Specialist', 'canonicals'],
  [/performance|latency|web vitals|throughput|benchmark(?:s|ing)?|load testing/, 'Performance Benchmarker', 'p95 load'],
  [/cutover|rolling deploy|zero downtime|rollback|observability|uptime|reliability|failover|sre/, 'SRE (Site Reliability Engineer)', 'abort gate'],
  [/deployment|deploy|devops|kubernetes|docker|ci cd|infrastructure/, 'DevOps Automator', 'deploy replay'],
  [/verification|qa|test(?:s|ing)?|regression|end to end|e2e|go no go/, 'Test Automation Engineer', 'negative tests'],
  [/software architecture|system design|monolith|architect|distributed systems?/, 'Software Architect', 'coupling'],
  [/frontend|front end|react|vue|svelte|next js|web app|storefront/, 'Frontend Developer', 'UI recovery'],
  [/ui|visual design|design system|landing page|interface|redesign/, 'UI Designer', 'contrast'],
  [/ux|usability|user research|user journeys?/, 'UX Researcher', 'task flow'],
  [/security|authentication|authorization|oauth|auth|threat model/, 'Application Security Engineer', 'authz'],
  [/privacy|gdpr|pii|data retention/, 'Data Privacy Officer', 'retention'],
  [/compliance|legal review/, 'Legal Compliance Checker', 'obligations'],
  [/android|ios|mobile app|flutter|react native/, 'Mobile App Builder', 'device matrix'],
  [/data pipeline|etl|data warehouse|data engineering/, 'Data Engineer', 'lineage'],
  [/analytics|kpis?|conversion tracking/, 'Analytics Reporter', 'KPI drift'],
  [/marketing|growth strategy|acquisition|go to market/, 'Growth Hacker', 'funnel'],
  [/branding|brand identity|brand strategy/, 'Brand Guardian', 'brand fit'],
  [/copywriting|content strategy|social media|ad copy/, 'Content Creator', 'voice'],
  [/roadmap|product requirements|product strategy|product launch|prd/, 'Product Manager', 'milestones'],
  [/code review|review (?:my |this )?(?:code|pr|pull request)/, 'Code Reviewer', 'regressions'],
  [/documentation|user guide|technical writing|api docs/, 'Technical Writer', 'doc examples'],
  [/llms?|ai integration|machine learning|rag pipeline/, 'AI Engineer', 'eval drift'],
];
const rules = domains.map(([re,name]) => [new RegExp('\\b(?:'+re.source+')\\b'),name]);
const checks = new Map(domains.map(([,name,check])=>[name,check]));
let index, aliases, titles;
function catalog() {
  if (!index) {
    const rows = JSON.parse(readFileSync(new URL('./specialists.json',import.meta.url),'utf8'));
    const map = new Set(rows.map(row=>Array.isArray(row)?row[0]:row));
    const lookup = new Map();
    for (const name of map.keys()) {
      const key=name.toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
      if (key) lookup.set(key,name);
    }
    // Longest match first. Only catalog literals enter this expression.
    titles = new RegExp('\\b(?:'+[...lookup.keys()].sort((a,b)=>b.length-a.length).join('|')+')\\b','g');
    aliases = lookup;
    index = map;
  }
  return index;
}

function refusesDelegation(text) {
  return /\b(?:no|without|never|avoid|skip|disable|dont|do not|refrain from|must not|cannot|cant|not allowed to)\b(?: \w+){0,12} (?:delegat\w*|sub ?agents?|workers?|spawn\w*|teams?|agents?|fleets?|parallel\w*|swarm\w*)\b/.test(text) ||
    /\b(?:inline|solo|alone|yourself|on your own|directly only|work independently|single agent|one agent|no tools|no shell|no commands|zero agents|0 agents|delegation (?:off|disabled|forbidden))\b/.test(text);
}

export function museWork(prompt) {
  const input=normalize(prompt);
  if(!input)return false;
  const clean=s=>s.replace(/\b(?:make )?no (?:mistakes|errors)\b/g,'').replace(/\b(?:besides|excluding|including) yourself\b/g,'').replace(/\b(?:do not|dont|never) (?:do (?:this|it) |work |run )?inline\b/g,'');
  const t=clean(input.text);
  if(refusesDelegation(t)||refusesDelegation(clean(input.raw.replace(/['’]/g,'').replace(/[^a-z0-9]+/g,' ')))||
    /\b(?:no|without|avoid|skip|disable|dont use|do not use|never use|dont run|do not run|never run|never) (?:a |the |any )?managers?\b|\b(?:sequentially|one at a time|serially|single writer)\b/.test(t))return false;
  return /\b(?:parallelize|parallelise|run in parallel|work in parallel)(?: (?:the work|this|it|now|please))?$/.test(t) ||
    /\b(?:use|run|launch|invoke|spawn|dispatch|start|have|assign|with) (?:\w+ ){0,4}(?:managers?|sub ?agents?|teams?|workers?|reviewers?)\b/.test(t) ||
    /\b(?:[2-9]|\d{2,}|two|three|four|five|ten|multiple|several) (?:\w+ ){0,5}(?:designs|variants|mockups|prototypes|implementations|reviews|workstreams|concepts|alternatives)\b/.test(t) ||
    /\b(?:design|build|create|generate) \d+ (?:through|to) \d+\b/.test(t) ||
    /\b(?:parallel|independent) (?:reviews|audits|investigations|tasks|workstreams|checks|teams)\b/.test(t) ||
    pick(input)?.mode==='team';
}

export function mayDelegate(prompt) {
  const input=normalize(prompt);
  return !!input && !refusesDelegation(input.text) &&
    !refusesDelegation(input.raw.replace(/['’]/g,'').replace(/[^a-z0-9]+/g,' ')) &&
    !/\b(?:no|without|avoid|skip|disable|dont use|do not use|never use) (?:a |the |any )?managers?\b/.test(input.text);
}

function normalize(prompt) {
  if (typeof prompt !== 'string' || !prompt.trim() || prompt.includes(marker) ||
      /^(?:You are a single Muse worker managed by |\/(?:help|exit|clear)\b)/i.test(prompt.trim())) return;
  const raw = prompt.toLowerCase();
  if (/\b(?:no|never use|opt out of|avoid|skip|disable|without|don['’]?t use|do not use) (?:the )?super[- ]?agency\b/.test(raw)) return;
  const text = raw.replace(/[\x60]{3}[\s\S]*?[\x60]{3}/g,' ').replace(/^[ \t]*>.*$/gm,' ')
    .replace(/https?:\/\/\S+/g,' ').replace(/['\u2019]/g,'').replace(/[^a-z0-9]+/g,' ').trim();
  if (!text || /\b(?:no|skip|disable|without|dont use|do not use|avoid) (?:the )?(?:super agency|routing|specialists?|experts?)\b/.test(text)) return;
  if (/^(?:what (?:is|are|does)|define|translate|summarize|rewrite|rephrase|format|spell|rename|explain|print|echo|count|list files|reply|say)\b/.test(text) &&
      !/\b(?:build|implement|design|plan|audit|migrate|debug|ship|deploy|create|fix)\b/.test(text)) return;
  return {text,raw};
}

export const routable = normalize;

export function select(prompt) {
  const input=normalize(prompt);
  if(input) return pick(input);
}

function pick({text,raw}) {
  const substantial = /\b(?:prepare|evaluate|validate|compare|use|consult|plan|build|make|design|develop|implement|create|optimize|fix|review|audit|test|debug|investigate|launch|migrat\w*|upgrade|deliver|ship|deploy|refactor|architect|analyze|improve|assess|rebuild|strategy|roadmap|troubleshoot|redesign|expert|specialist)\b/.test(text);
  const cards=catalog();
  const hits=new Set();
  for (const title of text.match(titles) ?? []) hits.add(aliases.get(title));
  for (const [pattern,name] of rules) if (pattern.test(text) && cards.has(name)) hits.add(name);
  if (!hits.size || (!substantial && hits.size<2)) return;
  // Honor constraints even after long attachments or inside a pasted task.
  const solo = refusesDelegation(text) || (raw.includes('`') || raw.includes('>')) &&
    refusesDelegation(raw.replace(/['\u2019]/g,'').replace(/[^a-z0-9]+/g,' '));
  const roles = [...hits].slice(0,10);
  if (!roles.length) return;
  const independent = /\b(?:independent\w*|parallel|separate tracks|workstreams?|multi expert)\b/.test(text);
  const small = /\b(?:typo|one line|single line|trivial|just explain|brief definition)\b/.test(text);
  const coupled = /\b(?:sequential\w*|one at a time|same file|single writer|serially)\b/.test(text);
  const team = !solo && !small && !coupled && substantial && roles.length >= (independent ? 2 : 3);
  return {roles,mode:solo?'inline':team?'team':'specialist'};
}

export function teamContext(prompt,host='muse') {
  const roles=select(prompt)?.roles??[];
  const checksForTask=gate(requirements(prompt));
  return [
    'The lead may spawn general-purpose workers directly for eight or fewer ready slices; managers coordinate larger fleets, one per eight ready slices. The lead and every child use muse-ember-1.1 with effort inherited from the TUI session, no explicit effort pins and no per-role tiers. Count everyone and reservations against 30 or a smaller live limit.',
    roles.length?'Apply and assign these perspectives: '+roles.map(r=>r+' ('+(checks.get(r)??'verify outcome')+')').join(', ')+'.':'',
    'Reuse verified project decisions. Recheck stale evidence. Repair failed checks and rerun. Record durable fixes in project memory when authorized.',
    checksForTask
  ].filter(Boolean).join(' ');
}

export function hint(prompt,host) {
  const input=normalize(prompt);
  if (!input) return '';
  if(host==='opencode' && museWork(prompt))
    return marker+' team Before implementation ALPHA must call tools.oc_dispatch for BETA. BETA must dispatch DELTA. Only DELTA edits. Report blocked dispatch. '+teamContext(prompt,'opencode');
  const choice=pick(input);
  const proof=gate(quality(input.text));
  if (!choice) return proof ? marker+' inline Do not spawn. '+proof : '';
  const {roles,mode}=choice;
  const lane = host==='muse' ? 'manager' : host==='opencode' ? 'oc_dispatch' : 'native team';
  const guide = mode==='team' ? 'If allowed: '+lane+' ready work; verify.' : 'Do not spawn.';
  return marker+' '+mode+' '+guide+' Check '+roles.map(name=>checks.get(name)??name).join(', ')+(proof?'\n'+proof:'');
}

export function requirements(prompt,state) {
  const input=normalize(prompt);
  return input ? quality(input.text,state) : [];
}
