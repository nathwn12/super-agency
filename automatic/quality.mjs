// Trusted rules only. Learned state contains known IDs and literal aliases, never instructions.
import {readFileSync,statSync} from 'node:fs';
import {homedir} from 'node:os';
import {join} from 'node:path';

const rules=JSON.parse(readFileSync(new URL('./glossary.json',import.meta.url),'utf8'));
export const catalog=new Map(rules.map(([id,terms,failure,check])=>[id,{id,failure,check}]));
const index=new Map(),starts=new Map();
function add(map,key,id) {
  if(!map.has(key)) map.set(key,[]);
  map.get(key).push(id);
}
for(const [id,terms] of rules) {
  for(const term of new Set([id,...terms.split('|')])) {
    add(index,term,id);
    const words=term.split(' ');
    starts.set(words[0],Math.max(starts.get(words[0])??0,words.length));
  }
}

export const home=process.env.SUPER_AGENCY_PROFILE||join(homedir(),'.config','super-agency');
let cached,stamp,until=0;
export function load(file=join(home,'quality.json')) {
  if(file===join(home,'quality.json') && Date.now()<until) return cached;
  const state={watch:new Set(),aliases:new Map()};
  try {
    const stat=statSync(file);
    if(stat.size>32768) return state;
    const key=file+':'+stat.mtimeMs+':'+stat.size;
    if(key===stamp) return cached;
    const data=JSON.parse(readFileSync(file,'utf8'));
    for(const id of data.watch??[]) if(catalog.has(id)) state.watch.add(id);
    for(const [term,id] of Object.entries(data.aliases??{}))
      if(/^[a-z0-9]{2,32}( [a-z0-9]{1,32}){0,2}$/.test(term) && catalog.has(id)) add(state.aliases,term,id);
    if(file===join(home,'quality.json')) stamp=key;
  } catch { state.watch.clear();state.aliases.clear();if(file===join(home,'quality.json')) stamp=undefined; }
  if(file===join(home,'quality.json')) { cached=state;until=Date.now()+1000; }
  return state;
}

export function quality(text,state) {
  if(!/\b(i want|we need|compare|prioritize|build|add|implement|make|create|design|plan|fix|improve|audit|review|launch|enable|allow|let|introduce|set up|develop|migrate|deploy|optimize|refactor|prepare|write|draft|analyze|evaluate|ship|prototype|integrate|support|change|update|quality lenses)\b/.test(text) ||
    /\b(no quality gate|skip quality gate|typo|spelling)\b|^(rename|explain|what is|how does|translate|summarize|rewrite|define)\b/.test(text)) return [];
  state??=load();
  if(/\b(edit|editing|co edit|sync)\b/.test(text)) text=text.replace(/\bproposal (doc|document)\b/g,'shared document');
  const hits=new Set(),words=text.split(' ');
  const explicit=new Set();
  for(let i=0;i<words.length;i++) {
    let key=words[i];
    const end=i+Math.max(starts.get(key)??0,state.aliases.size?3:0);
    for(let j=i;j<words.length && j<end;j++) {
      if(j>i) key+=' '+words[j];
      if(catalog.has(key)) explicit.add(key);
      for(const id of index.get(key)??[]) hits.add(id);
      for(const id of state.aliases.get(key)??[]) hits.add(id);
    }
  }
  const ranked=[...explicit,...[...catalog.keys()].filter(id=>hits.has(id)&&!explicit.has(id))];
  return ranked.sort((a,b)=>Number(explicit.has(b))-Number(explicit.has(a)) || Number(state.watch.has(b))-Number(state.watch.has(a))).slice(0,5)
    .map(id=>catalog.get(id));
}
export function gate(rows) {
  if(!rows.length) return '';
  return 'Prove or mark unverified. Repair failures and retest. '+rows.map(r=>r.id+' — '+r.check).join(' | ');
}
